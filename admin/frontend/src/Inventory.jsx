import { Thumbnail } from './Catalog'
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
  const size_guide = JSON.parse(form.get('guide'))
  if (new Set(size_guide.map(r => r.name.trim().toLowerCase())).size !== size_guide.length)
    throw Error('Размеры в таблице не должны повторяться')
  return { variants, attributes, size_guide }
}

export function Inventory({ edit }) {
  const [rows, setRows] = useState(edit.variants || [])
  const [attrs, setAttrs] = useState(edit.attributes || [])
  const [guide,setGuide] = useState(edit.size_guide || [])
  const [photos,setPhotos] = useState(edit.color_photos || {})
  const colors = [...new Set(rows.map(r => r.color.trim()).filter(Boolean))]
  const reserves = rows.map(row => {
    const index = edit.variants?.findIndex(v => v.color === row.color && v.size === row.size && v.height === row.height)
    return edit.variant_reserves?.[index] || 0
  })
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
    <input type="hidden" name="guide" value={JSON.stringify(guide)}/>
    <input type="hidden" name="covers" value={JSON.stringify(Object.fromEntries(
      colors.filter(c => Object.hasOwn(photos,c) && photos[c]).map(c => [c,photos[c]])))}/>
    <input type="hidden" name="variants"  value={JSON.stringify(rows)}/>
    <input type="hidden" name="attributes" value={JSON.stringify(attrs)}/>
    <label>{rows.length ? 'Общий остаток, шт.' : 'Остаток, шт.'}
      <input name="stock" type="number" value={rows.length ? total : stock} readOnly={!!rows.length}
        onChange={e => setStock(e.target.value)} min="0" max="999999999" required/>
    </label>
    <fieldset>
      <legend>Варианты товара</legend>
      {rows.map((row,i) => <div key={i}>
        <small>Свободно {Number(row.stock)-reserves[i]} шт. · Резерв {reserves[i]} шт.</small>
        <div className="option">
        {Object.entries({size:'Размер', height:'Рост', color:'Цвет', stock:'Остаток'}).map(([field,label]) =>
          <label key={field}>{label}
            <input value={row[field]} type={field === 'stock' ? 'number' : 'text'}
              maxLength={field === 'color' ? 64 : 32} readOnly={field !== 'stock' && reserves[i] > 0}
              min={reserves[i]} max="999999999" required={field === 'stock'}
              onChange={e => setRows(rows.map((r,n) => n === i ? {...r, [field]:e.target.value} : r))}/>
          </label>)}
        <button type="button" className="link" aria-label={'Убрать вариант ' + (i+1)} disabled={reserves[i] > 0} onClick={() => remove(i)}>×</button>
      </div></div>)}
      <button type="button" disabled={rows.length >= 200} onClick={add}>+ Вариант</button>
    </fieldset>
    {edit.photos?.length > 0 && colors.length > 0 && <fieldset>
      <legend>Фото при выборе цвета</legend>
      {colors.map(color => <div className="color-cover" key={color}>
        <label>{color}<select value={Object.hasOwn(photos,color) ? photos[color] : ''}
          onChange={e => setPhotos({...photos,[color]:e.target.value})}>
          <option value="">Обложка товара</option>
          {edit.photos.map((key,i) => <option value={key} key={key}>Фото {i+1}</option>)}
        </select></label>
        <Thumbnail path={'products/'+edit.id+'/photos/'+(Object.hasOwn(photos,color) && photos[color] || edit.photos[0])}/>
      </div>)}
    </fieldset>}
    <fieldset>
      <legend>Таблица размеров</legend>
      <p>Укажите мерки производителя вместе с единицами измерения.</p>
      {guide.map((r,i) => <div className="option attr" key={i}>
        {['name','value'].map(k => <label key={k}>{k === 'name' ? 'Размер' : 'Мерки'}
          <input required maxLength={k === 'name' ? 60 : 300} value={r[k]} placeholder={k === 'name' ? 'M' : 'Обхват груди 96–100 см'}
            onChange={e => setGuide(guide.map((v,j) => i===j ? {...v,[k]:e.target.value} : v))}/>
        </label>)}
        <button type="button" className="link" aria-label="Удалить размер" onClick={() => setGuide(guide.filter((_,j)=>i!==j))}>×</button>
      </div>)}
      <button type="button" disabled={guide.length>=100} onClick={() => setGuide([...guide,{name:'',value:''}])}>+ Размер</button>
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
