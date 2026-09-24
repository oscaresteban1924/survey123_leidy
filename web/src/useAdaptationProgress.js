import { useEffect, useRef, useState } from 'react'

export default function useAdaptationProgress(base, source, draft, request) {
  const [status, setStatus] = useState({ savedAt:'', error:'', saving:false })
  const current = useRef(null), flight = useRef(null)
  const serialized = JSON.stringify(draft)
  if (current.current && current.current.id === source?.id) current.current.latest = serialized
  const install = data => {
    current.current = { id:data.source.id, revision:data.revision, saved:JSON.stringify(data.draft), latest:JSON.stringify(data.draft) }
    setStatus({ savedAt:data.saved_at, error:'', saving:false })
  }
  const flush = async () => {
    if (flight.current) return flight.current
    const item = current.current
    if (!item || item.saved === item.latest) return
    const task = (async () => {
      setStatus(s => ({...s,saving:true,error:''}))
      try {
        while (item.saved !== item.latest) {
          const snapshot = item.latest
          const data = await request(`${base}/${item.id}/progress`, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:item.revision,draft:JSON.parse(snapshot)})})
          item.revision = data.revision; item.saved = snapshot
          setStatus({savedAt:data.saved_at,error:'',saving:true})
        }
      } catch(e) { setStatus(s => ({...s,error:e.message})); throw e }
      finally { setStatus(s => ({...s,saving:false})); flight.current=null }
    })()
    flight.current = task
    return task
  }
  useEffect(() => { const timer=setTimeout(() => { flush().catch(() => {}) },800); return () => clearTimeout(timer) },[source?.id,serialized])
  useEffect(() => {
    const warn = e => { const item=current.current; if(item && item.saved !== item.latest) {e.preventDefault();e.returnValue=''} }
    window.addEventListener('beforeunload',warn); return () => window.removeEventListener('beforeunload',warn)
  },[])
  return { ...status, dirty:!!current.current && current.current.saved !== serialized, install, flush }
}
