import { Price, Favorite } from './Shopping'
import { ProductImage } from './Demo'
import React, { useRef, useState } from 'react'

function Gallery({ item, color }) {
  const [index, setIndex] = useState(() => Math.max(0,item.photos.indexOf(item.color_photos?.[color])))
  const [enlarged,setEnlarged] = useState(false)
  const start = useRef(null)
  const zoom = useRef(null)
  const total = item.photos.length
  if (!total) return <div className="main-photo">Фото скоро появится</div>
  function move(step) {
    setEnlarged(false)
    setIndex(n => (n + step + total) % total)
  }
  return <div className="gallery" onTouchStart={e => {
    start.current = e.touches.length === 1 ? e.touches[0] : null
  }} onTouchEnd={e => {
    if (!start.current || enlarged || total < 2) return
    const dx = e.changedTouches[0].clientX - start.current.clientX
    const dy = e.changedTouches[0].clientY - start.current.clientY
    if (Math.abs(dx) > Math.max(50,Math.abs(dy))) move(dx < 0 ? 1 : -1)
    start.current = null
  }} onKeyDown={e => {
    if (e.key === 'ArrowLeft') move(-1)
    if (e.key === 'ArrowRight') move(1)
  }}>
    <button className="main-photo" aria-label="Увеличить фотографию" onClick={() => zoom.current.showModal()}>
      <ProductImage item={item} index={index} size="large" alt={item.name}/><span>＋</span>
    </button>
    {total > 1 && <div className="photos">{item.photos.map((key,i) =>
      <button key={key} aria-label={'Фото ' + (i+1)} aria-pressed={i === index} onClick={() => setIndex(i)}>
        <ProductImage item={item} index={i} size="thumbnail" alt=""/>
      </button>)}</div>}
    <dialog className="zoom" ref={zoom} onClose={() => setEnlarged(false)} aria-label="Просмотр фотографий">
      <button className="close" aria-label="Закрыть фото" onClick={() => zoom.current.close()}>×</button>
      <div className="zoom-frame">
        <button className="zoom-picture" aria-label="Масштаб 2×" aria-pressed={enlarged}
          onClick={() => setEnlarged(!enlarged)}>
          <ProductImage item={item} index={index} size="large" alt={item.name}/>
        </button>
      </div>
      {total > 1 && <div>
        <button aria-label="Предыдущее фото" onClick={() => move(-1)}>←</button>
        {index+1} / {total}
        <button aria-label="Следующее фото" onClick={() => move(1)}>→</button>
      </div>}
    </dialog>
  </div>
}

const fields = [['color','Цвет'], ['size','Размер'], ['height','Рост']]

export default function ProductPage({ item, options, initial, quantity, change, favorites }) {
  const [selected, select] = useState(initial)
  const line = options.find(o => o.line === selected) || options.find(o => o.stock) || options[0]
  const count = quantity(line)
  const dimensions = fields.filter(([field]) => options.some(o => o[field]))
  const sizes = useRef(null)

  return <div className="product-page">
    <Gallery key={line.color} item={item} color={line.color}/>
    <div className="specs">
      <small>Артикул {item.sku}</small>
      <h1>{item.name}</h1>
      <div className="product-price"><Price item={item}/><Favorite item={item} favorites={favorites}/></div>
      {dimensions.map(([field, title], i) => <fieldset key={field}>
        <legend>{title}</legend>
        {[...new Set(options.map(o => o[field]))].map(value => {
          const candidates = options.filter(o => o.stock && o[field] === value &&
            dimensions.slice(0,i).every(([f]) => o[f] === line[f]))
          const best = candidates.find(o => dimensions.slice(i+1).every(([f]) => o[f] === line[f])) || candidates[0]
          return <button key={value} disabled={!best} aria-pressed={line[field] === value}
            onClick={() => select(best.line)}>{value || 'Не указан'}</button>
        })}
      </fieldset>)}
      {(dimensions.length > 0 || item.size_guide?.length > 0) && <>
        <button className="guide" onClick={() => sizes.current.showModal()}>{item.size_guide?.length ? 'Таблица размеров' : 'Варианты и наличие'}</button>
        <dialog ref={sizes} className="sizes" aria-label="Таблица размеров">
          <button className="close" aria-label="Закрыть таблицу" onClick={() => sizes.current.close()}>×</button>
          {item.size_guide?.length > 0 && <>
            <h2>Таблица размеров</h2>
            <table><thead><tr><th>Размер</th><th>Мерки</th></tr></thead>
              <tbody>{item.size_guide.map(r => <tr key={r.name} className={line.size === r.name ? 'current-size' : ''}>
                <th scope="row">{r.name}</th><td>{r.value}</td>
              </tr>)}</tbody>
            </table>
          </>}
          <h2>Варианты и наличие</h2>
          <table><thead><tr>{dimensions.map(([k,label]) => <th key={k}>{label}</th>)}<th>Остаток</th></tr></thead>
          <tbody>{options.map(o => <tr key={o.line}>
            {dimensions.map(([k]) => <td key={k}>{o[k] || '—'}</td>)}
            <td>{o.stock ? <button className="choose-line" onClick={() => {
              select(o.line)
              sizes.current.close()
            }}>Выбрать · {o.stock} шт.</button> : 'Нет'}</td>
          </tr>)}</tbody></table>
        </dialog>
      </>}
      {line.option && <p className="selected-line" aria-live="polite">{line.option}</p>}
      <p>{line.stock ? 'В наличии · ' + line.stock + ' шт.' : 'Нет в наличии'}</p>
      <div className="buy">
        {count ? <><div>
          <button aria-label="Уменьшить количество" onClick={() => change(line,-1)}>−</button>
          {count}
          <button aria-label="Увеличить количество" disabled={count >= Math.min(100,line.stock)} onClick={() => change(line,1)}>+</button>
        </div><a href="#cart">Перейти в корзину →</a></> :
          <button disabled={!line.stock} onClick={() => change(line,1)}>В корзину</button>}
      </div>
      {item.description && <><h3>Описание</h3><p className="description">{item.description}</p></>}
      {item.attributes.length > 0 && <><h3>Характеристики</h3>
        <dl>{item.attributes.map(a => <div key={a.name}><dt>{a.name}</dt><dd>{a.value}</dd></div>)}</dl></>}
    </div>
  </div>
}
