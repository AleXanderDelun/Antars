import React, { useState } from 'react'
import { choices } from './filters'

export default function Filters({items, routes, matches, value:f, update, count}) {
  const [open,setOpen] = useState(false)
  const set = (key,value) => update({...f,[key]:value})
  const active = Object.entries(f).reduce((n,[k,v]) =>
    n + (k === 'sort' ? 0 : Array.isArray(v) ? v.length : Number(Boolean(v))),0)
  return <section className="filters" aria-label="Подбор товаров">
    <div className="filter-bar">
      <button className="toggle-filters" aria-expanded={open} onClick={() => setOpen(!open)}>
        Фильтры {active > 0 && '(' + active + ')'} {open ? '−' : '+'}
      </button>
      <span role="status">Найдено {count} из {items.length}</span>
      {(active > 0 || f.sort) && <button className="reset-filters" onClick={() => update({})}>Сбросить всё</button>}
      <select aria-label="Сортировка" value={f.sort || ''} onChange={e => set('sort',e.target.value)}>
        <option value="">По умолчанию</option><option value="asc">Сначала дешевле</option>
        <option value="desc">Сначала дороже</option><option value="discount">По размеру скидки</option>
      </select>
    </div>
    {open && <div className="filter-fields">
      <fieldset><legend>Цена, ₽</legend>
        <div className="price-range">{[['min','От'],['max','До']].map(([key,title]) =>
          <input key={key} type="number" inputMode="decimal" min="0" step="0.01"
            placeholder={title} aria-label={'Цена ' + title.toLowerCase()} value={f[key] || ''}
            onChange={e => set(key,e.target.value)}/>)}</div>
        {(Number(f.min)<0 || Number(f.max)<0 || (f.min && f.max && Number(f.min)>Number(f.max))) &&
          <small role="alert">Проверьте диапазон цен</small>}
        <label><input type="checkbox" checked={!!f.stock} onChange={e => set('stock',e.target.checked)}/>Только в наличии</label>
      </fieldset>
      {choices(items,routes,matches).map(([key,title,values]) => {
        const picked = f[key] || []
        return <fieldset key={key}><legend>{title}</legend><div className="filter-options">
          {values.map(([id,text]) => <label key={id}><input type="checkbox" checked={picked.includes(id)}
            onChange={e => set(key,e.target.checked ? [...picked,id] : picked.filter(v => v !== id))}/>{text}</label>)}
        </div></fieldset>
      })}
    </div>}
  </section>
}
