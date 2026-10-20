/**
 * useCall — main state machine for a live voice call.
 *
 * State flow:
 *   idle → connecting → bot-speaking → listening → thinking → bot-speaking → … → ended
 *
 * Multi-turn & Audio fixes:
 * 1. Final transcript stops recognition, sets phase to "thinking", shows typing indicator, and POSTs turn.
 * 2. When turn arrives, bot bubble is added immediately, then bot audio is played.
 * 3. Audio plays through Audio element wired to destination and speakers.
 * 4. End call if should_end is true after audio finishes.
 * 5. Interim speech updates ONE temporary faded bubble in place.
 * 6. Multi-turn STT cycling: Web Speech API instances cannot be restarted after ending.
 *    Each listening cycle creates a fresh instance without leaking previous callbacks.
 * 7. Logs [CALL] [STT] [TTS] [API] at every step and never swallows errors.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import type { Language, EndCallResponse, TurnResponse } from '../lib/api'
import { useRecorder } from './useRecorder'

export type CallPhase =
  | 'idle'
  | 'connecting'
  | 'bot-speaking'
  | 'listening'
  | 'thinking'
  | 'ended'

export interface ChatMessage {
  id: string
  role: 'bot' | 'customer'
  text: string
  timestamp: Date
  interim?: boolean
}

const SILENCE_TIMEOUT_MS = 8000

export function useCall() {
  const [phase, setPhase]           = useState<CallPhase>('idle')
  const [callId, setCallId]         = useState<string | null>(null)
  const [messages, setMessages]     = useState<ChatMessage[]>([])
  const [muted, setMuted]           = useState(false)
  const [error, setError]           = useState<string | null>(null)
  const [report, setReport]         = useState<EndCallResponse | null>(null)
  const [elapsedSec, setElapsedSec] = useState(0)

  const recogRef            = useRef<any>(null)
  const silenceTimer        = useRef<ReturnType<typeof setTimeout> | null>(null)
  const restartTimer        = useRef<ReturnType<typeof setTimeout> | null>(null)
  const startTs             = useRef<Date | null>(null)
  const timerRef            = useRef<ReturnType<typeof setInterval> | null>(null)
  const phaseRef            = useRef<CallPhase>('idle')
  const micStream           = useRef<MediaStream | null>(null)
  const callIdRef           = useRef<string | null>(null)
  const mutedRef            = useRef(false)
  const currentInterimRef   = useRef<string>('')
  const languageRef         = useRef<Language>('en')

  // Pass error handler to recorder for "Audio failed" UI feedback
  const handleAudioError = useCallback((msg: string) => {
    console.error('[TTS] Audio playback reported error:', msg)
    setError(msg)
  }, [])

  const recorder = useRecorder(handleAudioError)

  // Sync refs to prevent stale closures
  useEffect(() => { phaseRef.current = phase }, [phase])
  useEffect(() => { callIdRef.current = callId }, [callId])
  useEffect(() => { mutedRef.current = muted }, [muted])

  // Call duration timer — starts once when call becomes active, stops only at idle/ended
  // Uses refs to avoid stale closures and never clears on phase transitions
  useEffect(() => {
    const active = phase !== 'idle' && phase !== 'ended'
    if (active && !timerRef.current) {
      // Record start time only once
      if (!startTs.current) startTs.current = new Date()
      timerRef.current = setInterval(() => {
        setElapsedSec(Math.floor((Date.now() - startTs.current!.getTime()) / 1000))
      }, 1000)
    } else if (!active && timerRef.current) {
      clearInterval(timerRef.current)
      timerRef.current = null
    }
    // Cleanup on unmount only
    return () => {}
  }, [phase])

  // ── Speech Recognition cleanup ──────────────────────────────────────────

  const stopRecognition = useCallback(() => {
    if (silenceTimer.current) {
      clearTimeout(silenceTimer.current)
      silenceTimer.current = null
    }
    if (restartTimer.current) {
      clearTimeout(restartTimer.current)
      restartTimer.current = null
    }
    if (recogRef.current) {
      console.log('[STT] Stopping speech recognition')
      const prev = recogRef.current
      recogRef.current = null
      // Remove all handlers so trailing events do not corrupt state
      prev.onstart = null
      prev.onresult = null
      prev.onerror = null
      prev.onend = null
      try {
        prev.abort()
      } catch {}
    }
  }, [])

  // ── Bubble updates: Requirement 5 (ONE temporary faded bubble in place) ──

  const updateInterimCustomerMessage = useCallback((text: string) => {
    currentInterimRef.current = text
    setMessages(prev => {
      const last = prev[prev.length - 1]
      if (last && last.role === 'customer' && last.interim) {
        // Update in-place
        return [
          ...prev.slice(0, -1),
          { ...last, text }
        ]
      }
      // Add ONE interim bubble
      return [
        ...prev,
        {
          id: 'interim-' + Date.now(),
          role: 'customer',
          text,
          timestamp: new Date(),
          interim: true,
        }
      ]
    })
  }, [])

  const commitFinalCustomerMessage = useCallback((text: string) => {
    currentInterimRef.current = ''
    setMessages(prev => {
      const filtered = prev.filter(m => !m.interim)
      return [
        ...filtered,
        {
          id: 'cust-' + Date.now(),
          role: 'customer',
          text,
          timestamp: new Date(),
          interim: false,
        }
      ]
    })
  }, [])

  // ── Send Turn: Requirements 1, 2, 4, 7 ──────────────────────────────────

  const sendTurn = useCallback(async (userText: string, language: Language) => {
    const cid = callIdRef.current
    if (!cid || phaseRef.current === 'ended') {
      console.warn('[CALL] Cannot send turn: no active call or call already ended')
      return
    }

    stopRecognition()
    setPhase('thinking')
    currentInterimRef.current = ''
    console.log('[CALL] State changed to: thinking (showing typing indicator)')
    console.log(`[API] POST /api/calls/${cid}/turn request: "${userText}"`)

    let turn: TurnResponse
    try {
      turn = await api.turn(cid, userText)
      console.log(`[API] /turn response status: 200, bot_text: "${turn.bot_text}", should_end: ${turn.should_end}, degraded: ${turn.degraded}`)
      if (turn.degraded) {
        console.warn('[API] /turn returned degraded response — LLM fell back to scripted reply')
        setError('⚠️ AI is temporarily unavailable — using scripted replies')
      }
    } catch (err: any) {
      console.error('[API] /turn failed:', err)
      setError(`Failed to get response: ${err.message || 'Network error'}`)
      console.log('[CALL] Restarting listening after turn failure')
      startListening(language)
      return
    }

    // Requirement 2: Add bot bubble from bot_text immediately
    const botMsg: ChatMessage = {
      id: 'bot-' + Date.now(),
      role: 'bot',
      text: turn.bot_text,
      timestamp: new Date(),
      interim: false,
    }
    setMessages(prev => [...prev.filter(m => !m.interim), botMsg])
    console.log(`[CALL] Added bot bubble: "${turn.bot_text}"`)

    setPhase('bot-speaking')
    console.log('[CALL] State changed to: bot-speaking')

    // Requirement 3: Play bot audio
    if (turn.bot_audio_base64) {
      console.log(`[TTS] Playing bot audio reply (${turn.audio_mime || 'audio/wav'})`)
      try {
        await recorder.playBotAudio(turn.bot_audio_base64, turn.audio_mime || 'audio/wav')
        console.log('[TTS] Bot audio playback finished')
      } catch (playbackErr) {
        console.error('[TTS] Audio playback error in turn:', playbackErr)
        setError('Audio failed')
      }
    } else {
      console.warn('[TTS] Turn response has no audio base64')
    }

    // Requirement 4: End call if should_end is true after audio finishes
    if (turn.should_end) {
      console.log('[CALL] turn.should_end is true. Ending call now.')
      await endCall(language)
    } else {
      // Resume listening after audio ends OR playback failure, never wait forever
      console.log('[CALL] Resuming listening for next turn')
      startListening(language)
    }
  }, [recorder, stopRecognition])

  // ── Speech Recognition: Clean Multi-turn Lifecycle ───────────────────────

  const startListening = useCallback((language: Language) => {
    languageRef.current = language
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) {
      console.error('[STT] SpeechRecognition not supported in this browser')
      setError('Speech recognition is not supported. Please use Chrome or Edge.')
      return
    }

    stopRecognition()
    setPhase('listening')
    console.log(`[CALL] State changed to: listening (language: ${language})`)

    const r = new SR()
    r.lang = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN' }[language] ?? 'en-IN'
    r.continuous = false  // Best for turn-based conversation; finalizes on pause
    r.interimResults = true
    recogRef.current = r

    const resetSilenceTimer = () => {
      if (silenceTimer.current) {
        clearTimeout(silenceTimer.current)
      }
      silenceTimer.current = setTimeout(async () => {
        if (phaseRef.current !== 'listening') return
        console.log('[STT] Silence timeout (8s) elapsed, triggering [silence] turn')
        stopRecognition()
        setPhase('thinking')
        await sendTurn('[silence]', language)
      }, SILENCE_TIMEOUT_MS)
    }

    resetSilenceTimer()

    r.onstart = () => {
      console.log('[STT] Speech recognition actively listening')
    }

    r.onresult = async (e: any) => {
      let interimText = ''
      let finalText = ''

      for (let i = e.resultIndex; i < e.results.length; i++) {
        const item = e.results[i]
        const text = item[0]?.transcript || ''
        if (item.isFinal) {
          finalText += text
        } else {
          interimText += text
        }
      }

      if (finalText.trim()) {
        console.log(`[STT] Final transcript received: "${finalText.trim()}"`)
        if (silenceTimer.current) {
          clearTimeout(silenceTimer.current)
          silenceTimer.current = null
        }
        // Requirement 1: stop recognition, set state thinking, show typing indicator, POST turn
        stopRecognition()
        setPhase('thinking')
        commitFinalCustomerMessage(finalText.trim())
        await sendTurn(finalText.trim(), language)
      } else if (interimText.trim()) {
        console.log(`[STT] Interim transcript: "${interimText.trim()}"`)
        resetSilenceTimer()
        // Requirement 5: update ONE temporary faded bubble in place
        updateInterimCustomerMessage(interimText.trim())
      }
    }

    r.onerror = (e: any) => {
      console.error('[STT] Speech recognition error event:', e.error)
      if (e.error === 'no-speech') {
        // Normal silence; onend will automatically cycle fresh instance
      } else if (e.error === 'not-allowed') {
        setError('Microphone access denied. Please allow microphone permissions and refresh.')
      } else if (e.error === 'aborted') {
        // Normal when stopped intentionally
      } else {
        console.warn(`[STT] Speech recognition non-fatal error: ${e.error}`)
      }
    }

    r.onend = async () => {
      console.log('[STT] Speech recognition onend fired, phase:', phaseRef.current)
      if (phaseRef.current !== 'listening') return

      // If recognition ended and there was pending interim speech, finalize and send it
      if (currentInterimRef.current.trim()) {
        const pending = currentInterimRef.current.trim()
        console.log(`[STT] Finalizing unfinalized interim speech on onend: "${pending}"`)
        stopRecognition()
        setPhase('thinking')
        commitFinalCustomerMessage(pending)
        await sendTurn(pending, language)
      } else if (!mutedRef.current && phaseRef.current === 'listening') {
        // Web Speech instances cannot be restarted. Cycle a clean new instance.
        restartTimer.current = setTimeout(() => {
          if (phaseRef.current === 'listening') {
            console.log('[STT] Cycling fresh recognition instance for continuous listening')
            startListening(languageRef.current)
          }
        }, 150)
      }
    }

    if (!mutedRef.current) {
      try {
        r.start()
      } catch (err: any) {
        console.warn('[STT] r.start() initial attempt:', err?.message || err)
        setTimeout(() => {
          if (phaseRef.current === 'listening' && recogRef.current === r) {
            try {
              r.start()
              console.log('[STT] r.start() succeeded on retry')
            } catch (retryErr) {
              console.error('[STT] r.start() retry failed:', retryErr)
            }
          }
        }, 150)
      }
    }
  }, [commitFinalCustomerMessage, sendTurn, stopRecognition, updateInterimCustomerMessage])

  // ── End Call: Requirements 4 & 7 ─────────────────────────────────────────

  const endCall = useCallback(async (language?: Language) => {
    console.log('[CALL] Ending call...')
    stopRecognition()
    setPhase('ended')

    const cid = callIdRef.current
    const elapsed = elapsedSec || Math.floor((Date.now() - (startTs.current?.getTime() ?? Date.now())) / 1000)

    if (micStream.current) {
      micStream.current.getTracks().forEach(t => t.stop())
      micStream.current = null
    }

    let blob: Blob
    try {
      blob = await recorder.stop()
      console.log('[CALL] Audio recording stopped, size:', blob.size, 'bytes')
    } catch (err) {
      console.error('[CALL] Error stopping recorder:', err)
      blob = new Blob([], { type: 'audio/webm' })
    }

    if (!cid) {
      console.warn('[CALL] No active callId to end')
      return
    }

    console.log(`[API] POST /api/calls/${cid}/end requesting with duration: ${elapsed}s...`)
    try {
      const result = await api.endCall(cid, blob, elapsed)
      console.log('[API] /end response status: 200, status:', result.status, 'summary:', result.summary)
      setReport(result)
    } catch (err: any) {
      console.error('[API] /end failed:', err)
      setError(`Could not save call summary: ${err.message || 'Network error'}`)
    }
  }, [elapsedSec, recorder, stopRecognition])

  // ── Start Call: Requirement 3 (AudioContext on click) ────────────────────

  const startCall = useCallback(async (language: Language) => {
    console.log('[CALL] Start Call initiated with language:', language)
    setError(null)
    setReport(null)
    setMessages([])
    setElapsedSec(0)
    startTs.current = null
    currentInterimRef.current = ''
    setPhase('connecting')

    // Requirement 3: Create one AudioContext inside the click handler and await audioCtx.resume()
    console.log('[TTS] Creating AudioContext and resuming on user gesture')
    let audioCtx: AudioContext
    try {
      const AudioCtxClass = window.AudioContext || (window as any).webkitAudioContext
      audioCtx = new AudioCtxClass()
      await audioCtx.resume()
      console.log('[TTS] AudioContext state:', audioCtx.state)
    } catch (err: any) {
      console.error('[TTS] AudioContext creation/resume failed:', err)
      setError('Failed to initialize audio. Please click Start Call again.')
      setPhase('idle')
      return
    }

    // Request microphone access
    console.log('[CALL] Requesting microphone access...')
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false })
      micStream.current = stream
      console.log('[CALL] Microphone access granted')
    } catch (err: any) {
      console.error('[CALL] Microphone access denied:', err)
      setError('Microphone access denied. Please allow microphone permissions and try again.')
      setPhase('idle')
      audioCtx.close().catch(() => {})
      return
    }

    // Initialize recorder graph with the resumed AudioContext
    try {
      recorder.init(audioCtx, stream)
    } catch (err: any) {
      console.error('[CALL] Failed to initialize recorder graph:', err)
      setError('Failed to setup audio recorder.')
      setPhase('idle')
      stream.getTracks().forEach(t => t.stop())
      audioCtx.close().catch(() => {})
      return
    }

    // Call /api/calls/start
    console.log('[API] POST /api/calls/start requesting...')
    let resp
    try {
      resp = await api.startCall(language, true)
      console.log('[API] /start response status: 200, call_id:', resp.call_id)
    } catch (err: any) {
      console.error('[API] /start failed:', err)
      setError(`Could not start call: ${err.message || 'Network error'}`)
      setPhase('idle')
      stream.getTracks().forEach(t => t.stop())
      recorder.cleanup()
      return
    }

    setCallId(resp.call_id)

    // Add greeting bubble immediately
    const greetingMsg: ChatMessage = {
      id: 'bot-greeting',
      role: 'bot',
      text: resp.greeting_text,
      timestamp: new Date(),
      interim: false,
    }
    setMessages([greetingMsg])
    console.log(`[CALL] Added greeting bubble: "${resp.greeting_text}"`)

    setPhase('bot-speaking')
    console.log('[CALL] State changed to: bot-speaking')

    // Play greeting audio
    if (resp.greeting_audio_base64) {
      console.log(`[TTS] Playing greeting audio (${resp.audio_mime || 'audio/wav'})`)
      try {
        await recorder.playBotAudio(resp.greeting_audio_base64, resp.audio_mime || 'audio/wav')
        console.log('[TTS] Greeting audio playback completed')
      } catch (err: any) {
        console.error('[TTS] Greeting playback error:', err)
        setError('Audio failed')
      }
    }

    // Start listening after greeting finishes or fails
    console.log('[CALL] Greeting finished. Starting listening.')
    startListening(language)
  }, [recorder, startListening])

  const toggleMute = useCallback(() => {
    if (!micStream.current) return
    const newMuted = !mutedRef.current
    console.log('[CALL] Toggled mute to:', newMuted)
    setMuted(newMuted)
    micStream.current.getAudioTracks().forEach(t => { t.enabled = !newMuted })
  }, [])

  const reset = useCallback(() => {
    console.log('[CALL] Resetting call state')
    stopRecognition()
    recorder.cleanup()
    if (micStream.current) {
      micStream.current.getTracks().forEach(t => t.stop())
      micStream.current = null
    }
    setPhase('idle')
    setCallId(null)
    setMessages([])
    setReport(null)
    setError(null)
    setElapsedSec(0)
    startTs.current = null
    currentInterimRef.current = ''
  }, [recorder, stopRecognition])

  return {
    phase,
    callId,
    messages,
    muted,
    error,
    report,
    elapsedSec,
    startCall,
    endCall,
    toggleMute,
    reset,
    getAnalyser: recorder.getAnalyser,
  }
}
