import React from 'react'
import type { CallStatus } from '../lib/api'

const STATUS_CONFIG: Record<
  CallStatus,
  { label: string; bg: string; color: string; dot: string }
> = {
  Converted:          { label: 'Converted',        bg: '#d1fae5', color: '#065f46', dot: '#10b981' },
  Interested:         { label: 'Interested',        bg: '#dbeafe', color: '#1e3a8a', dot: '#3b82f6' },
  'Follow-up Required': { label: 'Follow-up',      bg: '#fef3c7', color: '#78350f', dot: '#f59e0b' },
  'Not Interested':   { label: 'Not Interested',   bg: '#fee2e2', color: '#7f1d1d', dot: '#ef4444' },
  'Demo Requested':   { label: 'Demo Requested',   bg: '#ede9fe', color: '#4c1d95', dot: '#8b5cf6' },
  'No Response':      { label: 'No Response',      bg: '#f3f4f6', color: '#374151', dot: '#9ca3af' },
}

// Dark-mode aware overrides
const STATUS_CONFIG_DARK: Record<CallStatus, { bg: string; color: string }> = {
  Converted:            { bg: 'rgba(16,185,129,.2)',  color: '#34d399' },
  Interested:           { bg: 'rgba(59,130,246,.2)',  color: '#60a5fa' },
  'Follow-up Required': { bg: 'rgba(245,158,11,.2)',  color: '#fbbf24' },
  'Not Interested':     { bg: 'rgba(239,68,68,.2)',   color: '#f87171' },
  'Demo Requested':     { bg: 'rgba(139,92,246,.2)',  color: '#a78bfa' },
  'No Response':        { bg: 'rgba(107,114,128,.2)', color: '#9ca3af' },
}

interface StatusBadgeProps {
  status: CallStatus | string | null | undefined
  size?: 'sm' | 'md'
}

export function StatusBadge({ status, size = 'md' }: StatusBadgeProps) {
  if (!status) return null

  const cfg = STATUS_CONFIG[status as CallStatus] ?? {
    label: status,
    bg: '#f3f4f6',
    color: '#374151',
    dot: '#9ca3af',
  }

  const isDark = document.documentElement.getAttribute('data-theme') === 'dark'
  const darkCfg = STATUS_CONFIG_DARK[status as CallStatus]

  const bg    = isDark && darkCfg ? darkCfg.bg    : cfg.bg
  const color = isDark && darkCfg ? darkCfg.color : cfg.color

  return (
    <span
      className="badge"
      style={{
        background: bg,
        color,
        fontSize: size === 'sm' ? '.72rem' : '.78rem',
        padding: size === 'sm' ? '.2rem .6rem' : '.25rem .75rem',
      }}
    >
      <span
        style={{
          display: 'inline-block',
          width: 7,
          height: 7,
          borderRadius: '50%',
          background: cfg.dot,
          flexShrink: 0,
        }}
      />
      {cfg.label}
    </span>
  )
}
