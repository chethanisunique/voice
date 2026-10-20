/**
 * useRecorder — manages AudioContext, mic mixing, bot audio playback via HTMLAudioElement,
 * and MediaRecorder recording of the mixed audio stream.
 */

import { useRef, useCallback } from 'react'

export interface RecorderHook {
  init: (audioCtx: AudioContext, micStream: MediaStream) => void
  playBotAudio: (base64: string, mime: string) => Promise<void>
  stop: () => Promise<Blob>
  cleanup: () => void
  getAnalyser: () => AnalyserNode | null
}

export function useRecorder(onError?: (msg: string) => void): RecorderHook {
  const contextRef    = useRef<AudioContext | null>(null)
  const destRef       = useRef<MediaStreamAudioDestinationNode | null>(null)
  const botAudioRef   = useRef<HTMLAudioElement | null>(null)
  const recorderRef   = useRef<MediaRecorder | null>(null)
  const chunksRef     = useRef<Blob[]>([])
  const analyserRef   = useRef<AnalyserNode | null>(null)

  /**
   * Initialize recorder and audio graph.
   * Connects mic to destination, and bot Audio element to BOTH destination and audioCtx.destination.
   */
  const init = useCallback((audioCtx: AudioContext, micStream: MediaStream) => {
    console.log('[CALL] Initializing audio graph and recorder')
    contextRef.current = audioCtx

    // 1. MediaStream destination for recording mixed audio
    const dest = audioCtx.createMediaStreamDestination()
    destRef.current = dest

    // 2. Analyser node for voice visualization (VoiceOrb)
    const analyser = audioCtx.createAnalyser()
    analyser.fftSize = 256
    analyserRef.current = analyser

    // 3. Connect microphone stream
    const micSource = audioCtx.createMediaStreamSource(micStream)
    micSource.connect(dest)
    micSource.connect(analyser)

    // 4. Create and wire bot Audio element
    // Clean up any existing element if restarting
    if (botAudioRef.current && botAudioRef.current.parentNode) {
      botAudioRef.current.parentNode.removeChild(botAudioRef.current)
    }

    const botAudio = new Audio()
    botAudio.preload = 'auto'
    botAudio.crossOrigin = 'anonymous'
    botAudio.style.display = 'none'
    document.body.appendChild(botAudio)
    botAudioRef.current = botAudio

    const botSource = audioCtx.createMediaElementSource(botAudio)
    // Connect to recorder stream (so recorded call contains bot audio)
    botSource.connect(dest)
    // Connect to audioCtx.destination so it is AUDIBLE to the user through speakers
    botSource.connect(audioCtx.destination)
    // Also feed to analyser so orb animates while bot speaks
    botSource.connect(analyser)
    console.log('[TTS] Bot audio element wired to destination and speakers')

    // 5. Start MediaRecorder on mixed stream
    const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
      ? 'audio/webm;codecs=opus'
      : 'audio/webm'

    const recorder = new MediaRecorder(dest.stream, { mimeType })
    chunksRef.current = []
    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) {
        chunksRef.current.push(e.data)
      }
    }

    recorder.start(250)
    recorderRef.current = recorder
    console.log('[CALL] MediaRecorder started with mimeType:', mimeType)
  }, [])

  /**
   * Play bot audio through the pre-wired HTMLAudioElement.
   * Resolves after the audio's 'ended' event OR after a playback failure. Never hangs.
   */
  const playBotAudio = useCallback(async (base64: string, mime: string): Promise<void> => {
    return new Promise(async (resolve) => {
      const audioEl = botAudioRef.current
      if (!audioEl) {
        console.error('[TTS] Cannot play audio: bot audio element not initialized')
        onError?.('Audio failed')
        resolve()
        return
      }

      if (!base64) {
        console.warn('[TTS] Empty audio base64 received; skipping playback')
        resolve()
        return
      }

      // Ensure AudioContext is running (not suspended)
      if (contextRef.current && contextRef.current.state === 'suspended') {
        try {
          await contextRef.current.resume()
          console.log('[TTS] Resumed AudioContext prior to playback')
        } catch (ctxErr) {
          console.warn('[TTS] Failed to resume AudioContext:', ctxErr)
        }
      }

      const audioSrc = `data:${mime};base64,${base64}`
      console.log(`[TTS] Setting bot audio source: mime=${mime}, base64 len=${base64.length}`)

      let settled = false
      const cleanupListeners = () => {
        if (!settled) {
          settled = true
          audioEl.removeEventListener('ended', handleEnded)
          audioEl.removeEventListener('error', handleError)
          resolve()
        }
      }

      const handleEnded = () => {
        console.log('[TTS] Bot audio playback finished successfully')
        cleanupListeners()
      }

      const handleError = (e: Event) => {
        console.error('[TTS] Audio element error event:', e)
        onError?.('Audio failed')
        cleanupListeners()
      }

      audioEl.addEventListener('ended', handleEnded)
      audioEl.addEventListener('error', handleError)

      try {
        audioEl.src = audioSrc
        audioEl.volume = 1.0
        audioEl.muted = false
        const playPromise = audioEl.play()
        if (playPromise !== undefined) {
          playPromise.catch((err) => {
            console.error('[TTS] audioEl.play() rejected:', err)
            onError?.('Audio failed')
            cleanupListeners()
          })
        }
      } catch (err) {
        console.error('[TTS] Exception calling play():', err)
        onError?.('Audio failed')
        cleanupListeners()
      }
    })
  }, [onError])

  /**
   * Stop recording, close context, and return the recorded Blob.
   */
  const stop = useCallback((): Promise<Blob> => {
    return new Promise((resolve) => {
      const recorder = recorderRef.current
      const audioEl = botAudioRef.current

      if (audioEl) {
        audioEl.pause()
        audioEl.src = ''
        if (audioEl.parentNode) {
          audioEl.parentNode.removeChild(audioEl)
        }
        botAudioRef.current = null
      }

      if (!recorder || recorder.state === 'inactive') {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        contextRef.current?.close().catch(() => {})
        contextRef.current = null
        resolve(blob)
        return
      }

      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        contextRef.current?.close().catch(() => {})
        contextRef.current = null
        resolve(blob)
      }

      try {
        recorder.stop()
      } catch (e) {
        console.warn('[CALL] Error stopping recorder:', e)
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        resolve(blob)
      }
    })
  }, [])

  const cleanup = useCallback(() => {
    if (botAudioRef.current) {
      botAudioRef.current.pause()
      botAudioRef.current.src = ''
      if (botAudioRef.current.parentNode) {
        botAudioRef.current.parentNode.removeChild(botAudioRef.current)
      }
      botAudioRef.current = null
    }
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      try {
        recorderRef.current.stop()
      } catch {}
    }
    contextRef.current?.close().catch(() => {})
    contextRef.current = null
    recorderRef.current = null
    analyserRef.current = null
    chunksRef.current = []
  }, [])

  const getAnalyser = useCallback((): AnalyserNode | null => {
    return analyserRef.current
  }, [])

  return { init, playBotAudio, stop, cleanup, getAnalyser }
}
