import React, { useEffect, useState } from 'react'
import { clearHistory, clearTokens, description, getTokens, request, setTokens, snapshot, subscribe } from './api.js'
import { Form, specs } from './forms.jsx'
import { LinksPanel, NotificationsPanel, WorkspacePanel } from './modules.jsx'
import { ReportsPanel } from './reports.jsx'

const query = new URLSearchParams(location.search)
const inviteToken = query.get('token') || query.get('invitation_token') || ''
const resetToken = query.get('token') || ''
const pathname = location.pathname.toLowerCase()
const initialPage = pathname.includes('accept-invite')
  ? 'accept'
  : pathname.includes('reset-password')
    ? 'reset'
    : pathname.includes('signup')
      ? 'register'
      : pathname.includes('verify-email')
        ? (query.get('email') ? 'verify' : 'register')
        : pathname.includes('forgot-password')
              ? 'forgot'
              : pathname.includes('admin/users')
                ? 'users'
                : pathname.includes('workspaces')
                  ? 'workspaces'
                  : pathname.includes('/links')
                    ? 'links'
                    : pathname.includes('/notifications')
                      ? 'notifications'
                    : pathname.includes('/reports')
                      ? 'reports'
                    : pathname.includes('/security')
                      ? 'security'
                      : pathname.includes('/account')
                        ? 'profile'
                        : 'login'

if (inviteToken || resetToken) history.replaceState(null, '', location.pathname)

const pageTitles = {
  login: 'Welcome back',
  register: 'Create your workspace',
  verify: 'Verify your email',
  forgot: 'Recover your account',
  reset: 'Set a new password',
  accept: 'Join your workspace',
  home: 'Workspace overview',
  users: 'People',
  workspaces: 'Workspaces',
  links: 'Links',
  notifications: 'Notifications',
  reports: 'Reports',
  profile: 'Account settings',
  security: 'Security'
}

const routes = {
  login: '/login',
  register: '/signup',
  verify: '/verify-email',
  forgot: '/forgot-password',
  reset: '/reset-password',
  accept: '/accept-invite',
  home: '/',
  users: '/admin/users',
  workspaces: '/workspaces',
  links: '/links',
  notifications: '/notifications',
  reports: '/reports',
  profile: '/account',
  security: '/security'
}

function Brand({ compact = false }) {
  return (
    <a className="brand" href="/" aria-label="Snip home">
      <span className="brand-mark">s/</span>
      <span className="brand-word">snip<span>.</span>{!compact && <small>LINKS FOR TEAMS</small>}</span>
    </a>
  )
}

function Panel({ id, title, description: subtitle, action, children, className = '' }) {
  return (
    <section id={id} className={`panel ${className}`}>
      {(title || action) && (
        <div className="panel-heading">
          <div>{title && <h2>{title}</h2>}{subtitle && <p className="muted">{subtitle}</p>}</div>
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

function StatusNotice({ children, tone = 'info' }) {
  if (!children) return null
  return <div className={`notice ${tone}`} role="status">{children}</div>
}

function AdminUsers({ onNotice, currentUserId }) {
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('ALL')
  const [refreshKey, setRefreshKey] = useState(0)
  const [busyId, setBusyId] = useState(null)
  const [emailLogs, setEmailLogs] = useState([])
  const [emailLogsError, setEmailLogsError] = useState('')
  const [emailLogsLoading, setEmailLogsLoading] = useState(true)
  const [emailRetryId, setEmailRetryId] = useState(null)

  useEffect(() => {
    let active = true
    async function loadUsers() {
      setLoading(true)
      setError('')
      const result = await request('/admin/users')
      if (!active) return
      if (result.ok && Array.isArray(result.data)) setUsers(result.data)
      else setError(description(result))
      setLoading(false)
    }
    loadUsers()
    return () => { active = false }
  }, [refreshKey])

  useEffect(() => {
    let active = true
    async function loadEmailLogs() {
      setEmailLogsLoading(true)
      setEmailLogsError('')
      const result = await request('/admin/email-logs?limit=50')
      if (!active) return
      if (result.ok && Array.isArray(result.data)) setEmailLogs(result.data)
      else setEmailLogsError(description(result))
      setEmailLogsLoading(false)
    }
    loadEmailLogs()
    return () => { active = false }
  }, [refreshKey])

  const counts = users.reduce((result, user) => {
    result[user.status] = (result[user.status] || 0) + 1
    return result
  }, {})
  const visibleUsers = users.filter(user => {
    const matchesSearch = `${user.name} ${user.email}`.toLowerCase().includes(search.toLowerCase())
    return matchesSearch && (filter === 'ALL' || user.status === filter)
  })

  function refresh() {
    setRefreshKey(value => value + 1)
  }

  async function invitationAction(user, action) {
    if (action === 'revoke' && !window.confirm(`Revoke the invitation for ${user.email}? This immediately invalidates its link.`)) return
    setBusyId(user.invitation_id)
    const path = action === 'resend' ? '/auth/resend-invite' : '/auth/revoke-invite'
    const body = action === 'resend'
      ? { invitation_id: user.invitation_id }
      : { invitation_id: user.invitation_id, reason: 'Revoked by company admin' }
    const result = await request(path, 'POST', body)
    if (result.ok) {
      onNotice(description(result))
      refresh()
    } else {
      setError(description(result))
    }
    setBusyId(null)
  }

  async function updateMember(user, changes, message) {
    setBusyId(user.user_id)
    setError('')
    const result = await request(`/admin/users/${user.user_id}`, 'PATCH', changes)
    if (result.ok) {
      onNotice(message)
      refresh()
    } else {
      setError(description(result))
    }
    setBusyId(null)
  }

  async function sendPasswordReset(user) {
    if (!window.confirm(`Send a password reset link to ${user.email}?`)) return
    setBusyId(user.user_id)
    setError('')
    const result = await request(`/admin/users/${user.user_id}/reset-password`, 'POST', {})
    if (result.ok) onNotice('Password reset link sent.')
    else setError(description(result))
    setBusyId(null)
  }

  async function retryEmail(emailLog) {
    setEmailRetryId(emailLog.email_log_id)
    setEmailLogsError('')
    const result = await request(`/admin/email-logs/${emailLog.email_log_id}/retry`, 'POST', {})
    if (result.ok) {
      onNotice('Email retry queued.')
      refresh()
    } else {
      setEmailLogsError(description(result))
    }
    setEmailRetryId(null)
  }

  const statusLabel = status => ({
    ACTIVE: 'Active',
    DISABLED: 'Disabled',
    INVITE_SENT: 'Invite sent',
    INVITE_EXPIRED: 'Invite expired',
    INVITE_REVOKED: 'Invite revoked'
  }[status] || status)

  return (
    <>
      <Panel
        title="Company users"
        description="Invite teammates using any email domain. Invites use a one-time email link."
        action={<button className="button button-primary" onClick={() => document.getElementById('invite-form')?.scrollIntoView({ behavior: 'smooth' })}>＋ Invite user</button>}
      >
        <div className="status-cards">
          {[
            ['ACTIVE', 'Active', 'green'],
            ['INVITE_SENT', 'Invite sent', 'blue'],
            ['INVITE_EXPIRED', 'Invite expired', 'amber'],
            ['INVITE_REVOKED', 'Invite revoked', 'rose'],
            ['DISABLED', 'Disabled', 'slate']
          ].map(([key, label, tone]) => (
            <button key={key} className={`status-card ${tone} ${filter === key ? 'selected' : ''}`} onClick={() => setFilter(filter === key ? 'ALL' : key)}>
              <span>{label}</span><strong>{counts[key] || 0}</strong>
            </button>
          ))}
        </div>
        <div className="table-tools">
          <label className="search-field"><span className="sr-only">Search users</span><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search name or email" /></label>
          <button className="button button-quiet" onClick={refresh} disabled={loading}>Refresh list</button>
        </div>
        <StatusNotice tone="error">{error}</StatusNotice>
        {loading ? <div className="empty-state">Loading users from the admin API…</div> : visibleUsers.length ? (
          <div className="table-scroll">
            <table className="users-table">
              <thead><tr><th>User</th><th>Company role</th><th>Status</th><th>Last sign-in</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {visibleUsers.map(user => (
                  <tr key={`${user.user_id || 'invite'}-${user.invitation_id || user.email}`}>
                    <td><strong>{user.name}</strong><small>{user.email}</small></td>
                    <td><span className={`role-pill role-${user.role.toLowerCase()}`}>{user.role[0] + user.role.slice(1).toLowerCase()}</span></td>
                    <td><span className={`status-pill status-${user.status.toLowerCase().replaceAll('_', '-')}`}>{statusLabel(user.status)}</span>{user.expires_at && user.status === 'INVITE_SENT' && <small>Expires {new Date(user.expires_at).toLocaleString()}</small>}</td>
                    <td>{user.last_login_at ? new Date(user.last_login_at).toLocaleDateString() : 'Never'}</td>
                    <td className="row-actions">
                      {user.invitation_id && ['INVITE_SENT', 'INVITE_EXPIRED'].includes(user.status) && <>
                        <button className="button button-quiet button-small" disabled={busyId === user.invitation_id} onClick={() => invitationAction(user, 'resend')}>Resend</button>
                        <button className="button button-danger button-small" disabled={busyId === user.invitation_id} onClick={() => invitationAction(user, 'revoke')}>Revoke</button>
                      </>}
                      {user.invitation_id && user.status === 'INVITE_REVOKED' && <span className="muted">Send a fresh invite below</span>}
                      {user.user_id && user.user_id === currentUserId && <span className="muted">Current account</span>}
                      {user.user_id && user.user_id !== currentUserId && <>
                        <select aria-label={`Role for ${user.email}`} className="role-select" value={user.role} disabled={busyId === user.user_id} onChange={event => updateMember(user, { role: event.target.value }, `${user.name}’s role updated.`)}>
                          {['ADMIN', 'COORDINATOR', 'MEMBER', 'VIEWER'].map(role => <option key={role} value={role}>{role[0] + role.slice(1).toLowerCase()}</option>)}
                        </select>
                        {user.status === 'DISABLED'
                          ? <button className="button button-quiet button-small" disabled={busyId === user.user_id} onClick={() => updateMember(user, { is_active: true }, `${user.name} enabled.`)}>Enable</button>
                          : <>
                            <button className="button button-quiet button-small" disabled={busyId === user.user_id} onClick={() => sendPasswordReset(user)}>Reset password</button>
                            <button className="button button-danger button-small" disabled={busyId === user.user_id} onClick={() => {
                              if (window.confirm(`Disable ${user.name}? Their active sessions will be revoked.`)) updateMember(user, { is_active: false }, `${user.name} disabled.`)
                            }}>Disable</button>
                          </>}
                      </>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <div className="empty-state">{users.length ? 'No users match these filters.' : 'No users are available for this company yet.'}</div>}
        <p className="form-footnote">Role changes and account status updates are audited. Disabling a person revokes their active sessions; the final active admin cannot be disabled or demoted.</p>
      </Panel>
      <Panel title="Invitation email delivery" description="Review delivery attempts and retry failed invitation emails.">
        <div className="table-tools">
          <div className="link-summary">{emailLogs.length} recent {emailLogs.length === 1 ? 'email' : 'emails'}</div>
          <button className="button button-quiet button-small" onClick={refresh} disabled={emailLogsLoading}>Refresh</button>
        </div>
        <StatusNotice tone="error">{emailLogsError}</StatusNotice>
        {emailLogsLoading ? <div className="empty-state">Loading email delivery history…</div> : emailLogs.length ? (
          <div className="email-log-list">
            {emailLogs.map(emailLog => (
              <article className="email-log-card" key={emailLog.email_log_id}>
                <div>
                  <strong>{emailLog.recipient_email}</strong>
                  <p>{emailLog.subject}</p>
                  <small>
                    {emailLog.status} · {emailLog.total_attempts} {emailLog.total_attempts === 1 ? 'attempt' : 'attempts'}
                    {emailLog.last_error ? ` · ${emailLog.last_error}` : ''}
                  </small>
                </div>
                {emailLog.status === 'FAILED' && (
                  <button
                    className="button button-quiet button-small"
                    disabled={emailRetryId === emailLog.email_log_id}
                    onClick={() => retryEmail(emailLog)}
                  >
                    {emailRetryId === emailLog.email_log_id ? 'Queueing…' : 'Retry'}
                  </button>
                )}
              </article>
            ))}
          </div>
        ) : <div className="empty-state">No invitation email activity yet.</div>}
      </Panel>
      <Panel id="invite-form" title="Invite a teammate" description="The API accepts Coordinator, Member, or Viewer roles; expiry is 24 hours, 48 hours, or 7 days.">
        <Form spec={specs.invite} onSuccess={() => refresh()} />
      </Panel>
    </>
  )
}

function App() {
  const [page, setPage] = useState(initialPage)
  const [user, setUser] = useState(null)
  const [email, setEmail] = useState(query.get('email') || '')
  const [inviteValue, setInviteValue] = useState(inviteToken)
  const [resetValue, setResetValue] = useState(resetToken)
  const [notice, setNotice] = useState('')
  const [noticeTone, setNoticeTone] = useState('info')
  const [showMonitor, setShowMonitor] = useState(false)
  const [monitorItems, setMonitorItems] = useState(snapshot())

  useEffect(() => {
    return subscribe(() => setMonitorItems(snapshot()))
  }, [])

  function go(next) {
    setPage(next)
    setNotice('')
    history.replaceState(null, '', routes[next] || '/')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  function showNotice(message, tone = 'success') {
    setNotice(message)
    setNoticeTone(tone)
  }

  async function finishLogin(data) {
    try {
      setTokens(data)
      const result = await request('/auth/me')
      if (!result.ok) {
        clearTokens()
        setUser(null)
        showNotice(`Your session could not be verified. ${description(result)}`, 'error')
        return
      }
      setUser(result.data)
      go('home')
      showNotice('You’re signed in to your company workspace.')
    } catch {
      clearTokens()
      setUser(null)
      showNotice('The sign-in response was incomplete. Please try again.', 'error')
    }
  }

  async function signOut() {
    const result = await request('/auth/logout', 'POST')
    if (result.ok || result.status === 401) {
      clearTokens()
      setUser(null)
      go('login')
      showNotice(result.ok ? 'You’ve been signed out.' : 'Your session has expired.')
    } else {
      showNotice(`Sign-out failed. ${description(result)}`, 'error')
    }
  }

  function formSuccess(nextMessage) {
    return () => showNotice(nextMessage)
  }

  const isAuthenticated = Boolean(user)
  const admin = user?.role === 'ADMIN'
  const authPages = ['login', 'register', 'verify', 'forgot', 'reset', 'accept']
  const privatePages = ['home', 'users', 'workspaces', 'links', 'notifications', 'reports', 'profile', 'security']
  const activePage = isAuthenticated
    ? (authPages.includes(page) ? 'home' : page)
    : (privatePages.includes(page) ? 'login' : page)
  const userEmailDomain = user?.email?.split('@')[1]

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Brand />
        {isAuthenticated ? (
          <>
            <div className="company-card">
              <span className="eyebrow">COMPANY</span>
              <strong>{user.tenant_name || userEmailDomain || 'Your workspace'}</strong>
              <small>{userEmailDomain ? `@${userEmailDomain}` : `Tenant ${user.tenant_id}`}</small>
            </div>
            <div className="nav-label">YOUR WORKSPACE</div>
            <button className={`nav-item ${activePage === 'home' ? 'active' : ''}`} onClick={() => go('home')}><span>⌂</span> Overview</button>
            <button className={`nav-item ${activePage === 'workspaces' ? 'active' : ''}`} onClick={() => go('workspaces')}><span>▦</span> Workspaces</button>
            <button className={`nav-item ${activePage === 'links' ? 'active' : ''}`} onClick={() => go('links')}><span>↗</span> Links</button>
            <button className={`nav-item ${activePage === 'notifications' ? 'active' : ''}`} onClick={() => go('notifications')}><span>♧</span> Notifications</button>
            <button className={`nav-item ${activePage === 'reports' ? 'active' : ''}`} onClick={() => go('reports')}><span>▤</span> Reports</button>
            {admin && <>
              <div className="nav-label">ADMIN CONSOLE</div>
              <button className={`nav-item ${activePage === 'users' ? 'active' : ''}`} onClick={() => go('users')}><span>♙</span> People</button>
            </>}
            <div className="nav-label">ACCOUNT</div>
            <button className={`nav-item ${activePage === 'profile' ? 'active' : ''}`} onClick={() => go('profile')}><span>◉</span> My account</button>
            <button className={`nav-item ${activePage === 'security' ? 'active' : ''}`} onClick={() => go('security')}><span>◇</span> Security</button>
          </>
        ) : (
          <>
            <div className="nav-label">GET STARTED</div>
            <button className={`nav-item ${activePage === 'login' ? 'active' : ''}`} onClick={() => go('login')}><span>↪</span> Sign in</button>
            <button className={`nav-item ${activePage === 'register' ? 'active' : ''}`} onClick={() => go('register')}><span>＋</span> Create workspace</button>
            <div className="sidebar-callout">
              <span className="eyebrow">BUILT FOR TEAMS</span>
              <p>Short links your whole company can manage, share, and measure.</p>
            </div>
          </>
        )}
        <div className="sidebar-bottom">
          <span className="online-dot" /> API-connected interface
          <small>SNIP · MODULE 2 FOUNDATION</small>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">SNIP <span>/</span> {isAuthenticated ? (activePage === 'users' ? 'ADMIN CONSOLE' : 'WORKSPACE') : 'ACCOUNT'}</div>
          <div className="topbar-actions">
            <button className="button button-quiet button-small" onClick={() => setShowMonitor(value => !value)}>{showMonitor ? 'Hide' : 'Show'} API activity</button>
            {isAuthenticated && <><span className="role-pill role-admin">{user.role}</span><button className="avatar" aria-label="Sign out" title="Sign out" onClick={signOut}>{user.user_name?.[0]?.toUpperCase() || 'U'}</button></>}
          </div>
        </header>

        <div className="page-content">
          <div className="page-heading">
            <span className="eyebrow">{isAuthenticated ? 'SNIP · TEAM WORKSPACE' : 'SNIP · SECURE TEAM LINKS'}</span>
            <h1>{pageTitles[activePage] || 'Snip'}</h1>
            <p>{isAuthenticated
              ? `${user.user_name} · ${user.role[0] + user.role.slice(1).toLowerCase()}${userEmailDomain ? ` · @${userEmailDomain}` : ''}`
              : 'One place to create, share, and understand every team link.'}</p>
          </div>

          <StatusNotice tone={noticeTone}>{notice}</StatusNotice>

          {showMonitor && <Panel title="Recent API activity" description="Real backend requests only. Sensitive values are masked.">
            <button className="button button-quiet button-small" onClick={clearHistory}>Clear activity</button>
            {monitorItems.length ? <div className="activity-list">{monitorItems.slice(0, 8).map((item, index) => <div className="activity-row" key={`${item.path}-${index}`}><strong>{item.method}</strong><code>{item.path}</code><span className={item.status >= 200 && item.status < 300 ? 'text-success' : 'text-muted'}>{item.status || 'Network error'}</span><small>{item.ms} ms</small></div>)}</div> : <p className="muted">No requests yet.</p>}
          </Panel>}

          {!isAuthenticated && <div className="auth-layout">
            <section className="auth-main">
              {activePage === 'login' && <Panel title="Sign in to Snip" description="Use your company email and password to continue.">
                <Form spec={specs.login} initial={{ email }} onSuccess={finishLogin} />
                <div className="form-links"><button className="text-link" onClick={() => go('forgot')}>Forgot password?</button><button className="text-link" onClick={() => go('register')}>Create a workspace</button></div>
              </Panel>}

              {activePage === 'register' && <Panel title="Set up your company" description="Your work-email domain identifies your company. Personal email domains cannot create a workspace.">
                <Form spec={specs.register} onSuccess={(data, body) => {
                  setEmail(body.email)
                  if (data?.next_step === 'LOGIN') {
                    go('login')
                    showNotice('Workspace created. Sign in with your email and password.')
                  } else {
                    go('verify')
                    showNotice('Workspace request received. Enter the six-digit code sent to your work email.')
                  }
                }} />
              </Panel>}

              {activePage === 'verify' && <Panel title="Check your work email" description={`Enter the 6-digit code sent to ${email || 'your email'}. It expires after 10 minutes.`}>
                <Form spec={specs.verify} initial={{ email }} onSuccess={() => {
                  go('login')
                  showNotice('Email verified. Your workspace is active; sign in to continue.')
                }} />
                <div className="divider" />
                <Form spec={specs.resend} initial={{ email }} onSuccess={formSuccess('If verification is pending, a new code will be sent.') } />
              </Panel>}

              {activePage === 'forgot' && <Panel title="Recover your account" description="If the account is eligible, recovery instructions will be sent.">
                <Form spec={specs.forgot} initial={{ email }} onSuccess={formSuccess('If your account is eligible, recovery instructions will be sent. Check your email, including spam.') } />
                <button className="text-link" onClick={() => go('reset')}>I already have a reset code or link</button>
              </Panel>}

              {activePage === 'reset' && <Panel title="Choose a new password" description="A successful password reset signs out all other sessions.">
                <Form spec={specs.reset} initial={{ email, token: resetValue, reset_type: resetValue ? 'MAGIC_LINK' : 'OTP' }} onSuccess={() => {
                  clearTokens()
                  setUser(null)
                  setResetValue('')
                  go('login')
                  showNotice('Password reset successful. Sign in with your new password.')
                }} />
              </Panel>}

              {activePage === 'accept' && <Panel title="Accept your invitation" description="Your email is verified by this one-time invitation link. Set a password to join—no OTP required.">
                <Form spec={specs.accept} initial={{ invitation_token: inviteValue }} onSuccess={finishLogin} />
                <p className="form-footnote"><span className="verified-badge">✓ Verified email</span> Invitation links are single-use and expire on the date shown in your email.</p>
              </Panel>}
            </section>
            <aside className="auth-aside">
              <div className="aside-art"><div className="art-glow" /><div className="art-card"><span className="art-mark">s/</span><span className="art-line wide" /><span className="art-line" /><div className="art-link">snip.to/<b>launch-day</b><span>↗</span></div><div className="art-bars"><i /><i /><i /><i /><i /><i /><i /></div><div className="art-footer"><span>LINK ACTIVE</span><b>●</b></div></div></div>
              <h2>Small links.<br />Big team energy.</h2>
              <p>Create trusted links with clear ownership, team access, and click insights—all in one workspace.</p>
              <div className="benefit-list"><span>✓ Company-domain onboarding</span><span>✓ Role-based collaboration</span><span>✓ Change destinations anytime</span></div>
            </aside>
          </div>}

          {isAuthenticated && <div className="workspace-content">
            {activePage === 'home' && <>
              <div className="welcome-strip"><div><span className="eyebrow">YOUR COMPANY</span><h2>Good to have you, {user.user_name.split(' ')[0]}.</h2><p className="muted">Your account is active and connected to the Snip API.</p></div><span className={`role-pill role-${user.role.toLowerCase()}`}>{user.role}</span></div>
              <div className="metric-grid">
                <div className="metric-card"><span>Company role</span><strong>{user.role[0] + user.role.slice(1).toLowerCase()}</strong><small>Access follows backend permissions</small></div>
                <div className="metric-card"><span>Company domain</span><strong>{userEmailDomain ? `@${userEmailDomain}` : 'Verified'}</strong><small>Tenant ID {user.tenant_id}</small></div>
                <div className="metric-card"><span>Account status</span><strong className="metric-active"><i /> Active</strong><small>Session verified just now</small></div>
              </div>
              {admin && <Panel title="Admin console" description="Manage teammates and invitations for your company." action={<button className="button button-primary" onClick={() => go('users')}>Manage people</button>}>
                <div className="module-status"><span className="module-icon">♙</span><div><strong>People & invitations</strong><p className="muted">Invite teammates, review statuses, resend, or revoke pending invites.</p></div></div>
              </Panel>}
              <Panel title="Workspace tools" description="Manage your company workspace, create team links, and review their performance.">
                <div className="module-grid">
                  <button className="module-tile" onClick={() => go('workspaces')}><span>▦</span><strong>Workspaces</strong><small>Company details and member totals</small></button>
                  <button className="module-tile" onClick={() => go('links')}><span>↗</span><strong>Links & QR codes</strong><small>Create and manage short links</small></button>
                  <button className="module-tile" onClick={() => go('links')}><span>◷</span><strong>Click analytics</strong><small>Daily link performance</small></button>
                  <button className="module-tile" onClick={() => go('reports')}><span>▤</span><strong>Reports</strong><small>Export workspace click data</small></button>
                </div>
              </Panel>
            </>}

            {activePage === 'users' && admin && <AdminUsers currentUserId={user.user_id} onNotice={message => showNotice(message)} />}
            {activePage === 'workspaces' && <WorkspacePanel user={user} onNotice={message => showNotice(message)} onNavigate={go} />}
            {activePage === 'links' && <LinksPanel user={user} onNotice={message => showNotice(message)} />}
            {activePage === 'notifications' && <NotificationsPanel />}
            {activePage === 'reports' && <ReportsPanel user={user} />}
            {activePage === 'profile' && <Panel title="Your account" description="Details returned by the authenticated /auth/me endpoint.">
              <dl className="profile-list">{[['Name', user.user_name], ['Email', user.email], ['Role', user.role], ['Tenant ID', user.tenant_id], ['User ID', user.user_id]].map(([label, value]) => <React.Fragment key={label}><dt>{label}</dt><dd>{value}</dd></React.Fragment>)}</dl>
            </Panel>}
            {activePage === 'security' && <SecurityPanel onSignOut={signOut} />}
          </div>}

          <footer className="page-footer"><span>SNIP · Chennai, India</span><span>Secure team links, made simple.</span></footer>
        </div>
      </main>
    </div>
  )
}

function SecurityPanel({ onSignOut }) {
  const [message, setMessage] = useState('')
  const [tone, setTone] = useState('info')
  const [busy, setBusy] = useState(false)

  async function refreshSession() {
    setBusy(true)
    setMessage('')
    const currentRefresh = getTokens().refresh_token
    if (!currentRefresh) {
      setTone('error')
      setMessage('Refresh token is not available in this browser session. Sign in again.')
      setBusy(false)
      return
    }
    const result = await request('/auth/refresh', 'POST', { refresh_token: currentRefresh }, { auth: false })
    if (result.ok) {
      try {
        setTokens(result.data)
        setTone('success')
        setMessage('Session refreshed. The previous refresh token has been rotated.')
      } catch {
        setTone('error')
        setMessage('The server returned an incomplete session response.')
      }
    } else {
      setTone('error')
      setMessage(description(result))
    }
    setBusy(false)
  }

  return <Panel title="Security & sessions" description="Your authenticated session is protected by the backend. Password reset revokes all sessions.">
    <div className="security-actions"><button className="button button-primary" onClick={refreshSession} disabled={busy}>{busy ? 'Refreshing…' : 'Refresh session'}</button><button className="button button-quiet" onClick={onSignOut}>Sign out</button></div>
    <StatusNotice tone={tone}>{message}</StatusNotice>
    <div className="security-note"><strong>Session behavior</strong><p className="muted">Access tokens are kept in memory only. Reloading this page signs you out locally; use Sign out to revoke the session on the server.</p></div>
  </Panel>
}

export default App
