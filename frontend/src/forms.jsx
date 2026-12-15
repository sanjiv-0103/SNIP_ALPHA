import React, { useState } from 'react'
import { description, request } from './api.js'

const email = { name: 'email', label: 'Work email', type: 'email', autoComplete: 'email' }
const password = { name: 'password', label: 'Password', type: 'password', minLength: 12, maxLength: 128, autoComplete: 'current-password' }
const newPassword = { ...password, autoComplete: 'new-password', passwordRules: true, help: 'At least 12 characters with uppercase, lowercase, a number, and a symbol. Don’t include your name or company name.' }
const confirmPassword = { ...newPassword, name: 'confirm_password', label: 'Confirm password', passwordRules: false }

export const specs = {
  register: {
    title: 'Create workspace',
    path: '/auth/register',
    auth: false,
    fields: [
      { name: 'full_name', label: 'Your full name', minLength: 2, maxLength: 100, autoComplete: 'name' },
      email,
      { name: 'tenant_name', label: 'Company name', minLength: 2, maxLength: 100, autoComplete: 'organization' },
      newPassword,
      { name: 'accept_terms', label: 'I agree to the terms and privacy policy', type: 'checkbox' }
    ]
  },
  verify: {
    title: 'Verify email',
    path: '/auth/verify-email',
    auth: false,
    fields: [email, { name: 'otp', label: 'Six-digit email code', inputMode: 'numeric', pattern: '[0-9]{6}', maxLength: 6, autoComplete: 'one-time-code' }]
  },
  resend: {
    title: 'Resend code',
    path: '/auth/resend-verification',
    auth: false,
    fields: [email]
  },
  login: {
    title: 'Sign in',
    path: '/auth/login',
    auth: false,
    extra: { mfa_code: null },
    fields: [
      email,
      password,
      { name: 'mfa_code', label: 'Authenticator code (if enabled)', inputMode: 'numeric', pattern: '[0-9]{6}', maxLength: 6, autoComplete: 'one-time-code', optional: true, help: 'Leave blank when your account uses password-only sign-in.' }
    ]
  },
  requestLoginOtp: {
    title: 'Email me a sign-in code',
    path: '/auth/request-login-otp',
    auth: false,
    fields: [email]
  },
  verifyLoginOtp: {
    title: 'Verify sign-in code',
    path: '/auth/verify-login-otp',
    auth: false,
    extra: { mfa_code: null },
    fields: [
      email,
      { name: 'otp', label: 'Six-digit email code', inputMode: 'numeric', pattern: '[0-9]{6}', maxLength: 6, autoComplete: 'one-time-code' },
      { name: 'mfa_code', label: 'Authenticator code (if enabled)', inputMode: 'numeric', pattern: '[0-9]{6}', maxLength: 6, autoComplete: 'one-time-code', optional: true }
    ]
  },
  forgot: {
    title: 'Send recovery instructions',
    path: '/auth/forgot-password',
    auth: false,
    fields: [email, { name: 'reset_type', label: 'Recovery method', options: ['OTP', 'MAGIC_LINK'], default: 'OTP' }]
  },
  reset: {
    title: 'Reset password',
    path: '/auth/reset-password',
    auth: false,
    fields: [
      email,
      { name: 'reset_type', label: 'Recovery method', options: ['OTP', 'MAGIC_LINK'], default: 'OTP' },
      { name: 'token', label: 'Email code or reset-link token', type: 'password', maxLength: 128, autoComplete: 'one-time-code' },
      { ...newPassword, name: 'new_password', label: 'New password' },
      confirmPassword
    ]
  },
  invite: {
    title: 'Send invitation',
    path: '/admin/users',
    fields: [
      { name: 'full_name', label: 'Teammate’s name', minLength: 2, maxLength: 100, autoComplete: 'name' },
      email,
      { name: 'role', label: 'Company role', options: ['COORDINATOR', 'MEMBER', 'VIEWER'], default: 'MEMBER' },
      { name: 'expires_in_hours', label: 'Invite expires in', options: [{ value: 24, label: '24 hours' }, { value: 48, label: '48 hours' }, { value: 168, label: '7 days' }], default: 48 },
      { name: 'personal_note', label: 'Personal note (optional)', maxLength: 500, optional: true }
    ]
  },
  accept: {
    title: 'Set password & join',
    path: '/auth/accept-invite',
    auth: false,
    fields: [
      { name: 'invitation_token', label: 'Invitation link token', type: 'password', maxLength: 128, autoComplete: 'off' },
      { ...newPassword, help: 'At least 12 characters with uppercase, lowercase, a number, and a symbol. Don’t include your name or company name.' },
      confirmPassword
    ]
  }
}

function passwordChecks(value) {
  return [
    ['12 or more characters', value.length >= 12],
    ['An uppercase letter', /[A-Z]/.test(value)],
    ['A lowercase letter', /[a-z]/.test(value)],
    ['A number', /\d/.test(value)],
    ['A symbol', /[^A-Za-z0-9\s]/.test(value)]
  ]
}

export function Form({ spec, initial = {}, onSuccess, disabled = false, className = '' }) {
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState(null)
  const [passwordValue, setPasswordValue] = useState(initial.new_password || initial.password || '')

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    const raw = new FormData(form)
    const body = { ...spec.extra }
    for (const field of spec.fields) {
      let value = field.type === 'checkbox' ? raw.has(field.name) : raw.get(field.name)
      if (field.type === 'number' && value !== null) value = Number(value)
      if (field.options && Array.isArray(field.options) && field.options[0]?.value !== undefined) value = Number(value)
      if (field.optional && value === '') value = null
      body[field.name] = value
    }

    if (body.new_password && body.confirm_password && body.new_password !== body.confirm_password) {
      setStatus({ ok: false, text: 'Passwords do not match.' })
      return
    }

    setBusy(true)
    setStatus(null)
    try {
      const result = await request(spec.path, 'POST', body, { auth: spec.auth })
      setStatus({ ok: result.ok, text: description(result), id: result.ok ? result.data?.invitation_id : null })
      for (const field of spec.fields) {
        if (field.type === 'password') {
          const input = form.elements.namedItem(field.name)
          if (input) input.value = ''
        }
      }
      setPasswordValue('')
      if (result.ok && onSuccess) await onSuccess(result.data, body)
    } catch {
      setStatus({ ok: false, text: 'The request could not be completed. Please try again.' })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className={`form ${className}`}>
      <div className="endpoint"><span>POST</span><code>{spec.path}</code></div>
      {spec.fields.map(field => field.type === 'checkbox' ? (
        <label key={field.name} className="checkbox-field">
          <input name={field.name} type="checkbox" required />
          <span>{field.label}</span>
        </label>
      ) : (
        <label key={field.name} className="field">
          <span>{field.label}</span>
          {field.options ? (
            <select name={field.name} defaultValue={initial[field.name] ?? field.default ?? ''} required={!field.optional}>
              {field.options.map(option => {
                const value = typeof option === 'object' ? option.value : option
                const label = typeof option === 'object' ? option.label : option
                return <option key={value} value={value}>{label}</option>
              })}
            </select>
          ) : (
            <input
              name={field.name}
              type={field.type || 'text'}
              defaultValue={initial[field.name] ?? ''}
              required={!field.optional}
              minLength={field.minLength}
              maxLength={field.maxLength}
              min={field.min}
              pattern={field.pattern}
              inputMode={field.inputMode}
              autoComplete={field.autoComplete}
              onChange={field.passwordRules ? event => setPasswordValue(event.target.value) : undefined}
            />
          )}
          {field.help && <small className="field-help">{field.help}</small>}
          {field.passwordRules && passwordValue && (
            <ul className="password-checks">
              {passwordChecks(passwordValue).map(([rule, passed]) => <li className={passed ? 'passed' : ''} key={rule}>{passed ? '✓' : '○'} {rule}</li>)}
            </ul>
          )}
        </label>
      ))}
      <button className="button button-primary form-submit" disabled={busy || disabled}>{busy ? 'Please wait…' : spec.title}</button>
      {status && <div role="status" className={`notice ${status.ok ? 'success' : 'error'}`}>{status.text}{status.id != null && <div>Invitation ID: {status.id}</div>}</div>}
    </form>
  )
}
