import React,{useEffect,useState} from 'react'
import {api} from './useAccount'
import {money} from './Shopping'

const modes = {login:'Войти',register:'Создать аккаунт',recover:'Восстановить доступ'}
const statuses = {new:'Новый',confirmed:'Подтверждён',ready:'Готов к выдаче или отправке',completed:'Завершён',cancelled:'Отменён'}

function History({onRepeat}) {
  const [orders,setOrders]=useState(null)
  const [failed,setFailed]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [busy,setBusy]=useState(false)
  async function cancel(order) {
    if (!confirm('Отменить заказ №'+order.number+'?')) return
    setBusy(true);setError('')
    try {
      await api('/orders/'+order.number+'/cancel','POST',{version:order.version})
      await load()
    } catch(e) {setError(e.message)}
    finally {setBusy(false)}
  }
  function load() {
    setFailed(false)
    return api('/orders').then(setOrders).catch(()=>setFailed(true))
  }
  useEffect(()=>{load()},[])
  return <section><h3>Мои заказы</h3>
    <button className="text-action" onClick={load}>Обновить статусы</button>
    {notice && <p role="status">{notice} <a href="#cart">Открыть корзину</a></p>}
    {error && <p role="alert">{error}</p>}
    {failed ? <p role="alert">Не удалось загрузить заказы</p> : !orders ? <p>Загрузка…</p> :
      orders.length===0 ? <p>Здесь появятся заказы, оформленные после входа.</p> :
      orders.map(o=><details key={o.number}>
        <summary>№ {o.number} · {new Date(o.created*1000).toLocaleDateString('ru-RU')} · {money(o.total)}
          <b>{statuses[o.status]}</b></summary>
        <p>{o.method==='delivery' ? o.address : 'Самовывоз'}</p>
        <p>Товары {money(o.subtotal)}{o.promo_discount>0 && ' · Промокод −'+money(o.promo_discount)}
          {' · Доставка '+(o.delivery_fee===null?'по согласованию':money(o.delivery_fee))}</p>
        {o.tracking_number && <p><b>{o.carrier}</b> · Трек-номер {o.tracking_number}
          {' · '+({in_transit:'В пути',delivered:'Доставлен'}[o.shipment_status] || 'Подготовка отправления')}</p>}
        {o.lines.map((l,i)=><p key={i}>{[l.name,l.color,l.size,l.height].filter(Boolean).join(' · ')}
          {' — '}{l.quantity} шт. × {money(l.price)}</p>)}
        <button className="text-action" disabled={busy} onClick={async()=>{
          setBusy(true);setError('');setNotice('')
          try{setNotice(await onRepeat(o))}catch(e){setError(e.message)}finally{setBusy(false)}
        }}>Повторить заказ</button>
        {['new','confirmed'].includes(o.status) && <button className="text-action" disabled={busy} onClick={()=>cancel(o)}>Отменить заказ</button>}
      </details>)}
  </section>
}

export default function Account({account,onRepeat}) {
  const {profile,code,dismiss,enter,save,logout}=account
  const [mode,setMode]=useState('login')
  const [busy,setBusy]=useState(false)
  const [message,setMessage]=useState('')
  const [addresses,setAddresses]=useState(profile?.addresses || [])
  const [emailCode,setEmailCode]=useState('')
  useEffect(()=>{setAddresses(profile?.addresses || []);setEmailCode('')},[profile?.email])
  async function run(action) {
    setBusy(true);setMessage('')
    try {await action()} catch(e){setMessage(e.status ? e.message : 'Не удалось связаться с магазином')}
    finally {setBusy(false)}
  }
  if (!profile) return <div className="account">
    <form key={mode} onSubmit={e=>{
      e.preventDefault()
      const data=Object.fromEntries(new FormData(e.currentTarget))
      run(async()=>enter(await api('/'+mode,'POST',data)))
    }}>
      <h3>{modes[mode]}</h3>
      <label>Электронная почта<input type="email" name="email" autoComplete="email" maxLength={254} required/></label>
      {mode==='recover' && <label>Резервный код при регистрации<input name="code" required autoComplete="off"/></label>}
      <label>{mode==='recover'?'Новый пароль':'Пароль'}<input type="password" name="password" required minLength={10}
        maxLength={128} placeholder="Не менее 10 символов" autoComplete={mode==='login'?'current-password':'new-password'}/></label>
      {message && <p role="alert">{message}</p>}
      <button className="primary" disabled={busy}>{modes[mode]}</button>
      {Object.entries(modes).filter(([id])=>id!==mode).map(([id,title])=>
        <button type="button" className="text-action" key={id} disabled={busy}
          onClick={()=>{setMode(id);setMessage('')}}>{title}</button>)}
    </form>
    <section><h3>Покупки на всех устройствах</h3>
      <p>После входа корзина и избранное синхронизируются. При оформлении заказа можно выбрать сохранённый адрес.</p>
      <p>После регистрации сохраните резервный код. Он понадобится для восстановления пароля.</p>
    </section>
  </div>
  return <div className="account">
    {code && <aside><b>Сохраните одноразовый код восстановления</b>
      <p>Скопируйте его в менеджер паролей. После обновления страницы код исчезнет.</p>
      <code>{code}</code> <button className="text-action" onClick={dismiss}>Код сохранён</button></aside>}
    <form onSubmit={e=>{
      e.preventDefault()
      const data=Object.fromEntries(new FormData(e.currentTarget))
      run(async()=>{await save({...data,addresses:addresses.map(s=>s.trim())});setMessage('Данные сохранены')})
    }}>
      <h3>{profile.email}</h3>
      {profile.email_verified ? <p>Почта подтверждена</p> : profile.email_notifications_available && <div>
        <p>Подтвердите адрес, чтобы получать уведомления о заказах.</p>
        <button type="button" className="text-action" disabled={busy} onClick={()=>run(async()=>{
          await api('/email/request','POST');setMessage('Код поставлен в очередь отправки. Проверьте почту.')
        })}>Получить код подтверждения</button>
        <label>Код из письма<input value={emailCode} onChange={e=>setEmailCode(e.target.value.trim())}
          autoComplete="one-time-code" maxLength={20}/></label>
        <button type="button" className="text-action" disabled={busy||emailCode.length!==20} onClick={()=>run(async()=>{
          await account.verifyEmail(emailCode);setEmailCode('');setMessage('Почта подтверждена')
        })}>Подтвердить почту</button>
      </div>}
      <p><a href="#business">Корпоративные закупки →</a></p>
      <label>Имя<input name="name" defaultValue={profile.name} maxLength={120} autoComplete="name"/></label>
      <label>Телефон<input type="tel" name="phone" defaultValue={profile.phone} maxLength={32} autoComplete="tel"/></label>
      <h3>Адреса доставки</h3>
      {addresses.map((address,i)=><div className="address" key={i}>
        <input aria-label={'Адрес '+(i+1)} value={address} required minLength={5} maxLength={500}
          placeholder="Город, улица, дом, квартира" onChange={e=>setAddresses(addresses.map((a,j)=>j===i?e.target.value:a))}/>
        <button type="button" aria-label="Удалить адрес" onClick={()=>setAddresses(addresses.filter((_,j)=>i!==j))}>×</button>
      </div>)}
      {addresses.length<10 && <button className="text-action" type="button" onClick={()=>setAddresses([...addresses,''])}>+ Добавить адрес</button>}
      {message && <p role="status">{message}</p>}
      <div><button className="primary" disabled={busy}>Сохранить</button>
        <button className="text-action" disabled={busy} type="button" onClick={()=>run(logout)}>Выйти</button></div>
    </form>
    <History onRepeat={onRepeat}/>
  </div>
}
