
import {useState} from 'react'

export default function GoogleAuth({page}){
  const [origin,setOrigin]=useState('')
  const [message,setMessage]=useState('')

  function openBackend(path){
    try{
      const url=new URL(origin)

      if(url.protocol!=='https:'){
        setMessage('Enter your HTTPS ngrok backend URL.')
        return
      }

      window.open(
        url.origin+path,
        '_blank',
        'noopener,noreferrer'
      )
      setMessage('')
    }catch{
      setMessage('Enter a valid HTTPS backend URL.')
    }
  }

  if(page==='pkce'){
    return (
      <section className="panel">
        <h2>State, Nonce and PKCE</h2>
        <p>Security mechanisms implemented in our manual OIDC backend.</p>

        <table className="concept-table">
          <tbody>
            <tr>
              <td>State</td>
              <td>Binds the authorization response to the original request.</td>
            </tr>
            <tr>
              <td>Nonce</td>
              <td>Binds the ID token to the authentication request.</td>
            </tr>
            <tr>
              <td>Code verifier</td>
              <td>Random server-side PKCE secret.</td>
            </tr>
            <tr>
              <td>Code challenge</td>
              <td>Base64URL encoded SHA-256 hash of the verifier.</td>
            </tr>
            <tr>
              <td>JWKS</td>
              <td>Google public signing keys.</td>
            </tr>
            <tr>
              <td>RS256</td>
              <td>Digital signature verification.</td>
            </tr>
            <tr>
              <td>UserInfo</td>
              <td>Retrieve and verify the authenticated identity.</td>
            </tr>
          </tbody>
        </table>

        <div className="notice">
          This is a conceptual explanation. Live validation is performed
          by the manual OIDC backend.
        </div>
      </section>
    )
  }

  const manual=page==='oidc'||page==='revoke'
  const linking=page==='link'
  const revoke=page==='revoke'
  const prefix=manual?'/auth/oidc':'/auth/google'

  return (
    <>
      <section className="panel">
        <h2>
          {linking?'Google Account Linking':
            revoke?'Google Token Revocation':
            manual?'Manual Google OIDC':'Google Authlib'}
        </h2>

        <div className="api-form">
          <label className="form-field">
            <span>Current ngrok backend URL</span>
            <input
              type="url"
              placeholder="https://your-domain.ngrok-free.app"
              value={origin}
              onChange={e=>setOrigin(e.target.value)}
            />
          </label>

          <div className="button-group">
            {!linking&&!revoke&&(
              <button className="primary"
                onClick={()=>openBackend(prefix+'/login')}>
                Sign in with Google
              </button>
            )}

            <button className="secondary"
              onClick={()=>openBackend('/docs')}>
              Open HTTPS Swagger
            </button>
          </div>
        </div>

        {message&&<div className="notice error">{message}</div>}

        <div className="notice">
          Keep Google authentication and its completion request
          on the same HTTPS backend origin.
        </div>
      </section>

      <section className="panel">
        <h2>Demonstration steps</h2>

        {linking?(
          <ol className="steps">
            <li>Login through HTTPS Swagger.</li>
            <li>Authorize Swagger with the application access token.</li>
            <li>Execute POST /auth/google/link.</li>
            <li>Supply the existing account password.</li>
            <li>Open the returned authorization URL.</li>
            <li>Verify the mapping in PostgreSQL.</li>
          </ol>
        ):revoke?(
          <ol className="steps">
            <li>Start manual OIDC authentication.</li>
            <li>Complete Google identity verification.</li>
            <li>Keep the application login pending.</li>
            <li>Execute POST /auth/oidc/revoke with an empty JSON object.</li>
            <li>Check the provider revocation result.</li>
          </ol>
        ):(
          <ol className="steps">
            <li>Start Google authorization.</li>
            <li>Select your Google account.</li>
            <li>Google redirects to the backend callback.</li>
            <li>Backend validates the Google identity.</li>
            <li>Open HTTPS Swagger in the same browser.</li>
            <li>Execute POST {prefix}/complete with an empty JSON object.</li>
          </ol>
        )}

        <div className="notice">
          A verified and linked local account is required.
          Accounts requiring MFA cannot complete this simplified flow.
          Google tokens and application tokens are not copied into the frontend.
        </div>
      </section>
    </>
  )
}
