import React, { useEffect, useRef } from 'react'
import type { CallPhase } from '../hooks/useCall'
import styles from './VoiceOrb.module.css'

interface Props {
  phase: CallPhase
  getAnalyser?: () => AnalyserNode | null
}

const PHASE_LABELS: Record<CallPhase, string> = {
  idle:           'Idle',
  connecting:     'Connecting…',
  'bot-speaking': 'Aria is speaking',
  listening:      'Listening…',
  thinking:       'Thinking…',
  ended:          'Call Ended',
}

export function VoiceOrb({ phase, getAnalyser }: Props) {
  const canvasRef  = useRef<HTMLCanvasElement>(null)
  const rafRef     = useRef<number>(0)
  const analyserRef = useRef<AnalyserNode | null>(null)

  // Attach analyser when entering listening phase
  useEffect(() => {
    if (phase === 'listening' && getAnalyser) {
      analyserRef.current = getAnalyser()
    } else {
      analyserRef.current = null
    }
  }, [phase, getAnalyser])

  // Draw waveform bars
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    const ctx = canvas.getContext('2d')!
    const NUM_BARS = 24
    let frame = 0

    const draw = () => {
      rafRef.current = requestAnimationFrame(draw)
      frame++
      ctx.clearRect(0, 0, canvas.width, canvas.height)

      const cx = canvas.width / 2
      const cy = canvas.height / 2
      const radius = 56

      // Draw bars in a circle
      const dataArr = analyserRef.current
        ? (() => {
            const d = new Uint8Array(analyserRef.current.frequencyBinCount)
            analyserRef.current.getByteFrequencyData(d)
            return d
          })()
        : null

      for (let i = 0; i < NUM_BARS; i++) {
        const angle = (i / NUM_BARS) * Math.PI * 2 - Math.PI / 2
        let barH = 4

        if (phase === 'listening' && dataArr) {
          const idx = Math.floor((i / NUM_BARS) * dataArr.length)
          barH = 4 + (dataArr[idx] / 255) * 40
        } else if (phase === 'bot-speaking') {
          barH = 4 + Math.abs(Math.sin(frame * 0.12 + i * 0.4)) * 28
        } else if (phase === 'thinking') {
          barH = 4 + Math.abs(Math.sin(frame * 0.07 + i * 0.9)) * 14
        } else if (phase === 'connecting') {
          barH = 4 + Math.abs(Math.sin(frame * 0.05 + i * 0.5)) * 8
        }

        const x1 = cx + Math.cos(angle) * radius
        const y1 = cy + Math.sin(angle) * radius
        const x2 = cx + Math.cos(angle) * (radius + barH)
        const y2 = cy + Math.sin(angle) * (radius + barH)

        ctx.beginPath()
        ctx.moveTo(x1, y1)
        ctx.lineTo(x2, y2)
        ctx.strokeStyle = phase === 'ended' ? '#94a3b8' : '#6366f1'
        ctx.lineWidth = 3
        ctx.lineCap = 'round'
        ctx.globalAlpha = phase === 'idle' ? 0.3 : 0.85
        ctx.stroke()
      }
    }

    draw()
    return () => cancelAnimationFrame(rafRef.current)
  }, [phase])

  const orbClass = [
    styles.orb,
    styles[`orb--${phase.replace('-', '_')}`],
  ].join(' ')

  return (
    <div className={styles.wrapper}>
      <div className={styles.rippleOuter} data-phase={phase} />
      <div className={orbClass} aria-label={`Call state: ${PHASE_LABELS[phase]}`}>
        <canvas
          ref={canvasRef}
          width={200}
          height={200}
          className={styles.canvas}
        />
        <div className={styles.inner}>
          {phase === 'connecting' || phase === 'thinking' ? (
            <span className={styles.spinner} />
          ) : (
            <span className={styles.emoji}>
              {phase === 'idle' ? '🎙' :
               phase === 'bot-speaking' ? '🔊' :
               phase === 'listening' ? '👂' :
               phase === 'ended' ? '✅' : '💭'}
            </span>
          )}
        </div>
      </div>
      <p className={styles.label}>{PHASE_LABELS[phase]}</p>
    </div>
  )
}
