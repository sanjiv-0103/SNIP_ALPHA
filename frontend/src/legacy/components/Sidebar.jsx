const sections=[
  {
    title:'GENERAL',
    items:[
      ['dashboard','Overview']
    ]
  },
  {
    title:'AUTHENTICATION',
    items:[
      ['register','Admin Registration'],
      ['verification','Email Verification'],
      ['login','Password Login'],
      ['otp','Email OTP Login'],
      ['magic','Magic Link'],
      ['reset','Password Recovery']
    ]
  },
  {
    title:'TOKENS & ACCESS',
    items:[
      ['jwt','JWT & Refresh Tokens'],
      ['sessions','Sessions & Cookies'],
      ['rbac','Role-Based Access']
    ]
  },
  {
    title:'GOOGLE AUTHENTICATION',
    items:[
      ['google','Google Authlib'],
      ['link','Account Linking'],
      ['oidc','Manual OIDC'],
      ['pkce','State, Nonce & PKCE'],
      ['revoke','Token Revocation']
    ]
  }
]

export default function Sidebar({active,onNavigate}){
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-logo">S/</div>
        <div>
          <h2>SNIP_ALPHA</h2>
          <span>Authentication Portal</span>
        </div>
      </div>

      {sections.map(section=>(
        <div className="nav-section" key={section.title}>
          <p className="nav-title">{section.title}</p>
          {section.items.map(([id,label])=>(
            <button
              key={id}
              className={`nav-item ${active===id?'active':''}`}
              onClick={()=>onNavigate(id)}
            >
              {label}
            </button>
          ))}
        </div>
      ))}

      <div className="sidebar-footer">
        <p>SRM ALPHA 300</p>
        <span>Category A · Module 1</span>
      </div>
    </aside>
  )
}