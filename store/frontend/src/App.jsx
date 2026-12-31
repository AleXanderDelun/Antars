import React, { useEffect, useRef, useState } from 'react'
import { banners, matches, products, routes, sections } from './catalog'

const audiences = ['Все', 'Мужчины', 'Женщины']
const money = value => value.toLocaleString('ru-RU') + ' ₽'

function ProductCard({ item, count, change }) {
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
    <div className="buy"><strong>{money(item.price)}</strong>
      {count ? <div>
        <button aria-label="Уменьшить количество" onClick={() => change(-1)}>−</button>
        {count}
        <button aria-label="Увеличить количество" onClick={() => change(1)}>+</button>
      </div> : <button onClick={() => change(1)}>В корзину</button>}
    </div>
  </article>
}

function current() {
  const key = location.hash.slice(1)
  return routes.has(key) ? key : 'home'
}

const info = {
  business: 'Раздел для корпоративных заказов готовится. Заявки пока не принимаются.',
  account: 'Вход для покупателей пока недоступен. Корзина сохраняется в этом браузере.',
  help: 'Выберите раздел в каталоге. Чтобы увидеть другой ракурс, наведите курсор на фото или коснитесь его. Количество товаров в корзине можно изменить кнопками «+» и «−».'
}

export default function App() {
  const menu = useRef(null)
  const [key, setKey] = useState(current)
  const [audience, setAudience] = useState(0)
  const [query, setQuery] = useState('')
  const [cart, setCart] = useState(() => {
    try { return JSON.parse(localStorage.getItem('antars.demo.cart')) || {} }
    catch { return {} }
  })
  useEffect(() => {
    try { localStorage.setItem('antars.demo.cart', JSON.stringify(cart)) } catch {}
  }, [cart])

  function navigate() {
    menu.current?.close()
    setKey(current())
    setAudience(0)
    setQuery('')
    window.scrollTo(0, 0)
  }
  useEffect(() => {
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  function link([id, label]) {
    return <a key={id} href={'#' + id} aria-current={key === id ? 'page' : undefined}
      onClick={() => { if (id === key) navigate() }}>{label}</a>
  }

  const page = routes.get(key)
  const parent = routes.get(page.parent)
  const subs = parent?.children || page.children
  const searching = Boolean(query.trim())
  const home = !searching && key === 'home'
  const basket = !searching && key === 'cart'
  const count = products.reduce((sum, p) => sum + (cart[p.id] || 0), 0)
  const visible = products.filter(p => {
    if (basket) return cart[p.id] > 0
    if (audience && p.audience && audience !== p.audience) return false
    if (!searching) return matches(p, key)
    const labels = [...routes.keys()].filter(k => k !== 'home' && matches(p, k)).map(k => routes.get(k).label)
    return [p.name, ...labels].join(' ').toLowerCase().includes(query.trim().toLowerCase())
  })

  return <>
    <header>
      <a className="brand" href="#home" onClick={navigate}>
        <svg width="38" viewBox="0 0 42 32" aria-hidden="true">
          <path fill="#ff771b" d="M0 31 17 1h8L8 31zm13 0 14-24 14 24h-9l-5-9-5 9z"/>
        </svg>АНТАРС
      </a>
      <button className="open" onClick={() => menu.current.showModal()}>☰ Каталог</button>
      <form role="search" onSubmit={e => e.preventDefault()}>
        <input type="search" placeholder="Поиск по товарам" aria-label="Поиск по товарам"
          value={query} onChange={e => { setAudience(0); setQuery(e.target.value) }}/>
      </form>
      {link(['cart', 'Корзина (' + count + ')'])}
    </header>
    <dialog ref={menu} aria-label="Каталог" onClick={e => {
      if (e.target === menu.current) menu.current.close()
    }}>
      <div className="drawer">
        <div><strong>Каталог</strong><button aria-label="Закрыть" onClick={() => menu.current.close()}>×</button></div>
        {sections.map(([id, title, children]) => <div key={id}>
          {link([id, title])}
          {children && <div className="nested">{children.map(link)}</div>}
        </div>)}
      </div>
    </dialog>
    <main>
      {home && <section className="hero" aria-label="Экипировка для любых условий">
        <img src="/demo/antars.webp" width="1448" height="1086"
          alt="Экипировка для любых условий" fetchPriority="high"/>
        {banners.map(([id, label]) => <a key={id} href={'#' + id} aria-label={label}/>)}
      </section>}
      <section id="catalog">
        <nav aria-label="Категории">{sections.slice(1,10).map(link)}</nav>
        {!home && !searching && <div className="crumbs">
          {link(sections[0])} / {parent && <>{link([page.parent, parent.label])} / </>}{page.label}
        </div>}
        <div className="catalog-head">
          <h2>{searching ? 'Результаты поиска' : home ? 'Хиты продаж' : page.label}</h2>
          {(searching || (!basket && !info[key] && !['men','women','kids'].includes(page.parent || key))) &&
            <div className="audience" role="group" aria-label="Для кого">
              {audiences.map((label, i) => <button key={i} aria-pressed={i === audience}
                onClick={() => setAudience(i)}>{label}</button>)}
            </div>}
        </div>
        {!searching && subs?.length > 0 && <div className="sub">{subs.map(link)}</div>}
        {!searching && info[key] ? <p>{info[key]}</p> : <>
          <div className="grid">{visible.map(p => <ProductCard key={p.id} item={p} count={cart[p.id]}
            change={delta => setCart(old => ({ ...old, [p.id]: Math.max(0, (old[p.id] || 0) + delta) }))}/>)}</div>
          {!visible.length && <p>{basket ? 'Корзина пуста.' : 'В этом разделе пока нет товаров.'}
            <a href="#home" onClick={navigate}> Все товары</a></p>}
          {basket && count > 0 && <h3>Итого {money(visible.reduce((sum,p) => sum + cart[p.id] * p.price, 0))}</h3>}
        </>}
        <footer>{sections.slice(10).map(link)}<p>Демонстрационная витрина · Оформление заказа пока недоступно</p></footer>
      </section>
    </main>
  </>
}
