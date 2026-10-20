import React, { useEffect, useRef, useState } from 'react'
import { Search, Filter, PhoneCall, Calendar, Clock, Globe } from 'lucide-react'
import { api } from '../lib/api'
import type { CallListItem } from '../lib/api'
import { StatusBadge } from '../components/StatusBadge'
import { CallDrawer } from '../components/CallDrawer'
import { formatDate, formatDuration, languageLabel } from '../lib/utils'
import { useNavigate } from 'react-router-dom'
import styles from './HistoryPage.module.css'

const ALL_STATUSES = [
  'All',
  'Converted',
  'Interested',
  'Follow-up Required',
  'Not Interested',
  'Demo Requested',
  'No Response',
]

export default function HistoryPage() {
  const [calls, setCalls] = useState<CallListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('All')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const navigate = useNavigate()

  const load = () => {
    setLoading(true)
    api.listCalls()
      .then(setCalls)
      .catch(console.error)
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  const filtered = calls.filter(c => {
    const matchStatus = statusFilter === 'All' || c.status === statusFilter
    const q = search.toLowerCase()
    const matchSearch =
      !q ||
      (c.summary ?? '').toLowerCase().includes(q) ||
      languageLabel(c.language).toLowerCase().includes(q) ||
      (c.status ?? '').toLowerCase().includes(q)
    return matchStatus && matchSearch
  })

  return (
    <div className={styles.page}>
      <div className={styles.container}>
        {/* Header */}
        <div className={styles.pageHeader}>
          <div>
            <h1 className={styles.title}>Call History</h1>
            <p className={styles.subtitle}>
              {calls.length} total call{calls.length !== 1 ? 's' : ''} — click any row to view details
            </p>
          </div>
          <button className="btn btn-ghost" onClick={load} id="refresh-calls-btn">
            Refresh
          </button>
        </div>

        {/* Filters */}
        <div className={styles.filters}>
          <div className={styles.searchWrapper}>
            <Search size={15} className={styles.searchIcon} />
            <input
              id="call-search-input"
              type="search"
              placeholder="Search calls…"
              value={search}
              onChange={e => setSearch(e.target.value)}
              className={styles.searchInput}
            />
          </div>
          <div className={styles.filterWrapper}>
            <Filter size={14} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
            <select
              id="status-filter-select"
              value={statusFilter}
              onChange={e => setStatusFilter(e.target.value)}
              className={styles.filterSelect}
            >
              {ALL_STATUSES.map(s => <option key={s}>{s}</option>)}
            </select>
          </div>
        </div>

        {/* Table / list */}
        {loading ? (
          <div className={styles.loadingState}>
            {[...Array(4)].map((_, i) => (
              <div key={i} className={styles.skeletonRow} />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <div className={styles.empty}>
            <PhoneCall size={48} className={styles.emptyIcon} />
            <h2 className={styles.emptyTitle}>
              {calls.length === 0 ? 'No calls yet' : 'No matching calls'}
            </h2>
            <p className={styles.emptySubtitle}>
              {calls.length === 0
                ? 'Make your first AI voice call to see it here.'
                : 'Try adjusting your search or filter.'}
            </p>
            {calls.length === 0 && (
              <button
                className="btn btn-primary"
                onClick={() => navigate('/')}
                id="make-first-call-btn"
              >
                Make Your First Call
              </button>
            )}
          </div>
        ) : (
          <div className={styles.tableWrapper}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Date &amp; Time</th>
                  <th>Language</th>
                  <th>Duration</th>
                  <th>Status</th>
                  <th>Summary</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {filtered.map(call => (
                  <tr
                    key={call.id}
                    className={styles.row}
                    onClick={() => setSelectedId(call.id)}
                    tabIndex={0}
                    onKeyDown={e => e.key === 'Enter' && setSelectedId(call.id)}
                  >
                    <td className={styles.dateCell}>
                      <Calendar size={13} className={styles.cellIcon} />
                      {formatDate(call.created_at)}
                    </td>
                    <td>
                      <span className={styles.langTag}>
                        {languageLabel(call.language)}
                      </span>
                    </td>
                    <td className={styles.durationCell}>
                      <Clock size={13} className={styles.cellIcon} />
                      {formatDuration(call.duration_seconds)}
                    </td>
                    <td>
                      <StatusBadge status={call.status} size="sm" />
                    </td>
                    <td className={styles.summaryCell}>
                      {call.summary
                        ? call.summary.length > 90
                          ? call.summary.slice(0, 90) + '…'
                          : call.summary
                        : <span className={styles.noSummary}>—</span>}
                    </td>
                    <td className={styles.chevronCell}>›</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <CallDrawer callId={selectedId} onClose={() => setSelectedId(null)} />
    </div>
  )
}
