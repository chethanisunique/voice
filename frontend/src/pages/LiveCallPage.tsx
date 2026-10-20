import React, { useEffect, useRef, useState } from 'react'
import { Mic, MicOff, Phone, PhoneOff, Loader2, AlertCircle, CheckCircle2, ChevronRight } from 'lucide-react'
import { useCall } from '../hooks/useCall'
import type { Language } from '../lib/api'
import { api } from '../lib/api'
import { VoiceOrb } from '../components/VoiceOrb'
import { StatusBadge } from '../components/StatusBadge'
import { formatDuration } from '../lib/utils'
import { useNavigate } from 'react-router-dom'
import styles from './LiveCallPage.module.css'

const LANG_OPTIONS: { value: Language; label: string; flag: string }[] = [
  { value: 'en', label: 'English',  flag: '🇬🇧' },
  { value: 'hi', label: 'Hindi',    flag: '🇮🇳' },
  { value: 'te', label: 'Telugu',   flag: '🇮🇳' },
]

export default function LiveCallPage() {
  const {
    phase, callId, messages, muted, error, report, elapsedSec,
    startCall, endCall, toggleMute, reset, getAnalyser,
  } = useCall()

  const [language, setLanguage]   = useState<Language>('en')
  const [consent, setConsent]     = useState(false)
  const [product, setProduct]     = useState<{ name: string; tagline: string } | null>(null)
  const [toast, setToast]         = useState<string | null>(null)
  const chatRef                   = useRef<HTMLDivElement>(null)
  const navigate                  = useNavigate()

  const isActive = phase !== 'idle' && phase !== 'ended'

  // Load product info
  useEffect(() => {
    api.product().then(setProduct).catch((err) => {
      console.error('[API] Failed to fetch product info:', err)
    })
  }, [])

  // Auto-scroll chat to latest message
  useEffect(() => {
    if (chatRef.current) {
      chatRef.current.scrollTop = chatRef.current.scrollHeight
    }
  }, [messages, phase])

  // Show errors as toasts on screen
  useEffect(() => {
    if (error) {
      setToast(error)
      const t = setTimeout(() => setToast(null), 6000)
      return () => clearTimeout(t)
    }
  }, [error])

  const handleStart = async () => {
    if (!consent) return
    console.log('[CALL] User clicked Start Call')
    await startCall(language)
  }

  const handleEnd = async () => {
    console.log('[CALL] User clicked End Call')
    await endCall(language)
  }

  // Check SpeechRecognition support
  const srSupported = typeof window !== 'undefined' && !!(
    (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
  )

  return (
    <div className={styles.page}>
      {/* Toast notifications */}
      {toast && (
        <div className={styles.toast} role="alert">
          <AlertCircle size={16} />
          {toast}
        </div>
      )}

      <div className={styles.layout}>
        {/* ── Left: Call Panel ──────────────────────────────────────────── */}
        <div className={`card ${styles.callCard}`}>
          {/* Product header */}
          {product && (
            <div className={styles.productHeader}>
              <div className={styles.productLogo}>FD</div>
              <div>
                <p className={styles.productName}>{product.name}</p>
                <p className={styles.productTagline}>{product.tagline}</p>
              </div>
            </div>
          )}

          {/* Orb waveform visualizer */}
          <div className={styles.orbWrapper}>
            <VoiceOrb phase={phase} getAnalyser={getAnalyser} />
          </div>

          {/* Timer + status: Requirement 6: Hide sales-status badge until call ends and report is ready */}
          <div className={styles.statusRow}>
            {isActive || phase === 'ended' ? (
              <>
                <span className={styles.timer}>{formatDuration(elapsedSec)}</span>
                {phase === 'ended' && report?.status && (
                  <StatusBadge status={report.status} size="sm" />
                )}
              </>
            ) : (
              <span className={styles.timerPlaceholder}>Ready to call</span>
            )}
          </div>

          {/* Speech recognition browser compatibility warning */}
          {!srSupported && (
            <div className={styles.srWarning}>
              <AlertCircle size={15} />
              Speech recognition requires Chrome or Edge. Please switch browsers.
            </div>
          )}

          {/* Language & consent selection (hidden during active call) */}
          {phase === 'idle' && (
            <div className={styles.setupPanel}>
              <div className={styles.formGroup}>
                <label htmlFor="language-select" className={styles.label}>Language</label>
                <select
                  id="language-select"
                  value={language}
                  onChange={e => setLanguage(e.target.value as Language)}
                  disabled={isActive}
                >
                  {LANG_OPTIONS.map(l => (
                    <option key={l.value} value={l.value}>
                      {l.flag}  {l.label}
                    </option>
                  ))}
                </select>
              </div>
              <label className={styles.consentLabel} htmlFor="consent-checkbox">
                <input
                  type="checkbox"
                  id="consent-checkbox"
                  checked={consent}
                  onChange={e => setConsent(e.target.checked)}
                  disabled={isActive}
                />
                <span>I consent to this call being recorded</span>
              </label>
            </div>
          )}

          {/* Action buttons */}
          <div className={styles.actions}>
            {phase === 'idle' && (
              <button
                id="start-call-btn"
                className="btn btn-primary"
                onClick={handleStart}
                disabled={!consent || !srSupported}
                style={{ width: '100%', padding: '.9rem', fontSize: '1rem' }}
              >
                <Phone size={18} />
                Start Call
              </button>
            )}

            {phase === 'ended' && (
              <button
                id="new-call-btn"
                className="btn btn-primary"
                onClick={reset}
                style={{ width: '100%', padding: '.9rem', fontSize: '1rem' }}
              >
                <Phone size={18} />
                Start New Call
              </button>
            )}

            {isActive && (
              <div className={styles.activeActions}>
                <button
                  id="mute-btn"
                  className={`btn btn-ghost ${muted ? styles.mutedActive : ''}`}
                  onClick={toggleMute}
                >
                  {muted ? <MicOff size={16} /> : <Mic size={16} />}
                  {muted ? 'Unmute' : 'Mute'}
                </button>
                <button
                  id="end-call-btn"
                  className="btn btn-danger"
                  onClick={handleEnd}
                  style={{ flex: 1 }}
                >
                  <PhoneOff size={16} />
                  End Call
                </button>
              </div>
            )}
          </div>
        </div>

        {/* ── Right: Live Chat + Report ─────────────────────────────────── */}
        <div className={styles.rightPanel}>
          {/* Live conversation */}
          <div className={`card ${styles.chatCard}`}>
            <div className={styles.chatHeader}>
              <span className={styles.chatTitle}>Live Conversation</span>
              {isActive && (
                <span className={styles.liveDot}>
                  <span className={styles.liveDotPulse} />
                  LIVE
                </span>
              )}
            </div>

            {messages.length === 0 ? (
              <div className={styles.chatEmpty}>
                <p>The conversation will appear here once you start the call.</p>
              </div>
            ) : (
              <div className={styles.chatMessages} ref={chatRef}>
                {messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`${styles.bubble} ${msg.role === 'bot' ? styles.botBubble : styles.customerBubble} ${msg.interim ? styles.interim : ''} fade-up`}
                  >
                    {msg.role === 'bot' && (
                      <div className={styles.avatar}>A</div>
                    )}
                    <div className={styles.bubbleInner}>
                      <p className={styles.bubbleText}>{msg.text}</p>
                      <span className={styles.bubbleTime}>
                        {msg.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </div>
                  </div>
                ))}

                {/* Requirement 1: Typing indicator during thinking phase */}
                {phase === 'thinking' && (
                  <div className={`${styles.bubble} ${styles.botBubble} fade-up`}>
                    <div className={styles.avatar}>A</div>
                    <div className={styles.typingIndicator}>
                      <span /><span /><span />
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Call Report (after call ends) */}
          {phase === 'ended' && (
            <div className={`card ${styles.reportCard} fade-up`}>
              {!report ? (
                <div className={styles.reportLoading}>
                  <Loader2 size={22} className={styles.loadingSpinner} />
                  <span>Generating call summary…</span>
                </div>
              ) : (
                <>
                  <div className={styles.reportHeader}>
                    <CheckCircle2 size={22} style={{ color: '#10b981' }} />
                    <h2 className={styles.reportTitle}>Call Report</h2>
                    <StatusBadge status={report.status} />
                  </div>

                  {report.summary && (
                    <p className={styles.reportSummary}>{report.summary}</p>
                  )}

                  <div className={styles.reportGrid}>
                    {report.requirements && report.requirements.length > 0 && (
                      <div className={styles.reportSection}>
                        <h3>💼 Requirements</h3>
                        <ul>{report.requirements.map((r, i) => <li key={i}>{r}</li>)}</ul>
                      </div>
                    )}
                    {report.objections && report.objections.length > 0 && (
                      <div className={styles.reportSection}>
                        <h3>🚧 Objections</h3>
                        <ul>{report.objections.map((o, i) => <li key={i}>{o}</li>)}</ul>
                      </div>
                    )}
                    {report.next_steps && report.next_steps.length > 0 && (
                      <div className={`${styles.reportSection} ${styles.fullWidth}`}>
                        <h3>✅ Next Steps</h3>
                        <ul>{report.next_steps.map((s, i) => <li key={i}>{s}</li>)}</ul>
                      </div>
                    )}
                  </div>

                  {report.recording_url && (
                    <div className={styles.reportSection}>
                      <h3>🎙 Recording</h3>
                      <audio controls src={report.recording_url} style={{ width: '100%' }} preload="metadata" />
                    </div>
                  )}

                  <div className={styles.reportActions}>
                    <button className="btn btn-ghost" onClick={() => navigate('/history')}>
                      <ChevronRight size={15} />
                      View in History
                    </button>
                    <button className="btn btn-primary" onClick={reset}>
                      <Phone size={15} />
                      Start New Call
                    </button>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
