import {useEffect,useRef,useState} from 'react'

const sessionKey = 'antars.session'
export function authorization() {
  const token = sessionStorage.getItem(sessionKey)
  return token ? {Authorization:'Bearer '+token} : {}
}

export async function api(path='',method='GET',body) {
  const response = await fetch('/api/account'+path,{
    method, headers:{...authorization(),'Content-Type':'application/json'},body:JSON.stringify(body)
  })
  if (response.status === 204) return
  const result = await response.json()
  if (!response.ok) throw Object.assign(new Error(result.detail || 'Ошибка запроса'),{status:response.status})
  return result
}

function guest() {
  try {
    return {cart:JSON.parse(localStorage.getItem('antars.cart')) || {},
      favorites:JSON.parse(localStorage.getItem('antars.favorites')) || []}
  } catch { return {cart:{},favorites:[]} }
}

export function useAccount() {
  const [state,setState] = useState(guest)
  const [code,setCode] = useState('')
  const [error,setError] = useState('')
  const [loading,setLoading] = useState(Boolean(authorization().Authorization))
  const live = useRef(state)
  const pending = useRef([])
  const working = useRef(false)
  const generation = useRef(0)

  function show(next) {
    live.current = next
    setState(next)
  }
  function clear() {
    generation.current++
    pending.current = []
    sessionStorage.removeItem(sessionKey)
    setCode('')
    setError('')
    setLoading(false)
    show(guest())
  }
  async function sync() {
    if (working.current || !authorization().Authorization) return
    const id = generation.current
    working.current = true
    try {
      if (!pending.current.length) {
        const profile = await api()
        if (id !== generation.current) return
        show(pending.current.reduce((p,apply)=>apply(p),profile))
      }
      while (pending.current.length && id === generation.current) {
        const {cart,favorites,revision} = live.current
        const n = pending.current.length
        try {
          const saved = await api('/shopping','PUT',{cart,favorites,revision})
          if (id !== generation.current) return
          pending.current.splice(0,n)
          show({...live.current,revision:saved.revision})
        } catch (e) {
          if (e.status !== 409) throw e
          const latest = await api()
          if (id !== generation.current) return
          show(pending.current.reduce((p,apply)=>apply(p),latest))
        }
      }
      if (id === generation.current) setError('')
    } catch (e) {
      if (id !== generation.current) return
      if (e.status === 401) { clear(); return }
      setError(e.status ? e.message : 'Нет связи с магазином. Повторим синхронизацию.')
    } finally {
      working.current = false
      if (id === generation.current) setLoading(false)
    }
  }
  useEffect(() => {
    sync()
    const timer = setInterval(() => { if (!document.hidden) sync() },15000)
    window.addEventListener('focus',sync)
    return () => {clearInterval(timer);window.removeEventListener('focus',sync)}
  },[])

  function update(apply) {
    const next = apply(live.current)
    show(next)
    if (next.email) {
      pending.current.push(apply)
      sync()
    } else {
      try {
        localStorage.setItem('antars.cart',JSON.stringify(next.cart))
        localStorage.setItem('antars.favorites',JSON.stringify(next.favorites))
      } catch {}
    }
  }
  function enter(result) {
    const local = guest()
    generation.current++
    sessionStorage.setItem(sessionKey,result.token)
    setError('')
    setCode(result.code || '')
    show(result.profile)
    if (Object.keys(local.cart).length || local.favorites.length) {
      update(p => {
        const cart = {...p.cart}
        for (const [k,v] of Object.entries(local.cart)) if (v>0) cart[k]=Math.min(100,Math.max(v,cart[k] || 0))
        return {...p,cart,favorites:[...new Set([...p.favorites,...local.favorites])]}
      })
      localStorage.removeItem('antars.cart')
      localStorage.removeItem('antars.favorites')
    }
  }
  const favorites = {ids:new Set(state.favorites),toggle(id) {
    const add = !live.current.favorites.includes(id)
    update(p=>({...p,favorites:add ? [...new Set([...p.favorites,id])] : p.favorites.filter(v=>v!==id)}))
  }}
  function setCart(action) {
    update(p=>({...p,cart:Object.fromEntries(Object.entries(action(p.cart)).filter(([,n])=>n>0))}))
  }
  async function logout() {
    await api('/logout','POST')
    clear()
  }
  async function save(values) {
    await api('/profile','PUT',values)
    show({...live.current,...values})
  }
  async function verifyEmail(code) {
    await api('/email/confirm','POST',{code})
    show({...live.current,email_verified:true})
  }
  return {verifyEmail,profile:state.email ? state : null,cart:state.cart,setCart,favorites,enter,logout,save,
    code,dismiss:()=>setCode(''),error,loading,sync}
}
