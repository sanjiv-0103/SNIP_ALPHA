let tokens={}
let history=[]
let listeners=new Set()
export function subscribe(fn){listeners.add(fn);return()=>listeners.delete(fn)}
function notify(){for(const fn of listeners)fn()}
export function snapshot(){return history}
export function clearHistory(){history=[];notify()}
export function getTokens(){return tokens}
export function setTokens(data){if(typeof data.access_token!=='string'||typeof data.refresh_token!=='string')throw Error('Token response incomplete');tokens={access_token:data.access_token,refresh_token:data.refresh_token};notify()}
export function clearTokens(){tokens={};notify()}
const safeMessages=new Set([
  'Account is inactive',
  'Workspace is inactive',
  'Invalid password',
  'Invalid email or password',
  'Invalid credentials',
  'Invalid or expired access token',
  'Invalid or expired refresh token',
  'Invalid or expired OTP',
  'Invalid OTP',
  'Invalid verification request',
  'Email already verified',
  'OTP attempt limit exceeded',
  'Invalid or expired reset credential',
  'Passwords do not match',
  'Password must not contain name or workspace name',
  'Email already registered',
  'A company already exists for this domain. Ask your admin for an invite.',
  'Invitation already pending',
  'Invitation already used or revoked',
  'Invitation expired',
  'Invitation revoked',
  'Invitation already used',
  'Invitation already replaced',
  'Invitation revoked successfully',
  'Invitation not found',
  'Daily invitation limit exceeded',
  'Insufficient role privileges',
  'Insufficient permissions',
  'At least one active admin is required',
  'Admin must verify email and enable MFA before promotion',
  'You cannot change your own account from this screen',
  'Workspace not found',
  'Workspace name must contain at least two characters',
  'Link not found',
  'Short code already exists',
  'Short code must be 3-32 lowercase letters, numbers, underscores, or hyphens',
  'Short code is reserved by the application',
  'Viewer must accept the workspace invitation before link sharing',
  'Link sharing requires an accepted Viewer account',
  'Link shares can only be granted to active Viewer accounts',
  'Share expiry must be in the future',
  'Verified Admin account required',
  'MFA already enabled',
  'Invalid MFA setup',
  'Invalid authenticator code',
  'MFA enabled and workspace activated',
  'MFA code required',
  'Invalid MFA code',
  'Email verification required',
  'SNIP_ALPHA Backend Running',
  'Not Found',
  'Forbidden',
  'Unauthorized'
])
function sanitize(value,key=''){
  if(/password|token|secret|otp|cookie|authorization|verifier|binder|nonce|state|qr|input|ctx|code|email|name|reason/i.test(key))return '[REDACTED]'
  if(Array.isArray(value))return value.map(v=>sanitize(v))
  if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,sanitize(v,k)]))
  if(typeof value==='string')return safeMessages.has(value)||['ADMIN','COORDINATOR','MEMBER','VIEWER','HOME','VERIFY_EMAIL','MFA_SETUP'].includes(value)?value:'[TEXT HIDDEN]'
  return value
}
export async function request(path,method='GET',body,options={}){
  const start=performance.now();let result
  try{
    const headers={Accept:'application/json'}
    if(body!==undefined)headers['Content-Type']='application/json'
    if(options.auth!==false&&tokens.access_token)headers.Authorization='Bearer '+tokens.access_token
    const res=await fetch(path==='/'?'/backend-api/':path,{method,headers,credentials:'same-origin',cache:'no-store',redirect:'error',body:body===undefined?undefined:JSON.stringify(body)})
    const data=await res.json().catch(()=>({}))
    result={ok:res.ok,status:res.status,data}
  }catch{result={ok:false,status:0,data:{}}}
  history=[{method,path:path.split('?')[0],status:result.status,ms:Math.round(performance.now()-start),data:sanitize(result.data)},...history].slice(0,30);notify();return result
}
const validationFields={
  full_name:'Full name',
  email:'Work email',
  destination_url:'Destination URL',
  slug:'Short code',
  title:'Link name',
  tenant_name:'Company name',
  password:'Password',
  new_password:'New password',
  accept_terms:'Terms and privacy policy',
  otp:'Email code',
  mfa_code:'Authenticator code',
  invitation_token:'Invitation token'
}
const passwordRules=[
  ['Password must contain an uppercase letter','must contain an uppercase letter'],
  ['Password must contain a lowercase letter','must contain a lowercase letter'],
  ['Password must contain a number','must contain a number'],
  ['Password must contain a special character','must contain a symbol'],
  ['Password must not contain name or workspace name','must not contain your name or company name']
]
function validationDescription(detail){
  if(!Array.isArray(detail))return ''
  const messages=detail.slice(0,5).map(issue=>{
    const location=Array.isArray(issue?.loc)?issue.loc:[]
    const field=location[location.length-1]
    const label=validationFields[field]
    if(!label)return ''
    const message=typeof issue.msg==='string'?issue.msg:''
    if(message==='Field required')return `${label} is required.`
    if(field==='destination_url'&&['url_parsing','url_scheme','url_type'].includes(issue.type))return 'Enter a complete destination URL beginning with http:// or https://.'
    if(field==='slug'&&issue.type==='string_pattern_mismatch')return 'Short code must be 3-32 lowercase letters, numbers, hyphens, or underscores, and start and end with a letter or number.'
    if(field==='email'&&message.includes('Use your company email address'))return 'Use a company email address; personal email providers cannot register.'
    if(field==='email')return 'Enter a valid work email address.'
    if(field==='accept_terms')return 'Accept the terms and privacy policy to continue.'
    if(field==='password'||field==='new_password'){
      const rule=passwordRules.find(([source])=>message.includes(source))
      if(rule)return `${label} ${rule[1]}.`
    }
    if(issue.type==='string_too_short'&&Number.isInteger(issue.ctx?.min_length))return `${label} must be at least ${issue.ctx.min_length} characters.`
    if(issue.type==='string_too_long'&&Number.isInteger(issue.ctx?.max_length))return `${label} must be no more than ${issue.ctx.max_length} characters.`
    return `${label} is invalid. Check its requirements.`
  }).filter(Boolean)
  return [...new Set(messages)].join(' ')
}
export function description(r){
  if(r.ok)return `HTTP ${r.status} · Request successful`
  if(!r.status)return 'Could not reach API or unexpected redirect.'
  if(r.status===422)return `HTTP 422 · ${safeMessages.has(r.data?.detail)?r.data.detail:validationDescription(r.data?.detail)||'Check the form fields and requirements.'}`
  return `HTTP ${r.status} · ${safeMessages.has(r.data?.detail)?r.data.detail:'Request rejected; check the form and try again.'}`
}
export function claims(){try{const s=tokens.access_token.split('.')[1].replace(/-/g,'+').replace(/_/g,'/');const v=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(s.padEnd(Math.ceil(s.length/4)*4,'=')),c=>c.charCodeAt(0))));return Object.fromEntries(['sub','tenant_id','type','iss','aud','iat','exp'].filter(k=>k in v).map(k=>[k,v[k]]))}catch{return null}}

