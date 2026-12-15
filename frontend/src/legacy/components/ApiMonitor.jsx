import {useEffect,useState} from 'react'

export default function ApiMonitor(){
  const [result,setResult]=useState(null)
  const [history,setHistory]=useState([])

  useEffect(()=>{
    function handleResult(event){
      setResult(event.detail)
      setHistory(old=>[event.detail,...old].slice(0,10))
    }

    window.addEventListener('api-result',handleResult)
    return ()=>window.removeEventListener('api-result',handleResult)
  },[])

  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>API Response Monitor</h2>
          <p>Live backend request information</p>
        </div>
        <button className="secondary" onClick={()=>{
          setResult(null)
          setHistory([])
        }}>Clear</button>
      </div>

      {!result?(
        <pre className="terminal">Waiting for API request...</pre>
      ):(
        <>
          <div className="response-meta">
            <span className="method">{result.method}</span>
            <code>{result.path}</code>
            <span className={result.status>=200&&result.status<300?'success':'error'}>
              {result.status||'Network Error'}
            </span>
            <span>{result.duration} ms</span>
          </div>

          <pre className="terminal">
            {JSON.stringify(result.data,null,2)}
          </pre>
        </>
      )}

      {history.length>0&&(
        <div className="history">
          <h3>Request History</h3>
          {history.map((item,index)=>(
            <div className="history-row" key={index}>
              <span>{item.method}</span>
              <code>{item.path}</code>
              <span>{item.status||'Error'}</span>
              <span>{item.duration} ms</span>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}