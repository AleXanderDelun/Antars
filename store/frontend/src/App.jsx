import Filters from './Filters'
import { filterItems } from './filters'
import Account from './Account'
import Business from './Business'
import {useAccount} from './useAccount'
import Checkout from './Checkout'
import { money, Price, Favorite, Heart } from './Shopping'
import { demos, ProductImage } from './Demo'
import ProductPage from './ProductPage'
import React, { useEffect, useRef, useState } from 'react'
import { navigation, services } from './catalog'


function label(option) {
  return [option.size && 'Размер ' + option.size, option.height && 'Рост ' + option.height,
    option.color].filter(Boolean).join(' · ')
}

function linesFor(item) {
  if (!item.variants.length) return [{ ...item, line: item.id }]
  return item.variants.map(v => ({
    ...item, variant:v.key, size:v.size, height:v.height, color:v.color, line: item.id + ':' + v.key, option: label(v), stock: v.stock
  }))
}

function ProductCard({ item, favorites, basket, quantity, change }) {
  const [picked, setPicked] = useState('')
  const options = linesFor(item)
  const line = basket ? item : options.find(v => v.line === picked) || options.find(v => v.stock) || options[0]
  const count = quantity(line)
  const [hover, setHover] = useState(false)
  const [index, setIndex] = useState(0)
  const total = item.photos.length
  const cover = Math.max(0,item.photos.indexOf(item.color_photos?.[line.color]))
  const shown = total ? (cover + (hover && total > 1 ? 1 : index)) % total : 0
  const href = '#product/' + item.id + '/' + line.line
  return <article>
    <a className="photo" href={href} aria-label={'Открыть товар — ' + item.name}
      onPointerEnter={e => setHover(e.pointerType === 'mouse')}
      onPointerLeave={e => { setHover(false); if (e.pointerType === 'mouse') setIndex(0) }}
      >
      {total ? item.photos.map((key, i) =>
        <ProductImage item={item} index={i} size="medium" key={key}
          alt={item.name} hidden={i !== shown} loading="lazy"/>) : 'Фото скоро появится'}
    </a>
    <Favorite item={item} favorites={favorites}/>
    {total > 1 && <button className="angle" aria-label="Сменить ракурс"
      onClick={() => { setIndex((index + 1) % total); setHover(false) }}>{shown + 1} / {total} ›</button>}
    <small>{item.column !== undefined && 'Демо · '}{['Унисекс', 'Мужская модель', 'Женская модель', 'Детская модель'][item.audience]}</small>
    <h3><a href={href}>{item.name}</a></h3>
    {basket && line.option && <p className="chosen">{line.option}</p>}
    {!basket && item.variants.length > 0 && <label className="variant">Вариант
      <select value={line.line} onChange={e => { setPicked(e.target.value); setIndex(0) }}>
        {options.map(v => <option key={v.line} value={v.line} disabled={!v.stock}>
          {v.option}{v.stock ? '' : ' — нет в наличии'}
        </option>)}
      </select>
    </label>}
    {line.stock > 0 && <small>В наличии · {line.stock} шт.</small>}
    {item.attributes.length > 0 && <details>
      <summary>Характеристики</summary>
      <dl>{item.attributes.map(a => <div key={a.name}><dt>{a.name}</dt><dd>{a.value}</dd></div>)}</dl>
    </details>}
    <div className="buy"><Price item={item}/>
      {count ? <div>
        <button aria-label="Уменьшить количество" onClick={() => change(line, -1)}>−</button>
        {count}
        <button disabled={count >= Math.min(100,line.stock)} aria-label="Увеличить количество" onClick={() => change(line, 1)}>+</button>
      </div> : <button disabled={!line.stock} onClick={() => change(line, 1)}>{line.stock ? 'В корзину' : 'Нет в наличии'}</button>}
    </div>
  </article>
}

const info = {
  help: 'Выберите раздел в каталоге. Чтобы увидеть другой ракурс, наведите курсор на фото или нажмите счётчик фотографий. Нажмите на фото, чтобы открыть товар. Количество товаров в корзине можно изменить кнопками «+» и «−».'
}

export default function App() {
  const menu = useRef(null)
  const account = useAccount()
  const {favorites,cart,setCart,profile} = account
  const [data, setData] = useState(null)
  const [failed, setFailed] = useState(false)
  const [hash, setKey] = useState(location.hash.slice(1))
  const { routes, sections, groups, matches, buttons } = navigation(data?.categories || [])
  const key = routes.has(hash) ? hash : 'home'
  const products = data?.products || []
  useEffect(() => {
    fetch('/api/catalog').then(response => {
      if (!response.ok) throw Error()
      return response.json()
    }).then(result => {
      if (result.show_demo_products) result.products = [...result.products, ...demos]
      setData(result)
    }).catch(() => setFailed(true))
  }, [])
  const [query, setQuery] = useState('')
  const [receipt, setReceipt] = useState(null)
  useEffect(() => { setReceipt(null) }, [profile?.email])
  function complete(result, purchased) {
    setReceipt(result)
    setCart(old => {
      const next = { ...old }
      for (const row of purchased) delete next[row.line]
      return next
    })
    fetch('/api/catalog').then(r => r.ok ? r.json() : null).then(result => {
      if (!result) return
      if (result.show_demo_products) result.products = [...result.products, ...demos]
      setData(result)
    }).catch(() => {})
    window.scrollTo(0,0)
  }
  function navigate() {
    menu.current?.close()
    setKey(location.hash.slice(1))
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
  const grandparent = routes.get(parent?.parent)
  const showTiles = page.children?.some(([id]) => portraits.includes(id) || routes.get(id)?.photo)
  const subs = page.children?.length ? page.children : parent?.children
  const searching = Boolean(query.trim())
  const detail = !searching && hash.startsWith('product/')
  const [, productId, initial] = hash.split('/')
  const item = detail && products.find(p => String(p.id) === productId)
  const home = !detail && !searching && key === 'home'
  function change(v, delta) {
    setReceipt(null)
    setCart(old => ({ ...old, [v.line]: Math.max(0,
      Math.min(100,v.stock, Math.min(v.stock, old[v.line] || 0) + delta)) }))
  }
  const basket = !searching && key === 'cart'
  const quantity = p => Math.min(p.stock, Math.max(0, Number(cart[p.line]) || 0))
  const lines = products.flatMap(linesFor)
  const count = lines.reduce((sum, p) => sum + quantity(p), 0)
  const saved = products.filter(p => favorites.ids.has(p.id))
  const savings = lines.reduce((sum,p) => sum + quantity(p) * ((p.old_price_kopecks ?? p.price_kopecks) - p.price_kopecks), 0)
  const candidates = (basket ? lines : products).filter(p => {
    if (basket) return quantity(p) > 0
    if (!searching && key === 'favorites') return favorites.ids.has(p.id)
    if (!searching) return matches(p, key)
    const labels = [...routes.keys()].filter(k => k !== 'home' && matches(p, k)).map(k => routes.get(k).label)
    return [p.name, ...labels].join(' ').toLowerCase().includes(query.trim().toLowerCase())
  })

  const [selection,setSelection] = useState({})
  const scope = searching ? 'search:' + query.trim() : key
  const filters = selection.scope === scope ? selection.value : {}
  const canFilter = !basket && !detail && (searching || !info[key])
  if (!searching && key === 'sale') candidates.sort((a,b) => b.discount_percent - a.discount_percent)

  const visible = canFilter ? filterItems(candidates,filters,matches) : candidates
  async function repeatOrder(order) {
    const response = await fetch('/api/catalog')
    if (!response.ok) throw Error('Каталог недоступен')
    const result = await response.json()
    if (result.show_demo_products) result.products = [...result.products,...demos]
    setData(result)
    const available = result.products.filter(p=>p.column===undefined).flatMap(linesFor)
    let added=0, limited=0
    const changes=[]
    for (const l of order.lines) {
      const match=available.find(v=>v.id===l.product_id && (v.variant??null)===l.variant)
      const n=match?Math.min(l.quantity,100,Math.max(0,match.stock-(cart[match.line]||0)),100-(cart[match.line]||0)):0
      if(n>0){changes.push([match.line,n]);added+=n}
      if(n<l.quantity)limited+=1
    }
    if(added)setCart(old=>{const next={...old};for(const [id,n] of changes)next[id]=Math.min(100,(next[id]||0)+n);return next})
    return 'Добавлено '+added+' шт. по актуальным ценам.'+(limited?' Часть позиций недоступна или ограничена остатком.':'')
  }
  if (account.loading) return <p role="status">Загрузка магазина…</p>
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
          value={query} onChange={e => { setQuery(e.target.value) }}/>
      </form>
      <a href="#account" className="saved" aria-label="Личный кабинет" title="Личный кабинет" onClick={navigate}>
        <svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke={profile?'#ff781b':'currentColor'} strokeWidth="1.8">
          <circle cx="12" cy="7" r="4"/><path d="M4 21v-2a8 6 0 0 1 16 0v2Z"/>
        </svg>
      </a>
      <a href="#favorites" className="saved" aria-label={'Избранное (' + saved.length + ')'}
        onClick={() => { if (hash === 'favorites') navigate() }}>
        <Heart active={saved.length > 0}/><span>Избранное</span>{saved.length}
      </a>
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
      {account.error && <p className="sync-error" role="alert">{account.error} <button onClick={account.sync}>Повторить</button></p>}
      {home && <section className="hero" aria-label="Экипировка для любых условий">
        <img src="/demo/banner.webp" width="1448" height="437"
          alt="Экипировка для любых условий" fetchPriority="high"/>
        {buttons.length > 0 && <div className="hero-actions">
          {buttons.map(([id,label]) => <button key={id} onClick={() => { location.hash = id }}>{label}</button>)}
        </div>}
      </section>}
      <section id="catalog">
        {home && <CategoryTiles rows={homeTiles(groups,routes,data?.categories || [])} routes={routes} home/>}
        <nav aria-label="Категории">{groups.map(link)}</nav>
        {detail ? <>
          <div className="crumbs">{link(sections[0])} / {item?.name || 'Товар'}</div>
          {item ? <ProductPage key={hash} item={item} options={linesFor(item)} initial={initial}
            quantity={quantity} change={change} favorites={favorites}/> :
            <p>{failed ? 'Каталог недоступен' : data ? 'Товар недоступен' : 'Загрузка…'}</p>}
        </> : <>
        {!home && !searching && <div className="crumbs">
          {link(sections[0])} / {grandparent && <>{link([parent.parent, grandparent.label])} / </>}{parent && <>{link([page.parent, parent.label])} / </>}{page.label}
        </div>}
        <div className="catalog-head">
          <h2>{searching ? 'Результаты поиска' : home ? 'Все товары' : page.label}</h2>
        </div>
        {!searching && subs?.length > 0 && (showTiles ? <CategoryTiles rows={subs} routes={routes}/> : <div className="sub">{subs.map(link)}</div>)}
        {!searching && key==='account' ? <Account account={account} onRepeat={repeatOrder}/> : !searching && key==='business' ? <Business key={profile?.email || 'guest'} profile={profile} products={products} onAccepted={()=>fetch('/api/catalog').then(r=>r.ok?r.json():null).then(result=>{if(result){if(result.show_demo_products)result.products=[...result.products,...demos];setData(result)}}).catch(()=>{})}/> : !searching && info[key] ? <p>{info[key]}</p> : <>
          {canFilter && candidates.length > 0 && <Filters items={candidates} routes={routes} matches={matches}
            value={filters} update={value => setSelection({scope,value})} count={visible.length}/>}
          {basket && receipt && <div className="receipt" role="status">
            <h2>Заказ №{receipt.number} принят</h2>
            <p>{receipt.delivery_fee===null?'За товары':'Сумма заказа'} {money(receipt.total)}. {receipt.delivery_fee===null && 'Стоимость доставки согласуется отдельно. '}Менеджер свяжется с вами для подтверждения.</p>
            <a href="#home">Продолжить покупки →</a>
          </div>}
          <div className="grid">{visible.map(p => <ProductCard key={basket ? 'cart-' + p.line : p.id}
            item={p} favorites={favorites} basket={basket} quantity={quantity}
            change={change}/>)}</div>
          {failed && <p>Каталог недоступен. <button onClick={() => location.reload()}>Повторить</button></p>}
          {!failed && !data && <p>Загрузка каталога…</p>}
          {data && !(basket && receipt) && !visible.length && <p>{basket ? 'Корзина пуста.' : !searching && key === 'favorites' && !saved.length ?
            'В избранном пока пусто. Нажмите на сердце рядом с товаром.' : 'Подходящих товаров пока нет.'}
            <a href="#home" onClick={() => {setSelection({}); navigate()}}> Все товары</a></p>}
          {basket && !visible.some(p => p.column !== undefined) && savings > 0 && <p className="savings">Экономия {money(savings)}</p>}
          {basket && count > 0 && <Checkout key={profile?.email || "guest"} profile={profile} items={visible} quantity={quantity} complete={complete}/>}
        </>}
        </>}
        <footer>{services.map(link)}</footer>
      </section>
    </main>
  </>
}

const artwork = {clothing:[33,343], shoes:[390,327], ppe:[730,327], accessories:[1073,343]}
function homeTiles(groups,routes,categories) {
  const tiles = groups.filter(([id]) => artwork[id] || routes.get(id).photo)
  // Preserve the original artwork order until an administrator reorders the root sections.
  const positions = new Map(categories.map(c => [c.key,c.position]))
  if (positions.get('accessories') === 10 && positions.get('ppe') === 11) {
    const order = Object.keys(artwork)
    tiles.sort(([a],[b]) => (artwork[a] ? order.indexOf(a) : 4) - (artwork[b] ? order.indexOf(b) : 4))
  }
  return tiles
}
const portraits = ['men','women','kids']
function CategoryTiles({rows,routes,home}) {
  if (!rows.length) return null
  return <section className="tiles">
    {home && <h2>Категории</h2>}
    <div className={home ? '' : 'children'}>{rows.map(([id,label]) => {
      const photo = routes.get(id).photo
      const [x,width] = artwork[id] || []
      const portrait = portraits.indexOf(id)
      return <a key={id} href={'#'+id} style={{'--w':width || 340}}>
        {photo ? <img className="cover" src={'/api/catalog/categories/'+id+'/cover/'+photo} alt=""/> :
          width ? <img className="sample" style={{'--x':x}} src="/demo/antars.webp" alt={label}/> :
          portrait >= 0 && <span className="portrait" style={{backgroundPosition:portrait*50+'% 10%'}}/>}
        {(!width || photo) && <strong>{label}</strong>}
      </a>
    })}</div>
  </section>
}
