
import {useState} from 'react'
import {apiRequest} from '../services/api'

const concepts=[
  ['Password Authentication','Verify user credentials','login'],
  ['Email Verification','Verify registered email using OTP','verification'],
  ['Magic Link','Invite and onboard users','magic'],
  ['JWT Authentication','Access and refresh token management','jwt'],
  ['Session Management','Session lifecycle and logout','sessions'],
  ['RBAC','Role-based authorization','rbac'],
  ['Google Authlib','Library-based Google authentication','google'],
  ['Manual OIDC','Manual OpenID Connect implementation','oidc'],
  ['State, Nonce & PKCE','OAuth security mechanisms','pkce'],
  ['Password Recovery','OTP and Magic Link password reset','reset']
]

export default function Dashboard({onNavigate}){
  const [status,setStatus]=useState('Not checked')
  const [loading,setLoading]=useState(false)

  async function checkBackend(){
    setLoading(true)
    const result=await apiRequest('/')
    setStatus(result.ok?'Connected':'Unavailable')
    setLoading(false)
  }

  return (
    <>
      <div className="page-heading">
        <span className="eyebrow">MODULE 1</span>
        <h1>Authentication Dashboard</h1>
        <p>Explore and test SNIP_ALPHA authentication concepts.</p>
      </div>

      <div className="stats-grid">
        <div className="stat">
          <span>Backend</span>
          <h2>FastAPI</h2>
        </div>
        <div className="stat">
          <span>Database</span>
          <h2>PostgreSQL</h2>
        </div>
        <div className="stat">
          <span>Company Roles</span>
          <h2>4</h2>
        </div>
        <div className="stat">
          <span>API Connection</span>
          <h2>{status}</h2>
        </div>
      </div>

      <section className="panel connection">
        <div>
          <h2>Backend Connectivity</h2>
          <p>FastAPI · 127.0.0.1:8000</p>
        </div>
        <button className="primary" disabled={loading} onClick={checkBackend}>
          {loading?'Checking...':'Test Connection'}
        </button>
      </section>

      <h2 className="section-heading">Authentication Concepts</h2>

      <div className="concept-grid">
        {concepts.map(([title,description,id])=>(
          <button className="concept-card" key={id} onClick={()=>onNavigate(id)}>
            <h3>{title}</h3>
            <p>{description}</p>
            <span>Open module →</span>
          </button>
        ))}
      </div>
    </>
  )
}
