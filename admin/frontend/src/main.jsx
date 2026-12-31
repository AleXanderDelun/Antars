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
  const [items, setItems] = useState(null)
  const [search, setSearch] = useState('')
  const [edit, setEdit] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const dialog = useRef(null)

  function clearSession() {
    sessionStorage.removeItem('token')
    setToken(null)
    setItems(null)
    setEdit(null)
    setSearch('')
  }

  async function request(path, method = 'GET', body) {
    const headers = { 'Content-Type': 'application/json' }
    if (token) headers.Authorization = 'Bearer ' + token
    const response = await fetch('/api/' + path, { method, headers, body: JSON.stringify(body) })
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

  function load() {
    return run(async () => setItems(await request('products')))
  }

  useEffect(() => { if (token) load() }, [token])
  useEffect(() => { if (edit) dialog.current.showModal() }, [edit])

  function login(event) {
    event.preventDefault()
    const password = event.target.elements.password.value
    run(async () => {
      const result = await request('login', 'POST', { password })
      sessionStorage.setItem('token', result.token)
      setToken(result.token)
    })
  }

  function save(event) {
    event.preventDefault()
    const { sku, name, price, stock } = Object.fromEntries(new FormData(event.target))
    const [rubles, cents = ''] = price.replace(',', '.').split('.')
    const body = { sku, name, price_kopecks: Number(rubles + cents.padEnd(2, '0')), stock: Number(stock) }
    run(async () => {
      const item = edit.id
        ? await request('products/' + edit.id, 'PUT', body)
        : await request('products', 'POST', body)
      setItems(edit.id ? items.map(p => p.id === item.id ? item : p) : [item, ...items])
      setEdit(null)
      setSearch('')
    })
  }

  const warning = error && <p role="alert">{error}</p>
  if (!token) return <main className="login">
    <form onSubmit={login}>
      <Brand/>
      <h1>Вход в панель</h1>
      <label>Пароль администратора
        <input type="password" autoComplete="current-password" name="password" required maxLength={128} autoFocus/>
      </label>
      {warning}
      <button disabled={busy}>Войти</button>
    </form>
  </main>

  const shown = items?.filter(p => (p.name + ' ' + p.sku).toLowerCase().includes(search.trim().toLowerCase()))
  return <>
    <header><div className="wrap">
      <Brand/><span>Управление магазином</span>
      <button className="link" disabled={busy} onClick={() => run(async () => {
        try { await request('logout', 'POST') } finally { clearSession() }
      })}>Выйти</button>
    </div></header>
    <main className="wrap">
      <section>
        <h1>Товары <small>{items?.length}</small></h1>
        <button disabled={busy || !items} onClick={() => setEdit({})}>+ Добавить товар</button>
      </section>
      {!edit && warning}
      {!items ? (error ? <button onClick={load}>Повторить</button> : <p>Загрузка…</p>) :
        <article>
          <input type="search" aria-label="Поиск" placeholder="Поиск по названию или артикулу"
            value={search} onChange={e => setSearch(e.target.value)}/>
          {shown.length === 0 ? <div className="empty">
            <h2>{items.length ? 'Ничего не найдено' : 'В каталоге пока нет товаров'}</h2>
            {items.length ? 'Попробуйте другой запрос.' : 'Добавьте первый товар, чтобы указать цену и остаток.'}
          </div> : <div className="scroll"><table>
            <thead><tr><th>Название</th><th>Артикул</th><th>Цена</th><th>Остаток</th><th/></tr></thead>
            <tbody>{shown.map(p => <tr key={p.id}>
              <td>{p.name}</td><td>{p.sku}</td><td>{currency.format(p.price_kopecks / 100)}</td>
              <td><span className={p.stock ? 'stock' : 'zero'}>{p.stock} шт.</span></td>
              <td><button className="link" onClick={() => setEdit(p)}>Изменить</button></td>
            </tr>)}</tbody>
          </table></div>}
        </article>}
    </main>
    {edit && <dialog ref={dialog} onCancel={e => {
      if (busy) e.preventDefault()
      else { setEdit(null); setError('') }
    }}>
      <form onSubmit={save}>
        <h2>{edit.id ? 'Редактирование товара' : 'Новый товар'}</h2>
        <label>Название<input name="name" autoFocus defaultValue={edit.name} required maxLength={160}/></label>
        <label>Артикул<input name="sku" defaultValue={edit.sku} required maxLength={64}/></label>
        <label>Цена, ₽<input name="price" inputMode="decimal" pattern="[0-9]{1,10}([.,][0-9]{1,2})?"
          defaultValue={edit.id ? (edit.price_kopecks / 100).toFixed(2) : ''} required/></label>
        <label>Остаток, шт.<input name="stock" type="number" defaultValue={edit.stock ?? 0}
          min="0" max="999999999" required/></label>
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
