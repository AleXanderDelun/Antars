import Orders from './Orders'
import { Dashboard, Warehouse, Customers, Staff, Audit, ExcelProducts, Notifications } from './Backoffice'
import Commerce from './Commerce'
import Business from './Business'
import { PriceFields, kopecks, discounted } from './PriceFields'
import { Inventory, inventory } from './Inventory'
import { Sections, Assignment, Gallery } from './Catalog'
import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

const currency = new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB' })

function Brand() {
  return <div className="brand">
    <svg viewBox="0 0 42 32" width="38" aria-hidden="true">
      <path fill="#ff782e" d="M0 31 17 1h8L8 31zm13 0 14-24 14 24h-9l-5-9-5 9z"/>
    </svg>АНТАРС
  </div>
}

function App() {
  const [token, setToken] = useState(sessionStorage.getItem('token'))
  const [identity, setIdentity] = useState(null)
  const [archive, setArchive] = useState(false)
  const [items, setItems] = useState(null)
  const [status,setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [edit, setEdit] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [sections, setSections] = useState([])
  const [manage, setManage] = useState(false)
  const [gallery, setGallery] = useState(null)
  const dialog = useRef(null)

  function clearSession() {
    sessionStorage.removeItem('token')
    setToken(null)
    setIdentity(null)
    setSections([])
    setStatus('')
    setManage(false)
    setGallery(null)
    setItems(null)
    setArchive(false)
    setEdit(null)
    setSearch('')
  }

  async function request(path, method = 'GET', body) {
    const headers = body instanceof File ? {} : { 'Content-Type': 'application/json' }
    if (token) headers.Authorization = 'Bearer ' + token
    const response = await fetch('/api/' + path, { method, headers, body: body instanceof File ? body : JSON.stringify(body) })
    if (response.status === 204) return
    if (response.status === 401 && token) clearSession()
    const result = await response.json()
    if (!response.ok) throw Error(typeof result.detail === 'string' ? result.detail : 'Проверьте поля формы')
    return result
  }

  async function run(action) {
    setBusy(true)
    setError('')
    try { await action() }
    catch (e) { setError(e instanceof TypeError ? 'Нет связи с сервером' : e.message) }
    finally { setBusy(false) }
  }

  async function refresh() { setSections(await request('categories')) }

  function load() {
    return run(async () => {
      await refresh()
      const rows = []
      let page
      do {
        const cursor = rows.length ? '&before=' + rows.at(-1).id : ''
        page = await request('products?archived=' + archive + '&limit=100' + cursor)
        rows.push(...page)
      } while (page.length === 100)
      setItems(rows)
    })
  }

  function changeArchive(item) {
    if (!archive && !window.confirm('Перенести «' + item.name + '» в архив?')) return
    run(async () => {
      const path = 'products/' + item.id + (archive ? '/restore' : '') + '?version=' + item.version
      await request(path, archive ? 'POST' : 'DELETE')
      setItems(items.filter(row => row.id !== item.id))
    })
  }

  const sectionState = id => id === 'products' ? false : id === 'categories' ? true : id
  function identify() {
    return run(async () => {
      const me = await request('me')
      setManage(sectionState(me.sections[0]))
      setIdentity(me)
    })
  }
  useEffect(() => { if (token) identify() }, [token])
  useEffect(() => {
    if (!identity) return
    if (manage === false && identity.sections.includes('products')) load()
    else if (manage === true && identity.sections.includes('categories')) run(refresh)
  }, [identity, manage, archive])
  useEffect(() => { if (edit) dialog.current.showModal() }, [edit])

  function login(event) {
    event.preventDefault()
    const password = event.target.elements.password.value
    run(async () => {
      const result = await request('login', 'POST', { password, username: event.target.elements.username.value.trim() })
      sessionStorage.setItem('token', result.token)
      setToken(result.token)
    })
  }

  function save(event) {
    event.preventDefault()
    const form = new FormData(event.target)
    const { sku, name, price, stock } = Object.fromEntries(form)
    const discount_percent = Number(form.get('discount'))
    const body = { sku, name, description: form.get('description'), tags: form.getAll('tags'), published: form.has('published'),
      audience: Number(form.get('audience')), price_kopecks: kopecks(price), discount_percent, stock: Number(stock) }
    run(async () => {
      Object.assign(body, inventory(form))
      if (edit.id) body.color_photos = JSON.parse(form.get('covers'))
      const item = edit.id
        ? await request('products/' + edit.id, 'PUT', { ...body, version: edit.version })
        : await request('products', 'POST', body)
      setItems(edit.id ? items.map(p => p.id === item.id ? item : p) : [item, ...items])
      if (!edit.id) setGallery(item.id)
      setEdit(null)
      setSearch('')
    })
  }

  const warning = error && <p role="alert">{error}</p>
  if (!token) return <main className="login">
    <form onSubmit={login}>
      <Brand/>
      <h1>Вход в панель</h1>
      <label>Логин<input name="username" required maxLength={40} autoComplete="username" defaultValue="admin"/></label>
      <label>Пароль администратора
        <input type="password" autoComplete="current-password" name="password" required maxLength={128} autoFocus/>
      </label>
      {warning}
      <button disabled={busy}>Войти</button>
    </form>
  </main>

  if (!identity) return <main className="wrap"><p>Загрузка профиля…</p>{warning}
    {error && <button onClick={identify}>Повторить</button>}
    <button className="link" onClick={()=>{clearSession();setError('')}}>Выйти</button></main>
  const tabs = {dashboard:'Обзор',products:'Товары',categories:'Категории и профессии',warehouse:'Склад',
    orders:'Заказы',commerce:'Доставка и промокоды',business:'Корпоративные клиенты',customers:'Покупатели',staff:'Сотрудники',audit:'Журнал',notifications:'Уведомления'}
  const roleNames = {owner:'Владелец',catalog:'Каталог и склад',sales:'Менеджер продаж',analyst:'Аналитик'}
  const shown = items?.filter(p => {
    const free = p.stock - p.reserved
    if (status === 'low' && !(free > 0 && free <= 5)) return false
    if (status === 'empty' && free > 0) return false
    if (status === 'draft' && p.published) return false
    if (status === 'photos' && p.photos.length) return false
    if (status === 'reserved' && !p.reserved) return false
    return (p.name + ' ' + p.sku).toLowerCase().includes(search.trim().toLowerCase())
  })
  return <>
    <header><div className="wrap">
      <Brand/><span>{identity.username} · {roleNames[identity.role]}</span>
      <button className="link" disabled={busy} onClick={() => run(async () => {
        try { await request('logout', 'POST') } finally { clearSession() }
      })}>Выйти</button>
    </div></header>
    <main className="wrap">
      <nav className="admin-nav" aria-label="Разделы панели">
        {identity.sections.map(id=><button key={id} disabled={busy}
          aria-current={manage === sectionState(id) && !gallery ? 'page' : undefined}
          className={manage === sectionState(id) && !gallery ? '' : 'link'}
          onClick={()=>{
            if (id==='products' && manage===false && gallery) load()
            setManage(sectionState(id)); setGallery(null); setError('')
          }}>{tabs[id]}</button>)}
      </nav>
      {!edit && warning}
      {manage === 'dashboard' ? <Dashboard request={request} run={run} busy={busy} currency={currency}/> :
        manage === 'warehouse' ? <Warehouse request={request} run={run} busy={busy}/> :
        manage === 'customers' ? <Customers request={request} run={run} busy={busy}/> :
        manage === 'staff' ? <Staff request={request} run={run} busy={busy}/> :
        manage === 'notifications' ? <Notifications request={request} run={run} busy={busy}/> :
        manage === 'audit' ? <Audit request={request} run={run} busy={busy}/> :
        manage === 'business' ? <Business request={request} run={run} busy={busy} currency={currency}/> :
        manage === 'commerce' ? <Commerce request={request} run={run} busy={busy}/> :
        manage === 'orders' ? <Orders request={request} run={run} busy={busy} currency={currency}/> :
        manage === true ? <Sections rows={sections} refresh={refresh} request={request} run={run} busy={busy}/> :
        gallery ? <Gallery item={items.find(p => p.id === gallery)} run={run} request={request} busy={busy}
          update={item => setItems(prev => prev.map(p => p.id === item.id ? item : p))}/> :
      <><section>
        <h1>{archive ? 'Архив' : 'Товары'} <small>{items?.length}</small></h1>
        <div>
        <button className="link" disabled={busy} onClick={() => {
          setItems(null); setStatus(''); setSearch(''); setArchive(!archive)
        }}>{archive ? 'К товарам' : 'Архив'}</button>
        {!archive && <button disabled={busy || !items} onClick={() => setEdit({})}>+ Добавить товар</button>}</div>
      </section>
      {!items ? (error ? <button onClick={load}>Повторить</button> : <p>Загрузка…</p>) :
        <article>
          <input type="search" aria-label="Поиск" placeholder="Поиск по названию или артикулу"
            value={search} onChange={e => setSearch(e.target.value)}/>
          <select aria-label="Фильтр товаров" value={status} onChange={e => setStatus(e.target.value)}>
            <option value="">Все товары</option><option value="low">Осталось 1–5 шт.</option>
            <option value="empty">Нет свободного остатка</option><option value="reserved">Есть резерв</option>
            <option value="photos">Без фотографий</option><option value="draft">Скрытые</option>
          </select>
          {!archive && <ExcelProducts request={request} run={run} busy={busy} search={search} reload={load}/>}
          {shown.length === 0 ? <div className="empty">
            <h2>{items.length ? 'Ничего не найдено' : archive ? 'Архив пуст' : 'В каталоге пока нет товаров'}</h2>
            {items.length ? 'Попробуйте другой запрос.' : archive ? 'Здесь появятся снятые с продажи товары.' : 'Добавьте первый товар, чтобы указать цену и остаток.'}
          </div> : <div className="scroll"><table>
            <thead><tr><th>Название</th><th>Артикул</th><th>Цена</th><th>Свободно</th><th/></tr></thead>
            <tbody>{shown.map(p => <tr key={p.id}>
              <td>{p.name}<br/><small>{p.published && !archive ? 'На витрине' : 'Скрыт'}</small></td><td>{p.sku}</td><td>{p.discount_percent > 0 && <><del>{currency.format(p.price_kopecks / 100)}</del> −{p.discount_percent}%<br/></>}
              {currency.format(discounted(p.price_kopecks, p.discount_percent) / 100)}</td>
              <td><span className={p.stock > p.reserved ? 'stock' : 'zero'}>{p.stock-p.reserved} шт.</span>{p.reserved > 0 && <small> · резерв {p.reserved}</small>}</td>
              <td>
                {!archive && <button disabled={busy} className="link" onClick={() => {
                  setError(''); setGallery(p.id)
                }}>Фото ({p.photos.length})</button>}
                {!archive && <button disabled={busy} className="link" onClick={() => setEdit(p)}>Изменить</button>}
                <button disabled={busy} className="link" onClick={() => changeArchive(p)}>
                  {archive ? 'Восстановить' : 'В архив'}
                </button>
              </td>
            </tr>)}</tbody>
          </table></div>}
        </article>}</>}
    </main>
    {edit && <dialog ref={dialog} onCancel={e => {
      if (busy) e.preventDefault()
      else { setEdit(null); setError('') }
    }}>
      <form onSubmit={save}>
        <h2>{edit.id ? 'Редактирование товара' : 'Новый товар'}</h2>
        <label>Название<input name="name" autoFocus defaultValue={edit.name} required maxLength={160}/></label>
        <label>Артикул<input name="sku" defaultValue={edit.sku} required maxLength={64}/></label>
        <label>Описание товара<textarea name="description" rows={4} maxLength={5000} defaultValue={edit.description || ''}/></label>
        <PriceFields edit={edit} currency={currency}/>
        <Inventory edit={edit}/>
        <Assignment rows={sections} edit={edit}/>
        {warning}
        <section>
          <button type="button" className="link" disabled={busy} onClick={() => { setEdit(null); setError('') }}>Отмена</button>
          <button disabled={busy}>Сохранить</button>
        </section>
      </form>
    </dialog>}
  </>
}

createRoot(document.getElementById('root')).render(<App/>)
