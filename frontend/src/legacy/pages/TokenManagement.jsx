
import {useState} from 'react'
import {
  apiRequest,setTokens,getAccessToken,
  getRefreshToken,clearTokens
} from '../services/api'

function decodeJWT(token){
  try{
    const segment=token.split('.')[1]
    const base64=segment.replace(/-/g,'+').replace(/_/g,'/')
    const padded=base64.padEnd(
      Math.ceil(base64.length/4)*4,'='
    )
    const bytes=Uint8Array.from(atob(padded),c=>c.charCodeAt(0))
    return JSON.parse(new TextDecoder().decode(bytes))
  }catch{
    return null
  }
}

export default function TokenManagement({page}){
  const [message,setMessage]=useState('')
  const [busy,setBusy]=useState(false)
  const [,update]=useState(0)

  const token=getAccessToken()
  const claims=token?decodeJWT(token):null

  const safeClaims=claims?{
    sub:claims.sub,
    tenant_id:claims.tenant_id,
    type:claims.type,
    iss:claims.iss,
    aud:claims.aud,
    iat:claims.iat,
    exp:claims.exp
  }:null

  async function perform(action){
    setBusy(true)

    if(action==='profile'){
      const result=await apiRequest('/auth/me')
      setMessage(
        result.ok
          ?`Authenticated user: ${result.data.user_name} | Role: ${result.data.role}`
          :`Profile request failed: HTTP ${result.status}`
      )
    }

    if(action==='refresh'){
      const oldRefresh=getRefreshToken()

      if(!oldRefresh){
        setMessage('Login first to obtain a refresh token.')
      }else{
        const result=await apiRequest(
          '/auth/refresh','POST',
          {refresh_token:oldRefresh}
        )

        if(result.ok){
          setTokens(result.data)
          const rotated=oldRefresh!==getRefreshToken()
          setMessage(
            rotated
              ?'Access token refreshed and refresh token rotated.'
              :'Access token refreshed; rotation not observed.'
          )
        }else{
          setMessage(`Refresh failed: HTTP ${result.status}`)
        }
      }
    }

    if(action==='logout'){
      const result=await apiRequest('/auth/logout','POST')

      if(result.ok){
        clearTokens()
        setMessage('Logout successful. Local tokens cleared.')
      }else{
        setMessage(`Logout failed: HTTP ${result.status}`)
      }
    }

    update(old=>old+1)
    setBusy(false)
  }

  return (
    <>
      <section className="panel">
        <h2>{page==='jwt'?'JWT & Refresh Tokens':'Session Management'}</h2>

        <div className="stats-grid token-stats">
          <div className="stat">
            <span>Access Token</span>
            <h2>{token?'Available':'Missing'}</h2>
          </div>
          <div className="stat">
            <span>Refresh Token</span>
            <h2>{getRefreshToken()?'Available':'Missing'}</h2>
          </div>
        </div>

        <div className="button-group">
          <button className="primary" disabled={busy}
            onClick={()=>perform('profile')}>
            Get Current User
          </button>
          <button className="secondary" disabled={busy}
            onClick={()=>perform('refresh')}>
            Refresh Token
          </button>
          <button className="danger-button" disabled={busy}
            onClick={()=>perform('logout')}>
            Logout
          </button>
        </div>

        {message&&<div className="notice">{message}</div>}
      </section>

      <section className="panel">
        <h2>Decoded JWT Claims</h2>
        <p>Raw tokens are intentionally hidden. Decoding alone does not verify the signature.</p>
        <pre className="terminal">
          {safeClaims
            ?JSON.stringify(safeClaims,null,2)
            :'Login to inspect JWT claims.'}
        </pre>
      </section>

      {page==='sessions'&&(
        <section className="panel">
          <h2>Classic Sessions and Cookies</h2>
          <p>Application sessions currently use JWT and PostgreSQL session records.</p>
          <div className="notice">
            Separate classic cookie-based application login is
            not exposed by the current backend.
          </div>
        </section>
      )}
    </>
  )
}
