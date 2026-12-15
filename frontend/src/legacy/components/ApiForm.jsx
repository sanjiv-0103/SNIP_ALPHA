
import {useState} from 'react'
import {apiRequest,setTokens} from '../services/api'

export default function ApiForm({
  title,description,path,method='POST',
  fields=[],initial={},saveTokens=false,extra={}
}){
  const [values,setValues]=useState(initial)
  const [loading,setLoading]=useState(false)
  const [result,setResult]=useState(null)

  async function submit(event){
    event.preventDefault()
    setLoading(true)

    const body={...extra}

    for(const field of fields){
      let value=values[field.name]??field.default??''
      if(field.type==='number')value=Number(value)
      if(field.type==='checkbox')value=Boolean(value)
      if(field.optional&&value==='')value=null
      body[field.name]=value
    }

    const response=await apiRequest(
      path,method,method==='GET'?null:body
    )

    if(response.ok&&saveTokens){
      setTokens(response.data)
    }

    setResult(response)
    setLoading(false)

    setValues(old=>{
      const next={...old}
      for(const field of fields){
        if(field.type==='password'||field.sensitive){
          next[field.name]=''
        }
      }
      return next
    })
  }

  return (
    <section className="panel">
      <h2>{title}</h2>
      <p>{description}</p>
      <div className="endpoint">
        <span className="method">{method}</span>
        <code>{path}</code>
      </div>

      <form className="api-form" onSubmit={submit}>
        {fields.map(field=>(
          <label className="form-field" key={field.name}>
            <span>{field.label}</span>

            {field.options?(
              <select
                value={values[field.name]??field.default??''}
                onChange={e=>setValues({
                  ...values,[field.name]:e.target.value
                })}
                required={!field.optional}
              >
                <option value="" disabled>Select an option</option>
                {field.options.map(option=>(
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </select>
            ):field.type==='checkbox'?(
              <input
                type="checkbox"
                checked={Boolean(values[field.name])}
                required={!field.optional}
                onChange={e=>setValues({
                  ...values,[field.name]:e.target.checked
                })}
              />
            ):(
              <input
                type={field.type||'text'}
                value={values[field.name]??field.default??''}
                minLength={field.minLength}
                maxLength={field.maxLength}
                min={field.min}
                pattern={field.pattern}
                placeholder={field.placeholder}
                required={!field.optional}
                autoComplete={field.type==='password'?'off':undefined}
                onChange={e=>setValues({
                  ...values,[field.name]:e.target.value
                })}
              />
            )}
          </label>
        ))}

        <button className="primary" disabled={loading}>
          {loading?'Processing...':title}
        </button>
      </form>

      {result&&(
        <div className={`notice ${result.ok?'success':'error'}`}>
          HTTP {result.status||'Network Error'} —
          {result.ok?' Request successful':' Request failed'}
          <p>See the API Response Monitor for details.</p>

          {result.ok&&result.data.invitation_id&&(
            <p>Invitation ID: {result.data.invitation_id}</p>
          )}

          {result.ok&&result.data.is_active===false&&(
            <p>Account activation is still pending.</p>
          )}
        </div>
      )}
    </section>
  )
}
