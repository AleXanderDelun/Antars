import {authorization} from './useAccount'
import React, { useRef, useState } from 'react'
import { money } from './Shopping'

export default function Checkout({ profile, items, quantity, complete }) {
  const [delivery, setDelivery] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const attempt = useRef(null)
  const real = items.filter(item => item.column === undefined)
  const total = real.reduce((sum,item) => sum + quantity(item) * item.price_kopecks, 0)
  const mixed = real.length !== items.length

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    if (values.phone.replace(/\D/g,'').length < 10) return setError('Проверьте номер телефона')
    const lines = real.map(item => ({
      product_id: item.id, variant: item.variant ?? null, quantity: quantity(item), price: item.price_kopecks
    }))
    const payload = JSON.stringify({ ...values, lines })
    if (attempt.current?.payload !== payload) {
      const bytes = crypto.getRandomValues(new Uint8Array(16))
      attempt.current = { payload, key: Array.from(bytes,b => b.toString(16).padStart(2,'0')).join('') }
    }
    setBusy(true)
    setError('')
    try {
      const response = await fetch('/api/orders', {
        method: 'POST', headers: { ...authorization(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...values, lines, request_key: attempt.current.key })
      })
      const result = await response.json()
      if (response.ok) complete(result, real)
      else setError(typeof result.detail === 'string' ? result.detail : 'Проверьте контакты, адрес и количество товаров.')
    } catch {
      setError('Не удалось получить подтверждение. Повторите отправку без изменения данных.')
    } finally { setBusy(false) }
  }

  if (!real.length) return <p>В корзине только демонстрационные товары. Для заказа добавьте товар без пометки «Демо».</p>
  return <form className="checkout" onSubmit={submit}>
    <fieldset disabled={busy}>
      <legend>Оформление заказа</legend>
      <label>Имя<input name="customer" defaultValue={profile?.name} autoComplete="name" required minLength={2} maxLength={120}/></label>
      <label>Телефон<input name="phone" defaultValue={profile?.phone} type="tel" autoComplete="tel" required maxLength={32}
        placeholder="+7 900 000-00-00"/></label>
      <label>Получение<select name="method" value={delivery ? 'delivery' : 'pickup'}
        onChange={e => setDelivery(e.target.value === 'delivery')}>
        <option value="pickup">Самовывоз</option><option value="delivery">Доставка</option>
      </select></label>
      {delivery && <label>Город и адрес доставки<input name="address" list="addresses" defaultValue={profile?.addresses[0]} required minLength={5} maxLength={500}/></label>}
      <datalist id="addresses">{profile?.addresses.map((a,i)=><option value={a} key={i}/>)}</datalist>
      <label>Комментарий к заказу<textarea name="comment" rows={2} maxLength={500}/></label>
    </fieldset>
    <aside>
      <h3>Ваш заказ</h3>
      {mixed && <p>Товары с пометкой «Демо» не входят в заказ.</p>}
      {real.map(item => <div key={item.line}>
        <b>{item.name}</b><br/>{item.option} · {quantity(item)} шт. · {money(item.price_kopecks * quantity(item))}
      </div>)}
      <h3>За товары {money(total)}</h3>
      <p>{delivery ? 'Стоимость и срок доставки согласует менеджер. Доставка в сумму не включена.'
        : 'Адрес и время самовывоза согласует менеджер по телефону.'} Оплата при получении.</p>
      {error && <p role="alert">{error}</p>}
      <button disabled={busy}>{busy ? 'Отправляем…' : 'Подтвердить заказ'}</button>
    </aside>
  </form>
}
