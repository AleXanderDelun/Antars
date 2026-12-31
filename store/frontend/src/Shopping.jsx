import React, { useEffect, useState } from 'react'

export const money = value => (value / 100).toLocaleString('ru-RU', { minimumFractionDigits: value % 100 ? 2 : 0 }) + ' ₽'

export function Price({ item }) {
  return <div className="prices">
    {item.discount_percent > 0 && <div>
      <del>{money(item.old_price_kopecks)}</del>
      <span>−{item.discount_percent}%</span>
    </div>}
    <strong>{money(item.price_kopecks)}</strong>
  </div>
}

export function useFavorites() {
  const [ids, setIds] = useState(() => {
    try { return new Set(JSON.parse(localStorage.getItem('antars.favorites')) || []) }
    catch { return new Set() }
  })
  useEffect(() => {
    try { localStorage.setItem('antars.favorites', JSON.stringify([...ids])) } catch {}
  }, [ids])
  function toggle(id) {
    setIds(previous => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }
  return { ids, toggle }
}

export function Heart({ active = false }) {
  return <svg viewBox="0 0 24 24" width="22" height="22" fill={active ? 'currentColor' : 'none'}
    stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true">
    <path d="M12 21 3.5 12C-2 5.5 6.4-1 12 5.6 17.6-1 26 5.5 20.5 12Z"/>
  </svg>
}

export function Favorite({ item, favorites }) {
  const active = favorites.ids.has(item.id)
  const title = active ? 'Убрать из избранного' : 'Добавить в избранное'
  return <button className="favorite" title={title} aria-label={title + ' — ' + item.name}
    aria-pressed={active} onClick={() => favorites.toggle(item.id)}><Heart active={active}/></button>
}
