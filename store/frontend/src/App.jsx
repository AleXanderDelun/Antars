import React, { useState } from 'react'

const groups = ['Все товары', 'Рабочая одежда', 'Военная одежда', 'Обувь', 'Аксессуары']
const audiences = ['Все', 'Мужчины', 'Женщины']
const products = [
  { id: 0, audience: 2, name: 'Куртка рабочая «Профи»', group: 1, price: '5 990' },
  { id: 1, audience: 0, name: 'Ботинки рабочие «Оптима»', group: 3, price: '4 490' },
  { id: 2, audience: 1, name: 'Куртка тактическая «Тактика»', group: 2, price: '7 990' },
  { id: 3, audience: 0, name: 'Перчатки тактические «Грип»', group: 4, price: '1 290' },
]

function ProductCard({ item }) {
  const [hover, setHover] = useState(false)
  const [selected, setSelected] = useState(false)
  const second = hover !== selected
  return <article>
    <button className="photo" aria-label={'Сменить ракурс — ' + item.name}
      aria-pressed={second} style={{ '--x': item.id * 100 / 3 + '%' }}
      onPointerEnter={e => setHover(e.pointerType === 'mouse')}
      onPointerLeave={() => setHover(false)}
      onClick={e => {
        if (hover && e.detail) return
        setSelected(!selected)
      }}>
      <span className="front" />
      <span className="back" />
      <i aria-hidden="true">{second ? '2' : '1'} / 2</i>
    </button>
    <small>{['Унисекс', 'Мужская модель', 'Женская модель'][item.audience]}</small>
    <h3>{item.name}</h3>
    <strong>{item.price} ₽</strong>
  </article>
}

export default function App() {
  const [audience, setAudience] = useState(0)
  const [group, setGroup] = useState(0)
  const [query, setQuery] = useState('')
  const visible = products.filter(p => (!group || p.group === group) &&
    (!audience || !p.audience || p.audience === audience) &&
    (p.name + ' ' + groups[p.group]).toLowerCase().includes(query.trim().toLowerCase()))

  function reset() {
    setAudience(0)
    select(0)
  }

  function select(index) {
    setGroup(index)
    setQuery('')
  }

  return <>
    <header>
      <a className="brand" href="#" onClick={reset}>
        <svg width="38" viewBox="0 0 42 32" aria-hidden="true">
          <path fill="#ff771b" d="M0 31 17 1h8L8 31zm13 0 14-24 14 24h-9l-5-9-5 9z"/>
        </svg>АНТАРС
      </a>
      <a href="#catalog" onClick={reset}>☰　Каталог</a>
      <form role="search" onSubmit={e => {
        e.preventDefault()
        document.getElementById('catalog').scrollIntoView()
      }}>
        <input type="search" placeholder="Поиск по товарам" aria-label="Поиск по товарам"
          value={query} onChange={e => { setGroup(0); setQuery(e.target.value) }}/>
      </form>
    </header>
    <main>
      <section className="hero" aria-label="Экипировка для любых условий">
        <img src="/demo/antars.webp" width="1448" height="1086"
          alt="Экипировка для любых условий" fetchPriority="high"/>
        {[1, 2].map(n =>
          <a href="#catalog" key={n} aria-label={groups[n]} onClick={() => select(n)}/>)}
      </section>
      <section id="catalog">
        <nav aria-label="Категории">{groups.map((label, i) =>
          <button key={i} aria-pressed={group === i} onClick={() => select(i)}>{label}</button>)}</nav>
        <div className="catalog-head">
        <h2>{query ? 'Результаты поиска' : group ? groups[group] : 'Хиты продаж'}</h2>
        <div className="audience" role="group" aria-label="Для кого">
          {audiences.map((label, i) => <button key={i} aria-pressed={i === audience}
            onClick={() => setAudience(i)}>{label}</button>)}
        </div>
        </div>
        <div className="grid">{visible.map(p => <ProductCard key={p.id} item={p}/>)}</div>
        {!visible.length && <p>Товары не найдены. <button onClick={reset}>Сбросить фильтры</button></p>}
        <footer>Демонстрационная витрина · Цены и ассортимент приведены для примера</footer>
      </section>
    </main>
  </>
}
