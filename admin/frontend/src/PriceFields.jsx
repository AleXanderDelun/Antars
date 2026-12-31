import React, { useState } from 'react'

export function kopecks(text) {
  const [whole, fraction = ''] = text.replace(',', '.').split('.')
  return Number(whole + fraction.padEnd(2, '0'))
}

export function discounted(price, percent) {
  return Math.floor((price * (100 - percent) + 50) / 100)
}

export function PriceFields({ edit, currency }) {
  const [price, setPrice] = useState(edit.id ? (edit.price_kopecks / 100).toFixed(2) : '')
  const [discount, setDiscount] = useState(edit.discount_percent || 0)
  const amount = discounted(kopecks(price), Number(discount))
  return <>
    <label>Обычная цена, ₽
      <input name="price" inputMode="decimal" pattern="[0-9]{1,10}([.,][0-9]{1,2})?"
        value={price} onChange={e => setPrice(e.target.value)} required/>
    </label>
    <label>Скидка, %
      <input name="discount" type="number" min="0" max="99" step="1" value={discount}
        onChange={e => setDiscount(e.target.value)} placeholder="Без скидки"/>
    </label>
    <small aria-live="polite">{Number(discount) > 0 && price && Number.isFinite(amount)
      ? 'Цена в разделе «Акции» — ' + currency.format(amount / 100)
      : 'Укажите скидку, чтобы товар появился в разделе «Акции».'}</small>
  </>
}
