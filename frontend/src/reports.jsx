import React, { useEffect, useRef, useState } from 'react'
import { description, request } from './api.js'

const PAGE_SIZE = 10
const ACTIVE_STATES = new Set(['queued', 'running'])

function localDate(value) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString()
}

function dateValue(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function newRequestKey() {
  return window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`
}

function Notice({ children, tone = 'error' }) {
  return children ? <div className={`notice ${tone}`} role="status">{children}</div> : null
}

export function ReportsPanel({ user }) {
  const today = dateValue(new Date())
  const monthAgo = new Date()
  monthAgo.setDate(monthAgo.getDate() - 29)
  const [startDate, setStartDate] = useState(dateValue(monthAgo))
  const [endDate, setEndDate] = useState(today)
  const [format, setFormat] = useState('csv')
  const [reports, setReports] = useState([])
  const [nextCursor, setNextCursor] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [creating, setCreating] = useState(false)
  const [busyId, setBusyId] = useState(null)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const createRequest = useRef(null)
  const retryRequests = useRef(new Map())

  useEffect(() => {
    let active = true
    async function loadReports() {
      setLoading(true)
      setError('')
      const result = await request(`/backend-api/reports?limit=${PAGE_SIZE}`)
      if (!active) return
      if (result.ok && Array.isArray(result.data?.items)) {
        setReports(result.data.items)
        setNextCursor(result.data.next_cursor || null)
      } else {
        setError(description(result))
      }
      setLoading(false)
    }
    loadReports()
    return () => { active = false }
  }, [refreshKey])

  const activeIds = reports
    .filter(report => ACTIVE_STATES.has(report.status))
    .map(report => report.report_id)
    .join(',')

  useEffect(() => {
    if (!activeIds) return undefined
    let active = true
    let polling = false
    const pollStatuses = async () => {
      if (polling) return
      polling = true
      const ids = activeIds.split(',')
      await Promise.all(ids.map(async id => {
        const result = await request(`/backend-api/reports/${id}`)
        if (active && result.ok) {
          setReports(current => current.map(report =>
            report.report_id === result.data.report_id ? { ...report, ...result.data } : report
          ))
        }
      }))
      polling = false
    }
    const timer = window.setInterval(pollStatuses, 5000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [activeIds])

  async function loadMore() {
    if (!nextCursor || loadingMore) return
    setLoadingMore(true)
    setError('')
    const cursor = encodeURIComponent(nextCursor)
    const result = await request(`/backend-api/reports?limit=${PAGE_SIZE}&cursor=${cursor}`)
    if (result.ok && Array.isArray(result.data?.items)) {
      setReports(current => [
        ...current,
        ...result.data.items.filter(item => !current.some(report => report.report_id === item.report_id))
      ])
      setNextCursor(result.data.next_cursor || null)
    } else {
      setError(description(result))
    }
    setLoadingMore(false)
  }

  async function createReport(event) {
    event.preventDefault()
    setError('')
    if (startDate > endDate) {
      setError('The start date must be on or before the end date.')
      return
    }
    const body = { format, start_date: startDate, end_date: endDate }
    const signature = JSON.stringify(body)
    if (createRequest.current?.signature !== signature) {
      createRequest.current = { signature, key: newRequestKey() }
    }
    setCreating(true)
    const result = await request('/backend-api/reports', 'POST', body, {
      headers: { 'Idempotency-Key': createRequest.current.key }
    })
    if (result.ok) {
      createRequest.current = null
      setRefreshKey(value => value + 1)
    } else {
      setError(description(result))
      if (result.status > 0 && result.status < 500) createRequest.current = null
    }
    setCreating(false)
  }

  async function retryReport(report) {
    setBusyId(report.report_id)
    setError('')
    if (!retryRequests.current.has(report.report_id)) {
      retryRequests.current.set(report.report_id, newRequestKey())
    }
    const result = await request(`/backend-api/reports/${report.report_id}/retry`, 'POST', {}, {
      headers: { 'Idempotency-Key': retryRequests.current.get(report.report_id) }
    })
    if (result.ok) {
      retryRequests.current.delete(report.report_id)
      setRefreshKey(value => value + 1)
    } else {
      setError(description(result))
      if (result.status > 0 && result.status < 500) retryRequests.current.delete(report.report_id)
    }
    setBusyId(null)
  }

  async function downloadReport(report) {
    setBusyId(report.report_id)
    setError('')
    const result = await request(`/backend-api/reports/${report.report_id}`)
    if (result.ok && result.data?.status === 'ready' && result.data.download_url) {
      window.location.assign(result.data.download_url)
    } else if (result.ok) {
      setError('This report is no longer available to download.')
    } else {
      setError(description(result))
    }
    setBusyId(null)
  }

  return (
    <>
      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Build a report</h2>
            <p className="muted">Export click activity for your company workspace.</p>
          </div>
        </div>
        <Notice>{error}</Notice>
        <form className="report-form" onSubmit={createReport}>
          <label className="field">
            <span>Workspace</span>
            <input value={user.tenant_name || `Workspace ${user.tenant_id}`} readOnly />
            <small className="field-help">Reports are automatically limited to this workspace.</small>
          </label>
          <div className="report-date-fields">
            <label className="field">
              <span>From</span>
              <input type="date" value={startDate} max={today} required onChange={event => setStartDate(event.target.value)} />
            </label>
            <label className="field">
              <span>To</span>
              <input type="date" value={endDate} max={today} required onChange={event => setEndDate(event.target.value)} />
            </label>
          </div>
          <label className="field">
            <span>File format</span>
            <select value={format} onChange={event => setFormat(event.target.value)}>
              <option value="csv">CSV</option>
              <option value="pdf">PDF</option>
            </select>
          </label>
          <button className="button button-primary" disabled={creating || !startDate || !endDate}>
            {creating ? 'Queueing report…' : 'Generate report'}
          </button>
        </form>
        <p className="form-footnote">Reports are generated in the background. Ready files are available for seven days.</p>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Recent reports</h2>
            <p className="muted">Only reports from {user.tenant_name || 'your company workspace'} are shown.</p>
          </div>
          <button className="button button-quiet button-small" onClick={() => setRefreshKey(value => value + 1)} disabled={loading}>
            Refresh
          </button>
        </div>
        {loading ? <div className="empty-state">Loading reports…</div> : reports.length ? (
          <div className="report-list">
            {reports.map(report => (
              <article className="report-row" key={report.report_id}>
                <div className="report-main">
                  <strong>{localDate(report.start_date)} – {localDate(report.end_date)}</strong>
                  <small>{report.format.toUpperCase()} · Created {localDate(report.created_at)}</small>
                </div>
                <span className={`report-status report-status-${report.status}`} role="status">
                  {report.status}
                </span>
                <div className="report-actions">
                  {report.status === 'ready' && new Date(report.expires_at) > new Date() && (
                    <button className="button button-quiet button-small" disabled={busyId === report.report_id} onClick={() => downloadReport(report)}>
                      Download {report.format.toUpperCase()}
                    </button>
                  )}
                  {report.status === 'failed' && (
                    <button className="button button-quiet button-small" disabled={busyId === report.report_id} onClick={() => retryReport(report)}>
                      {busyId === report.report_id ? 'Retrying…' : 'Try again'}
                    </button>
                  )}
                  {report.status === 'ready' && new Date(report.expires_at) <= new Date() && <small className="muted">Expired</small>}
                </div>
              </article>
            ))}
          </div>
        ) : <div className="empty-state">No reports yet. Generate one to see it here.</div>}
        {nextCursor && <div className="report-pagination">
          <button className="button button-quiet" onClick={loadMore} disabled={loadingMore}>
            {loadingMore ? 'Loading…' : 'Load more reports'}
          </button>
        </div>}
      </section>
    </>
  )
}
