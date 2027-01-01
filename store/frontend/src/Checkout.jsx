import {authorization} from './useAccount'
import React, { useEffect, useRef, useState } from 'react'
import { money } from './Shopping'

async function request(path, data, signal) {
  const response = await fetch('/api/orders' + path, {
    method: data ? 'POST' : 'GET', signal,
    headers: {...authorization(), 'Content-Type':'application/json'},
    body: data ? JSON.stringify(data) : undefined
  })
  const result = await response.json()
  if (!response.ok) throw Object.assign(new Error(typeof result.detail === 'string' ? result.detail : 'Проверьте данные заказа'), {status:response.status})
  return result
}

export default function Checkout({ profile, items, quantity, complete }) {
  const [config,setConfig] = useState(null)
  const [method,setMethod] = useState('pickup')
  const [code,setCode] = useState('')
  const [promo,setPromo] = useState('')
  const [quote,setQuote] = useState(null)
  const [refresh,setRefresh] = useState(0)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [quoteError,setQuoteError] = useState('')
  const attempt = useRef(null)
  const real = items.filter(item => item.column === undefined)
  const mixed = real.length !== items.length
  const lines = real.map(item => ({
    product_id: item.id, variant: item.variant ?? null, quantity: quantity(item), price: item.price_kopecks
  }))
  const payload = JSON.stringify({method,promo_code:promo,lines})
  const current = quote?.payload === payload ? quote.result : null

  useEffect(() => {
    const controller = new AbortController()
    request('/methods',null,controller.signal).then(result=>{
      setConfig(result)
      if (!result.pickup_enabled) setMethod('delivery')
    }).catch(e=>{if(e.name!=='AbortError')setError('Не удалось загрузить способы получения')})
    return ()=>controller.abort()
  },[])
  useEffect(() => {
    if (!config || !real.length) return
    const controller = new AbortController()
    setQuote(null)
    setQuoteError('')
    const timer=setTimeout(async()=>{
      try {
        const result=await request('/quote',JSON.parse(payload),controller.signal)
        if (!controller.signal.aborted) setQuote({payload,result})
      } catch(e) {if(e.name!=='AbortError')setQuoteError(e.status?e.message:'Не удалось пересчитать заказ')}
    },180)
    return ()=>{clearTimeout(timer);controller.abort()}
  },[payload,config,refresh])

  async function submit(event) {
    event.preventDefault()
    if (busy || !current) return
    const values=Object.fromEntries(new FormData(event.currentTarget))
    if (values.phone.replace(/\D/g,'').length < 10) return setError('Проверьте номер телефона')
    delete values.promo_input
    const body={...values, ...JSON.parse(payload), expected_total:current.total, expected_delivery:current.delivery_fee}
    const snapshot=JSON.stringify(body)
    if (attempt.current?.payload !== snapshot) {
      const bytes=crypto.getRandomValues(new Uint8Array(16))
      attempt.current={payload:snapshot,key:Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')}
    }
    setBusy(true)
    setError('')
    try {
      const result=await request('',{...body,request_key:attempt.current.key})
      complete(result,real)
    } catch(e) {
      setError(e.status ? e.message : 'Не удалось получить подтверждение. Повторите отправку без изменения данных.')
      if (e.status===409 || e.status===422) {setQuote(null);setRefresh(r=>r+1)}
    } finally {setBusy(false)}
  }
  if (!real.length) return <p>В корзине только демонстрационные товары. Для заказа добавьте товар без пометки «Демо».</p>
  return <form className="checkout" onSubmit={submit}>
    <fieldset disabled={busy}>
      <legend>Оформление заказа</legend>
      <label>Имя<input name="customer" defaultValue={profile?.name} autoComplete="name" required minLength={2} maxLength={120}/></label>
      <label>Телефон<input name="phone" defaultValue={profile?.phone} type="tel" autoComplete="tel" required maxLength={32}
        placeholder="+7 900 000-00-00"/></label>
      <label>Получение<select name="method" value={method} disabled={!config}
        onChange={e=>{setMethod(e.target.value);setError('')}}>
        {config?.pickup_enabled && <option value="pickup">Самовывоз</option>}
        {config?.delivery_enabled && <option value="delivery">Доставка</option>}
        {!config && <option>Загрузка…</option>}
      </select></label>
      {method==='delivery' && <label>Город и адрес доставки<input name="address" list="addresses" defaultValue={profile?.addresses[0]} required minLength={5} maxLength={500}/></label>}
      <datalist id="addresses">{profile?.addresses.map((a,i)=><option value={a} key={i}/>)}</datalist>
      <p>{method==='pickup'?config?.pickup_details:config?.delivery_details}</p>
      <label>Комментарий к заказу<textarea name="comment" rows={2} maxLength={500}/></label>
      <label>Промокод<input name="promo_input" value={code} maxLength={32} placeholder="Введите код"
        onChange={e=>setCode(e.target.value.toUpperCase())}/></label>
      <button type="button" onClick={()=>{setPromo(code.trim());setRefresh(r=>r+1);setError('')}}>Применить</button>
      {promo && <button type="button" onClick={()=>{setPromo('');setCode('');setError('')}}>Убрать промокод</button>}
    </fieldset>
    <aside>
      <h3>Ваш заказ</h3>
      {mixed && <p>Товары с пометкой «Демо» не входят в заказ.</p>}
      {real.map(item=><div key={item.line}>
        <b>{item.name}</b><br/>{item.option} · {quantity(item)} шт. · {money(item.price_kopecks*quantity(item))}
      </div>)}
      {current ? <>
        <dl className="checkout-totals">
          <div><dt>Товары</dt><dd>{money(current.subtotal)}</dd></div>
          {current.promo_discount>0 && <div><dt>Промокод {promo}</dt><dd>−{money(current.promo_discount)}</dd></div>}
          <div><dt>{method==='pickup'?'Самовывоз':'Доставка'}</dt><dd>{current.delivery_fee===null?'По согласованию':current.delivery_fee===0?'Бесплатно':money(current.delivery_fee)}</dd></div>
        </dl>
        <h3>{current.delivery_fee===null?'За товары к оплате':'Итого'} {money(current.total)}</h3>
      </> : !quoteError && <p role="status">Расчёт стоимости…</p>}
      <p>{current?.delivery_fee===null?'Стоимость доставки согласует менеджер. ':''}Оплата при получении.</p>
      {quoteError && <p role="alert">{quoteError} <button type="button" onClick={()=>setRefresh(r=>r+1)}>Пересчитать</button></p>}
      {error && <p role="alert">{error}</p>}
      <button disabled={busy || !current}>{busy?'Отправляем…':'Подтвердить заказ'}</button>
    </aside>
  </form>
}
