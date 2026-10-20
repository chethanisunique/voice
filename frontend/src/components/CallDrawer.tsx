import React, { useEffect, useRef, useState } from 'react'
import { X, ChevronRight, Clock, Globe, Download } from 'lucide-react'
import type { CallDetail, CallListItem } from '../lib/api'
import { api } from '../lib/api'
import { StatusBadge } from './StatusBadge'
import { formatDate, formatDuration, languageLabel } from '../lib/utils'
import styles from './CallDrawer.module.css'

interface Props {
  callId: string | null
  onClose: () => void
}

export function CallDrawer({ callId, onClose }: Props) {
  const [detail, setDetail] = useState<CallDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const transcriptRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!callId) { setDetail(null); return }
    setLoading(true)
    api.getCall(callId)
      .then(setDetail)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [callId])

  useEffect(() => {
    if (detail && transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
    }
  }, [detail])

  const isOpen = !!callId

  return (
    <>
      {/* Backdrop */}
      {isOpen && (
        <div className={styles.backdrop} onClick={onClose} />
      )}

      {/* Drawer */}
      <aside className={`${styles.drawer} ${isOpen ? styles.open : ''}`}>
        <div className={styles.header}>
          <h2 className={styles.title}>Call Details</h2>
          <button className={styles.closeBtn} onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        {loading && (
          <div className={styles.loading}>
            <div className={styles.spinner} />
            <span>Loading call details…</span>
          </div>
        )}

        {detail && !loading && (
          <div className={styles.body}>
            {/* Meta row */}
            <div className={styles.meta}>
              <span className={styles.metaItem}>
                <Clock size={13} />
                {formatDate(detail.created_at)}
              </span>
              <span className={styles.metaItem}>
                <Globe size={13} />
                {languageLabel(detail.language)}
              </span>
              <span className={styles.metaItem}>
                ⏱ {formatDuration(detail.duration_seconds)}
              </span>
              <StatusBadge status={detail.status} size="sm" />
            </div>

            {/* Summary */}
            {detail.summary && (
              <section className={styles.section}>
                <h3 className={styles.sectionTitle}>📋 Summary</h3>
                <p className={styles.summaryText}>{detail.summary}</p>
              </section>
            )}

            {/* Requirements */}
            {detail.requirements && detail.requirements.length > 0 && (
              <section className={styles.section}>
                <h3 className={styles.sectionTitle}>💼 Requirements</h3>
                <ul className={styles.bulletList}>
                  {detail.requirements.map((r, i) => <li key={i}>{r}</li>)}
                </ul>
              </section>
            )}

            {/* Objections */}
            {detail.objections && detail.objections.length > 0 && (
              <section className={styles.section}>
                <h3 className={styles.sectionTitle}>🚧 Objections</h3>
                <ul className={styles.bulletList}>
                  {detail.objections.map((o, i) => <li key={i}>{o}</li>)}
                </ul>
              </section>
            )}

            {/* Next steps */}
            {detail.next_steps && detail.next_steps.length > 0 && (
              <section className={styles.section}>
                <h3 className={styles.sectionTitle}>✅ Next Steps</h3>
                <ul className={styles.bulletList}>
                  {detail.next_steps.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              </section>
            )}

            {/* Recording */}
            {detail.recording_url && (
              <section className={styles.section}>
                <h3 className={styles.sectionTitle}>🎙 Recording</h3>
                <audio
                  controls
                  src={detail.recording_url}
                  className={styles.audioPlayer}
                  preload="metadata"
                />
              </section>
            )}

            {/* Transcript */}
            {detail.transcript.length > 0 && (
              <section className={styles.section}>
                <h3 className={styles.sectionTitle}>💬 Transcript</h3>
                <div className={styles.transcript} ref={transcriptRef}>
                  {detail.transcript.map((msg, i) => (
                    <div
                      key={i}
                      className={`${styles.bubble} ${msg.role === 'bot' ? styles.bot : styles.customer}`}
                    >
                      {msg.role === 'bot' && (
                        <div className={styles.avatar}>A</div>
                      )}
                      <div className={styles.bubbleInner}>
                        <p className={styles.bubbleText}>{msg.text}</p>
                        <span className={styles.bubbleTime}>
                          {new Date(msg.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </aside>
    </>
  )
}
