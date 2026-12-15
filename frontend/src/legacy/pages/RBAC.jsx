
import {useState} from 'react'
import {apiRequest} from '../services/api'
import ApiForm from '../components/ApiForm'

export default function RBAC(){
  const [user,setUser]=useState(null)
  const [message,setMessage]=useState('')

  async function checkRole(){
    const result=await apiRequest('/auth/me')

    if(result.ok){
      setUser(result.data)
      setMessage('')
    }else{
      setUser(null)
      setMessage(`Authentication failed: HTTP ${result.status}`)
    }
  }

  return (
    <>
      <section className="panel">
        <h2>Role-Based Access Control</h2>
        <p>Authenticate as different users and test protected operations.</p>

        <button className="primary" onClick={checkRole}>
          Check Current Role
        </button>

        {user&&(
          <div className="notice">
            User: {user.user_name}
            <br/>Role: {user.role}
            <br/>Tenant ID: {user.tenant_id}
          </div>
        )}

        {message&&<p className="error">{message}</p>}
      </section>

      <section className="panel">
        <h2>Company Roles</h2>
        <table className="concept-table">
          <thead>
            <tr>
              <th>Role</th>
              <th>Invite User</th>
              <th>Revoke Invite</th>
            </tr>
          </thead>
          <tbody>
            {['ADMIN','COORDINATOR','MEMBER','VIEWER'].map(role=>(
              <tr key={role}>
                <td>{role}</td>
                <td>{role==='ADMIN'?'Allowed':'Denied'}</td>
                <td>{role==='ADMIN'?'Allowed':'Denied'}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>Expected permission policy. Actual authorization is determined by the backend.</p>
      </section>

      <ApiForm
        title="Test API 1 — Invite User"
        description="Use a disposable same-domain test account."
        path="/auth/invite"
        fields={[
          {name:'full_name',label:'Full name',minLength:2},
          {name:'email',label:'Email',type:'email'},
          {
            name:'role',
            label:'Role',
            options:['COORDINATOR','MEMBER','VIEWER'],
            default:'MEMBER'
          }
        ]}
        extra={{expires_in_hours:48,personal_note:null}}
      />

      <ApiForm
        title="Test API 2 — Revoke Invitation"
        description="Use an invitation created specifically for testing."
        path="/auth/revoke-invite"
        fields={[
          {
            name:'invitation_id',
            label:'Invitation ID',
            type:'number',
            min:1
          },
          {
            name:'reason',
            label:'Revocation reason',
            minLength:3
          }
        ]}
      />
    </>
  )
}
