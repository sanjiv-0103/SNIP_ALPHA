const BASE_URL='/backend-api'

let accessToken=null
let refreshToken=null

export function setTokens(data){
  accessToken=data.access_token||null
  refreshToken=data.refresh_token||null
}

export function getAccessToken(){
  return accessToken
}

export function getRefreshToken(){
  return refreshToken
}

export function clearTokens(){
  accessToken=null
  refreshToken=null
}

function sanitize(data){
  if(Array.isArray(data))return data.map(sanitize)
  if(data&&typeof data==='object'){
    return Object.fromEntries(
      Object.entries(data).map(([key,value])=>[
        key,
        /token|password|secret|otp|cookie|authorization|verifier|binder|code|nonce|state|qr/i.test(key)
          ?'[REDACTED]'
          :sanitize(value)
      ])
    )
  }
  if(typeof data==='string')return '[TEXT HIDDEN]'
  return data
}

export async function apiRequest(path,method='GET',body=null){
  const start=performance.now()
  const headers={Accept:'application/json'}

  if(body!==null)headers['Content-Type']='application/json'
  if(accessToken)headers.Authorization=`Bearer ${accessToken}`

  try{
    const response=await fetch(BASE_URL+path,{
      method,
      headers,
      credentials:'same-origin',
      body:body!==null?JSON.stringify(body):undefined
    })

    const text=await response.text()
    let data

    try{
      data=JSON.parse(text)
    }catch{
      data={message:'Non-JSON response received'}
    }

    window.dispatchEvent(new CustomEvent('api-result',{
      detail:{
        method,
        path:path.split('?')[0],
        status:response.status,
        duration:Math.round(performance.now()-start),
        data:sanitize(data)
      }
    }))

    return {ok:response.ok,status:response.status,data}
  }catch{
    const data={message:'Unable to connect to FastAPI'}

    window.dispatchEvent(new CustomEvent('api-result',{
      detail:{
        method,
        path:path.split('?')[0],
        status:0,
        duration:Math.round(performance.now()-start),
        data
      }
    }))

    return {ok:false,status:0,data}
  }
}