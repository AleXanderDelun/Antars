import React, { useState } from 'react'

export function inventory(form) {
  const variants = JSON.parse(form.get('variants'))
  const attributes = JSON.parse(form.get('attributes'))
  const seen = new Set()
  for (const row of variants) {
    const values = [row.size, row.height, row.color].map(v => v.trim().toLowerCase())
    if (!values.some(Boolean)) throw Error('Укажите размер, рост или цвет каждого варианта')
    const key = JSON.stringify(values)
    if (seen.has(key)) throw Error('Одинаковые варианты нужно объединить')
    seen.add(key)
    row.stock = Number(row.stock)
  }
  const names = attributes.map(a => a.name.trim().toLowerCase())
  if (new Set(names).size !== names.length) throw Error('Названия характеристик повторяются')
  return { variants, attributes }
}

export function Inventory({ edit }) {
  const [rows, setRows] = useState(edit.variants || [])
  const [attrs, setAttrs] = useState(edit.attributes || [])
  const [stock, setStock] = useState(edit.stock ?? 0)
  const total = rows.reduce((sum, row) => sum + Number(row.stock), 0)

  function add() {
    setRows([...rows, { size: '', height: '', color: '', stock: rows.length ? 0 : stock }])
  }

  function remove(i) {
    if (Number(rows[i].stock) && !confirm(rows.length === 1
      ? 'Перенести остаток в общий запас и убрать вариант?'
      : 'Убрать вариант и его остаток из товара?')) return
    if (rows.length === 1) setStock(rows[i].stock)
    setRows(rows.filter((_, n) => n !== i))
  }

  return <>
    <input type="hidden" name="variants" value={JSON.stringify(rows)}/>
    <input type="hidden" name="attributes" value={JSON.stringify(attrs)}/>
    <label>{rows.length ? 'Общий остаток, шт.' : 'Остаток, шт.'}
      <input name="stock" type="number" value={rows.length ? total : stock} readOnly={!!rows.length}
        onChange={e => setStock(e.target.value)} min="0" max="999999999" required/>
    </label>
    <fieldset>
      <legend>Варианты товара</legend>
      {rows.map((row,i) => <div className="option" key={i}>
        {Object.entries({size:'Размер', height:'Рост', color:'Цвет', stock:'Остаток'}).map(([field,label]) =>
          <label key={field}>{label}
            <input value={row[field]} type={field === 'stock' ? 'number' : 'text'}
              maxLength={field === 'color' ? 64 : 32} min="0" max="999999999" required={field === 'stock'}
              onChange={e => setRows(rows.map((r,n) => n === i ? {...r, [field]:e.target.value} : r))}/>
          </label>)}
        <button type="button" className="link" aria-label={'Убрать вариант ' + (i+1)} onClick={() => remove(i)}>×</button>
      </div>)}
      <button type="button" disabled={rows.length >= 200} onClick={add}>+ Вариант</button>
    </fieldset>
    <fieldset>
      <legend>Характеристики</legend>
      <datalist id="seasons">{['Зима','Демисезон','Лето','Всесезонный'].map(s => <option key={s} value={s}/>)}</datalist>
      {!attrs.some(a => ['сезон','сезонность'].includes(a.name.trim().toLowerCase())) &&
        <button type="button" disabled={attrs.length >= 50} onClick={() => setAttrs([...attrs,{name:'Сезон',value:''}])}>
          + Сезон для фильтра
        </button>}
      {attrs.map((a,i) => <div className="option attr" key={i}>
        <label>Название<input required maxLength={60} placeholder="Материал" value={a.name}
          onChange={e => setAttrs(attrs.map((r,n) => i === n ? {...a,name:e.target.value} : r))}/></label>
        <label>Значение<input required maxLength={300} list={['сезон','сезонность'].includes(a.name.trim().toLowerCase()) ? 'seasons' : undefined}
          placeholder={a.name === 'Сезон' ? 'Зима' : 'Хлопок'} value={a.value}
          onChange={e => setAttrs(attrs.map((r,n) => i === n ? {...a,value:e.target.value} : r))}/></label>
        <button type="button" className="link" aria-label={'Убрать характеристику ' + (i+1)}
          onClick={() => setAttrs(attrs.filter((_,n) => n !== i))}>×</button>
      </div>)}
      <button type="button" disabled={attrs.length >= 50}
        onClick={() => setAttrs([...attrs, {name:'', value:''}])}>+ Характеристика</button>
    </fieldset>
  </>
}
