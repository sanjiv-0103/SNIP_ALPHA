import React, { useEffect, useState } from 'react'
import { description, request } from './api.js'

function Panel({ title, description: subtitle, action, children }) {
  return (
    <section className="panel">
      {(title || action) && <div className="panel-heading"><div>{title && <h2>{title}</h2>}{subtitle && <p className="muted">{subtitle}</p>}</div>{action}</div>}
      {children}
    </section>
  )
}

function Notice({ children, tone = 'error' }) {
  return children ? <div className={`notice ${tone}`} role="status">{children}</div> : null
}

export function WorkspacePanel({ user, onNotice, onNavigate }) {
  const [workspace, setWorkspace] = useState(null)
  const [name, setName] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const isAdmin = user.role === 'ADMIN'

  useEffect(() => {
    let active = true
    async function loadWorkspace() {
      setLoading(true)
      setError('')
      const result = await request('/backend-api/workspaces/current')
      if (!active) return
      if (result.ok) {
        setWorkspace(result.data)
        setName(result.data.tenant_name || '')
      } else {
        setError(description(result))
      }
      setLoading(false)
    }
    loadWorkspace()
    return () => { active = false }
  }, [refreshKey])

  async function saveName(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    const result = await request('/backend-api/workspaces/current', 'PATCH', { tenant_name: name })
    if (result.ok) {
      setWorkspace(result.data)
      setName(result.data.tenant_name)
      onNotice('Workspace name updated.')
    } else {
      setError(description(result))
    }
    setSaving(false)
  }

  return (
    <>
      <Panel title="Your company workspace" description="Your company email domain identifies the workspace. Admins can invite users from other domains.">
        <Notice>{error}</Notice>
        {loading ? <div className="empty-state">Loading workspace details…</div> : workspace && <>
          <div className="workspace-summary">
            <div className="workspace-mark">▦</div>
            <div className="workspace-identity">
              <span className="eyebrow">WORKSPACE #{workspace.tenant_id}</span>
              <h3>{workspace.tenant_name}</h3>
              <p>{workspace.email_domain}</p>
            </div>
            <span className={`status-pill ${workspace.is_active ? 'status-active' : 'status-disabled'}`}>{workspace.is_active ? 'Active' : 'Inactive'}</span>
          </div>
          <div className="workspace-metrics">
            <div className="metric-card"><span>People</span><strong>{workspace.active_member_count}<small> / {workspace.member_count} total</small></strong></div>
            <div className="metric-card"><span>Active links</span><strong>{workspace.link_count}</strong></div>
            <div className="metric-card"><span>Your role</span><strong>{workspace.current_user_role[0] + workspace.current_user_role.slice(1).toLowerCase()}</strong></div>
          </div>
          {isAdmin ? (
            <form className="workspace-name-form" onSubmit={saveName}>
              <label className="field"><span>Workspace name</span><input value={name} onChange={event => setName(event.target.value)} minLength="2" maxLength="100" required /></label>
              <button className="button button-primary" disabled={saving || name.trim() === workspace.tenant_name}>{saving ? 'Saving…' : 'Save name'}</button>
            </form>
          ) : <p className="form-footnote">Only workspace admins can change the company workspace name.</p>}
          <p className="form-footnote">Created {new Date(workspace.created_at).toLocaleDateString()} · Workspace creation and activation happen during company registration.</p>
        </>}
      </Panel>
      <Panel title="Manage this workspace" description="Invite people, create short links, and review usage without leaving your company workspace.">
        <div className="workspace-actions">
          {isAdmin && <button className="button button-primary" onClick={() => onNavigate('users')}>Manage people</button>}
          <button className="button button-quiet" onClick={() => onNavigate('links')}>Open links</button>
          <button className="button button-quiet" onClick={() => setRefreshKey(value => value + 1)} disabled={loading}>Refresh details</button>
        </div>
      </Panel>
    </>
  )
}

export function LinksPanel({ user, onNotice }) {
  const [links, setLinks] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [includeTrashed, setIncludeTrashed] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)
  const [busyId, setBusyId] = useState(null)
  const [draft, setDraft] = useState({ title: '', destination_url: '', slug: '' })
  const [editingId, setEditingId] = useState(null)
  const [editDraft, setEditDraft] = useState(null)
  const [analytics, setAnalytics] = useState(null)
  const [qr, setQr] = useState(null)
  const [shareFormId, setShareFormId] = useState(null)
  const [shares, setShares] = useState([])
  const [sharesLoading, setSharesLoading] = useState(false)
  const [shareDraft, setShareDraft] = useState({ email: '', expires_at: '' })
  const canCreate = user.role !== 'VIEWER'

  useEffect(() => {
    let active = true
    async function loadLinks() {
      setLoading(true)
      setError('')
      const result = await request(`/backend-api/links${includeTrashed ? '?include_trashed=true' : ''}`)
      if (!active) return
      if (result.ok && Array.isArray(result.data)) setLinks(result.data)
      else setError(description(result))
      setLoading(false)
    }

    loadLinks()
    return () => { active = false }
  }, [includeTrashed, refreshKey])

  async function submitLink(event) {
    event.preventDefault()
    setError('')
    const body = {
      title: draft.title.trim() || null,
      destination_url: draft.destination_url.trim(),
      ...(draft.slug.trim() ? { slug: draft.slug.trim() } : {})
    }
    const result = await request('/backend-api/links', 'POST', body)
    if (result.ok) {
      setDraft({ title: '', destination_url: '', slug: '' })
      setRefreshKey(value => value + 1)
      onNotice('Short link created.')
    } else {
      setError(description(result))
    }
  }

  async function updateLink(link, changes, message) {
    setBusyId(link.link_id)
    setError('')
    const result = await request(`/backend-api/links/${link.link_id}`, 'PATCH', changes)
    if (result.ok) {
      setEditingId(null)
      setEditDraft(null)
      setRefreshKey(value => value + 1)
      onNotice(message)
    } else {
      setError(description(result))
    }
    setBusyId(null)
  }

  async function trashLink(link) {
    if (!window.confirm(`Move “${link.title || link.slug}” to Trash?`)) return
    setBusyId(link.link_id)
    setError('')
    const result = await request(`/backend-api/links/${link.link_id}`, 'DELETE')
    if (result.ok) {
      setRefreshKey(value => value + 1)
      onNotice('Link moved to Trash.')
    } else {
      setError(description(result))
    }
    setBusyId(null)
  }

  async function restoreLink(link) {
    setBusyId(link.link_id)
    setError('')
    const result = await request(`/backend-api/links/${link.link_id}/restore`, 'POST', {})
    if (result.ok) {
      setRefreshKey(value => value + 1)
      onNotice('Link restored.')
    } else {
      setError(description(result))
    }
    setBusyId(null)
  }

  async function loadAnalytics(link) {
    setError('')
    setAnalytics(null)
    const result = await request(`/backend-api/links/${link.link_id}/analytics?days=7`)
    if (result.ok) setAnalytics(result.data)
    else setError(description(result))
  }

  async function loadQr(link) {
    setError('')
    setQr(null)
    const result = await request(`/backend-api/links/${link.link_id}/qr`)
    if (result.ok) setQr({ ...result.data, linkId: link.link_id })
    else setError(description(result))
  }

  async function openShareForm(link) {
    setShareFormId(link.link_id)
    setShares([])
    setSharesLoading(true)
    setError('')
    const result = await request(`/backend-api/links/${link.link_id}/shares`)
    if (result.ok) setShares(result.data)
    else setError(description(result))
    setSharesLoading(false)
    const expiry = new Date()
    expiry.setDate(expiry.getDate() + 7)
    expiry.setMinutes(expiry.getMinutes() - expiry.getTimezoneOffset())
    setShareDraft({ email: '', expires_at: expiry.toISOString().slice(0, 16) })
  }

  async function shareLink(event, link) {
    event.preventDefault()
    setError('')
    const result = await request(`/backend-api/links/${link.link_id}/shares`, 'POST', {
      email: shareDraft.email,
      expires_at: new Date(shareDraft.expires_at).toISOString()
    })
    if (result.ok) {
      setShares(current => [...current.filter(share => share.user_id !== result.data.user_id), result.data])
      setShareDraft({ ...shareDraft, email: '' })
      onNotice('Link shared with the Viewer.')
    } else {
      setError(description(result))
    }
  }

  async function revokeShare(link, share) {
    setError('')
    const result = await request(`/backend-api/links/${link.link_id}/shares/${share.share_id}`, 'DELETE')
    if (result.ok) {
      setShares(current => current.filter(item => item.share_id !== share.share_id))
      onNotice('Link share revoked.')
    } else {
      setError(description(result))
    }
  }

  async function copyLink(link) {
    try {
      await navigator.clipboard.writeText(link.short_url)
      onNotice('Short link copied to clipboard.')
    } catch {
      setError('Clipboard access was denied. Copy the short URL from the link row.')
    }
  }

  function canManage(link) {
    return ['ADMIN', 'COORDINATOR'].includes(user.role) || link.created_by === user.user_id
  }

  const maxClicks = analytics ? Math.max(1, ...analytics.daily_clicks.map(day => day.clicks)) : 1

  return (
    <>
      {canCreate && !includeTrashed && <Panel title="Create a short link" description="Use a complete http:// or https:// destination. Custom short codes must be unique.">
        <form className="link-create-form" onSubmit={submitLink}>
          <label className="field"><span>Destination URL</span><input type="url" required maxLength="2048" placeholder="https://example.com/product" value={draft.destination_url} onChange={event => setDraft({ ...draft, destination_url: event.target.value })} /></label>
          <label className="field"><span>Link name <small>(optional)</small></span><input maxLength="140" placeholder="Campaign or link purpose" value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })} /></label>
          <label className="field"><span>Custom short code <small>(optional)</small></span><input minLength="3" maxLength="32" pattern="[a-z0-9](?:[a-z0-9]|_|-){1,30}[a-z0-9]" placeholder="spring-launch" value={draft.slug} onChange={event => setDraft({ ...draft, slug: event.target.value })} /><small className="field-help">Lowercase letters, numbers, hyphens, and underscores.</small></label>
          <button className="button button-primary">Create link</button>
        </form>
      </Panel>}

      <Panel
        title={includeTrashed ? 'Trash' : 'Your links'}
        description={includeTrashed ? 'Restore links to make them available again.' : 'Links are shared with your company workspace; edits follow your role and link ownership.'}
        action={<button className="button button-quiet button-small" onClick={() => setIncludeTrashed(value => !value)}>{includeTrashed ? 'View active links' : 'View Trash'}</button>}
      >
        <Notice>{error}</Notice>
        <div className="table-tools">
          <div className="link-summary">{links.length} {links.length === 1 ? 'link' : 'links'} {includeTrashed ? 'in Trash' : 'in this workspace'}</div>
          <button className="button button-quiet button-small" onClick={() => setRefreshKey(value => value + 1)} disabled={loading}>Refresh</button>
        </div>
        {loading ? <div className="empty-state">Loading links…</div> : links.length ? (
          <div className="link-list">
            {links.map(link => {
              const manageable = canManage(link)
              return <article className="link-card" key={link.link_id}>
                <div className="link-card-heading">
                  <div className="link-card-title">
                    <strong>{link.title || 'Untitled link'}</strong>
                    <span className="link-code">/{link.slug}</span>
                  </div>
                  <span className={`status-pill ${link.is_trashed ? 'status-disabled' : link.is_active ? 'status-active' : 'status-invite-expired'}`}>{link.is_trashed ? 'In Trash' : link.is_active ? 'Active' : 'Paused'}</span>
                </div>
                <div className="link-card-urls">
                  <a href={link.short_url} target="_blank" rel="noreferrer">{link.short_url}</a>
                  <a className="link-destination" href={link.destination_url} target="_blank" rel="noreferrer">{link.destination_url}</a>
                </div>
                <div className="link-card-meta"><span>{link.click_count} clicks</span><span>Created {new Date(link.created_at).toLocaleDateString()}</span></div>
                <div className="link-actions">
                  <button className="button button-quiet button-small" onClick={() => copyLink(link)}>Copy</button>
                  {!link.is_trashed && <button className="button button-quiet button-small" onClick={() => loadAnalytics(link)}>Analytics</button>}
                  {!link.is_trashed && <button className="button button-quiet button-small" onClick={() => loadQr(link)}>QR code</button>}
                  {!link.is_trashed && manageable && <button className="button button-quiet button-small" onClick={() => {
                    setEditingId(link.link_id)
                    setEditDraft({ title: link.title || '', destination_url: link.destination_url, slug: link.slug })
                  }}>Edit</button>}
                  {!link.is_trashed && manageable && <button className="button button-quiet button-small" onClick={() => openShareForm(link)}>Share</button>}
                  {!link.is_trashed && manageable && <button className="button button-quiet button-small" disabled={busyId === link.link_id} onClick={() => updateLink(link, { is_active: !link.is_active }, link.is_active ? 'Link paused.' : 'Link activated.')}>{link.is_active ? 'Pause' : 'Activate'}</button>}
                  {manageable && (link.is_trashed
                    ? <button className="button button-primary button-small" disabled={busyId === link.link_id} onClick={() => restoreLink(link)}>Restore</button>
                    : <button className="button button-danger button-small" disabled={busyId === link.link_id} onClick={() => trashLink(link)}>Trash</button>)}
                </div>
                {editingId === link.link_id && editDraft && <form className="link-edit-form" onSubmit={event => {
                  event.preventDefault()
                  updateLink(link, editDraft, 'Link updated.')
                }}>
                  <label className="field"><span>Name</span><input maxLength="140" value={editDraft.title} onChange={event => setEditDraft({ ...editDraft, title: event.target.value })} /></label>
                  <label className="field"><span>Destination URL</span><input type="url" required maxLength="2048" value={editDraft.destination_url} onChange={event => setEditDraft({ ...editDraft, destination_url: event.target.value })} /></label>
                  <label className="field"><span>Short code</span><input minLength="3" maxLength="32" pattern="[a-z0-9](?:[a-z0-9]|_|-){1,30}[a-z0-9]" required value={editDraft.slug} onChange={event => setEditDraft({ ...editDraft, slug: event.target.value })} /></label>
                  <div className="link-actions"><button className="button button-primary button-small" disabled={busyId === link.link_id}>Save changes</button><button type="button" className="button button-quiet button-small" onClick={() => { setEditingId(null); setEditDraft(null) }}>Cancel</button></div>
                </form>}
                {shareFormId === link.link_id && manageable && <div className="link-sharing">
                  <div className="link-sharing-heading"><strong>Share with a Viewer</strong><button className="text-link" onClick={() => setShareFormId(null)}>Close</button></div>
                  <form className="share-form" onSubmit={event => shareLink(event, link)}>
                    <label className="field"><span>Accepted Viewer email</span><input type="email" required value={shareDraft.email} onChange={event => setShareDraft({ ...shareDraft, email: event.target.value })} placeholder="viewer@company.com" /></label>
                    <label className="field"><span>Access ends</span><input type="datetime-local" required value={shareDraft.expires_at} onChange={event => setShareDraft({ ...shareDraft, expires_at: event.target.value })} /></label>
                    <button className="button button-primary button-small">Share link</button>
                  </form>
                  {sharesLoading ? <p className="muted">Loading current shares…</p> : shares.length ? <div className="share-list">{shares.map(share => <div className="share-row" key={share.share_id}><span>{share.email}<small>Access ends {new Date(share.expires_at).toLocaleString()}</small></span><button className="button button-danger button-small" onClick={() => revokeShare(link, share)}>Revoke</button></div>)}</div> : <p className="muted">No Viewer shares yet. The Viewer must accept their workspace invite first.</p>}
                </div>}
              </article>
            })}
          </div>
        ) : <div className="empty-state">{includeTrashed ? 'Trash is empty.' : 'No links yet. Create your first short link above.'}</div>}
        {!canCreate && !includeTrashed && <p className="form-footnote">Viewer access is read-only. Ask a workspace admin or coordinator to create or manage links.</p>}
      </Panel>

      {analytics && <Panel title="Click analytics" description="Daily clicks for the last seven days. No visitor IP addresses are stored.">
        <div className="analytics-total"><strong>{analytics.total_clicks}</strong><span>total clicks</span></div>
        <div className="click-chart">{analytics.daily_clicks.map(day => <div className="chart-day" key={day.date} title={`${day.date}: ${day.clicks} clicks`}><span className="chart-bar" style={{ height: `${Math.max(4, day.clicks / maxClicks * 100)}%` }} /><small>{new Date(`${day.date}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short' })}</small></div>)}</div>
      </Panel>}
      {qr && <Panel title="QR code" description="Download this code or scan it to open the short link.">
        <div className="qr-download"><img src={qr.image_url || qr.image_data_uri} alt={`QR code for ${qr.filename}`} /><a className="button button-primary"href={qr.image_data_uri}download={qr.filename}>Download PNG</a><button className="button button-quiet" onClick={() => setQr(null)}>Close</button></div>
      </Panel>}
    </>
  )
}

export function NotificationsPanel() {
  const [notifications, setNotifications] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true
    async function loadNotifications() {
      setLoading(true)
      setError('')
      const result = await request('/backend-api/notifications?limit=50')
      if (!active) return
      if (result.ok && Array.isArray(result.data)) setNotifications(result.data)
      else setError(description(result))
      setLoading(false)
    }
    loadNotifications()
    return () => { active = false }
  }, [refreshKey])

  return (
    <Panel title="Notifications" description="Recent links shared directly with you.">
      <Notice>{error}</Notice>
      <div className="table-tools">
        <div className="link-summary">{notifications.length} recent {notifications.length === 1 ? 'notification' : 'notifications'}</div>
        <button className="button button-quiet button-small" onClick={() => setRefreshKey(value => value + 1)} disabled={loading}>Refresh</button>
      </div>
      {loading ? <div className="empty-state">Loading notifications…</div> : notifications.length ? (
        <div className="notification-list">
          {notifications.map(notification => (
            <article className="notification-card" key={notification.notification_id}>
              <div>
                <strong>{notification.shared_by} shared a link with you</strong>
                <p>{notification.link_title || notification.link_slug}</p>
                <small>Access ends {new Date(notification.expires_at).toLocaleString()}</small>
              </div>
              <a className="button button-quiet button-small" href={notification.link_url} target="_blank" rel="noreferrer">Open link</a>
            </article>
          ))}
        </div>
      ) : <div className="empty-state">No notifications yet.</div>}
    </Panel>
  )
}