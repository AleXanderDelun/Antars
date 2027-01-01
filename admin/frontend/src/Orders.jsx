import React, { useEffect, useState } from 'react'
import { downloadExcel } from './Backoffice'

const names = { new:'Новый', confirmed:'Подтверждён', ready:'Готов к выдаче или отправке', completed:'Завершён', cancelled:'Отменён' }
const buttons = { confirmed:'Подтвердить', ready:'Заказ собран', completed:'Завершить и списать', cancelled:'Отменить заказ' }

export default function Orders({ request, run, busy, currency }) {
  const [rows, setRows] = useState([])
  const [status, setStatus] = useState('')
  const [days,setDays] = useState(30)
  const [more, setMore] = useState(false)
  const money = n => currency.format(n/100)

  async function load(append = false) {
    const before = append ? '&before=' + rows.at(-1).id : ''
    const result = await request('orders?status=' + status + before)
    setRows(append ? [...rows, ...result] : result)
    setMore(result.length === 50)
  }
  useEffect(() => { setRows([]); setMore(false); run(() => load()) }, [status])

  function change(row, next) {
    if (['cancelled','completed'].includes(next) && !confirm(buttons[next] + ' №' + row.id + '?')) return
    run(async () => {
      const result = await request('orders/' + row.id, 'PATCH', { version:row.version, status:next })
      setRows(rows.map(r => r.id === row.id ? result : r).filter(r => !status || r.status === status))
    })
  }
  return <article className="orders">
    <h1>Заказы</h1>
    <section>
      <select aria-label="Статус заказа" disabled={busy} value={status} onChange={e => setStatus(e.target.value)}>
        <option value="">Все статусы</option>
        {Object.entries(names).map(([id,label]) => <option key={id} value={id}>{label}</option>)}
      </select>
      <button disabled={busy} onClick={() => run(() => load())}>Обновить</button>
    </section>
    <div className="back-tools"><label>Период экспорта<select value={days} onChange={e=>setDays(Number(e.target.value))}>
      {[7,30,90].map(n=><option key={n} value={n}>{n} дней</option>)}</select></label>
      <button className="link" disabled={busy} onClick={()=>run(()=>downloadExcel('orders?days='+days,'antars-orders'))}>Скачать заказы Excel</button></div>
    {!rows.length && !busy && <p>Заказов нет</p>}
    {rows.map(o => <details key={o.id}>
      <summary>№{o.id} · {new Date(o.created*1000).toLocaleString('ru-RU')} · {o.customer} · {money(o.total)} · {names[o.status]}</summary>
      <p>{o.phone} · {o.method === 'delivery' ? 'Доставка — ' + o.address : 'Самовывоз'}</p>
      <p>Товары {money(o.subtotal)}{o.promo_discount>0 && ' · Промокод '+o.promo_code+' −'+money(o.promo_discount)}
        {' · Доставка '+(o.delivery_fee===null?'по согласованию':money(o.delivery_fee))}</p>
      {o.method === 'delivery' && ['ready','completed'].includes(o.status) && <form className="commerce-form" key={o.version} onSubmit={e=>{
        e.preventDefault()
        const f=Object.fromEntries(new FormData(e.currentTarget))
        run(async()=>{
          const result=await request('orders/'+o.id+'/tracking','PATCH',{...f,version:o.version})
          setRows(prev=>prev.map(r=>r.id===o.id?result:r))
        })
      }}>
        <div className="commerce-row">
          <label>Служба доставки<input name="carrier" maxLength={90} defaultValue={o.carrier}/></label>
          <label>Трек-номер<input name="tracking_number" maxLength={120} defaultValue={o.tracking_number}/></label>
          <label>Отправление<select name="shipment_status" defaultValue={o.shipment_status}>
            <option value="">Не отправлен</option><option value="in_transit">В пути</option><option value="delivered">Доставлен</option>
          </select></label>
        </div>
        <button disabled={busy}>Сохранить трек-номер</button>
      </form>}
      {o.comment && <p>{o.comment}</p>}
      {o.lines.map((l,i) => <p key={i}><b>{l.sku} · {l.name}</b> {[l.size,l.height,l.color].filter(Boolean).join(' / ')}
        {' · '}{l.quantity} × {money(l.price)} = {money(l.price*l.quantity)}</p>)}
      {o.actions.map(action => <button key={action} className={action === 'cancelled' ? 'link' : ''}
        disabled={busy} onClick={() => change(o,action)}>{buttons[action]}</button>)}
    </details>)}
    {more && rows.length > 0 && <button disabled={busy} onClick={() => run(() => load(true))}>Показать ещё</button>}
  </article>
}
