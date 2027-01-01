import React,{useEffect,useState} from 'react'

const roles={owner:'Владелец',catalog:'Каталог и склад',sales:'Менеджер продаж',analyst:'Аналитик'}
const statuses={new:'Новый',confirmed:'Подтверждён',ready:'Собран',completed:'Завершён',cancelled:'Отменён'}
export async function downloadExcel(path,name){
  const r=await fetch('/api/excel/'+path,{headers:{Authorization:'Bearer '+sessionStorage.getItem('token')}})
  if(!r.ok){const e=await r.json();throw Error(e.detail||'Не удалось скачать файл')}
  const url=URL.createObjectURL(await r.blob()),a=document.createElement('a')
  a.href=url;a.download=name+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
export function ExcelProducts({request,run,busy,search,reload}){
  const [message,setMessage]=useState('')
  return <div className="back-tools">
    <button className="link" disabled={busy} onClick={()=>run(()=>downloadExcel('products?search='+encodeURIComponent(search),'antars-products'))}>Скачать Excel / шаблон</button>
    <label className="excel-upload">Импорт XLSX
      <input type="file" accept=".xlsx" disabled={busy} onChange={e=>{
        const file=e.target.files[0];e.target.value=''
        if(!file||!confirm('Применить изменения из файла? В случае ошибки импорт будет отменён полностью.'))return
        setMessage('')
        run(async()=>{const r=await request('excel/products','POST',file);setMessage('Создано '+r.created+' · обновлено '+r.updated);await reload()})
      }}/></label>
    {message&&<span role="status">{message}</span>}
  </div>
}
export function Dashboard({request,run,busy,currency}){
  const [period,setPeriod]=useState(30)
  const [data,setData]=useState(null)
  const money=n=>currency.format(n/100)
  async function load(){setData(await request('dashboard?days='+period))}
  useEffect(()=>{run(load)},[period])
  return <article className="dashboard">
    <section><h1>Обзор продаж</h1><div className="back-tools">
      <select aria-label="Период" value={period} disabled={busy} onChange={e=>setPeriod(Number(e.target.value))}>
        {[7,30,90].map(n=><option key={n} value={n}>{n} дней</option>)}</select>
      <button className="link" disabled={busy} onClick={()=>run(load)}>Обновить</button>
    </div></section>
    {data&&<>
      <div className="metrics">{[
        ['Завершённые заказы',data.counts.completed||0],['Сумма завершённых',money(data.revenue)],
        ['Средний чек',money(data.average)],['Все оформленные заказы',Object.values(data.counts).reduce((a,b)=>a+b,0)]
      ].map(([label,value])=><div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
      <h2>Продажи по дням</h2>
      <p className="chart-caption">Сумма завершённых заказов по дате оформления (UTC). Фактические банковские поступления пока не учитываются.</p>
      <div className="bar-chart" role="img" aria-label="График суммы завершённых заказов по дням">
        {data.days.map(d=><div key={d.date} className="chart-col" title={d.date+' — '+money(d.total)}><i style={{height:Math.max(d.total?2:0,100*d.total/Math.max(1,...data.days.map(x=>x.total)))+'%'}}/></div>)}
      </div>
      <div className="chart-axis"><span>{data.days[0]?.date}</span><span>{data.days.at(-1)?.date}</span></div>
      <div className="dashboard-bottom">
        <div><h2>Статусы заказов</h2>{Object.entries(statuses).map(([id,title])=><p className="metric-row" key={id}><span>{title}</span><b>{data.counts[id]||0}</b></p>)}</div>
        <div><h2>Популярные товары</h2>{data.top.length?data.top.map(p=><p className="metric-row" key={p.sku+'-'+p.name}><span>{p.name} · {p.sku}</span><b>{p.quantity} шт.</b></p>):<p>Пока нет завершённых продаж</p>}</div>
      </div>
    </>}
  </article>
}

export function Warehouse({request,run,busy}){
  const [search,setSearch]=useState('')
  const [threshold,setThreshold]=useState(5)
  const [filter,setFilter]=useState('all')
  const [rows,setRows]=useState([])
  const [next,setNext]=useState(null)
  const [edit,setEdit]=useState(null)
  async function load(append=false){
    const r=await request('warehouse?search='+encodeURIComponent(search)+'&threshold='+threshold+'&filter='+filter+(append&&next?'&before='+next:''))
    setRows(prev=>append?[...prev,...r.rows]:r.rows);setNext(r.next)
  }
  useEffect(()=>{run(()=>load())},[])
  return <article className="warehouse">
    <h1>Склад</h1>
    <form className="back-tools" onSubmit={e=>{e.preventDefault();run(()=>load())}}>
      <label>Товар или артикул<input value={search} onChange={e=>setSearch(e.target.value)}/></label>
      <label>Остатки<select value={filter} onChange={e=>setFilter(e.target.value)}>
        <option value="all">Все</option><option value="low">Мало</option><option value="empty">Нет свободного</option><option value="reserved">В резерве</option>
      </select></label>
      <label>Порог низкого остатка<input type="number" min="0" max="999999999" value={threshold} onChange={e=>setThreshold(e.target.value)} required/></label>
      <button disabled={busy}>Применить</button>
    </form>
    {edit&&<form className="commerce-form" key={edit.id+':'+edit.variant} onSubmit={e=>{
      e.preventDefault();const f=new FormData(e.currentTarget)
      run(async()=>{
        await request('warehouse/'+edit.id,'PATCH',{version:edit.version,variant:edit.variant,stock:Number(f.get('stock')),reason:f.get('reason')})
        setEdit(null);await load()
      })
    }}>
      <h3>{edit.name} · {edit.sku}</h3>
      <p>{[edit.size,edit.height,edit.color].filter(Boolean).join(' / ')} · Резерв {edit.reserved}</p>
      <label>Фактический остаток, шт.<input name="stock" type="number" defaultValue={edit.stock} min={edit.reserved} max="999999999" required/></label>
      <label>Причина изменения<input name="reason" required minLength={2} maxLength={200} placeholder="Поставка, инвентаризация, списание…"/></label>
      <button disabled={busy}>Сохранить остаток</button> <button className="link" type="button" onClick={()=>setEdit(null)}>Отмена</button>
    </form>}
    <div className="scroll"><table><thead><tr>{['Товар / вариант','Артикул','На складе','Резерв','Свободно',''].map((h,i)=><th key={i}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(r=><tr key={r.id+':'+r.variant}><td>{r.name}<br/><small>{[r.size,r.height,r.color].filter(Boolean).join(' / ')}</small></td>
        <td>{r.sku}</td><td>{r.stock}</td><td>{r.reserved}</td><td><span className={r.free<=Number(threshold)?'zero':'stock'}>{r.free}</span></td>
        <td><button className="link" disabled={busy} onClick={()=>setEdit(r)}>Изменить остаток</button></td></tr>)}</tbody></table></div>
    {!rows.length&&<p>Нет подходящих позиций</p>}
    {next&&<button disabled={busy} onClick={()=>run(()=>load(true))}>Показать ещё</button>}
  </article>
}

export function Customers({request,run,busy}){
  const [rows,setRows]=useState([])
  const [search,setSearch]=useState('')
  const [more,setMore]=useState(false)
  async function load(append=false){
    const r=await request('customers?search='+encodeURIComponent(search)+(append?'&before='+rows.at(-1).id:''))
    setRows(prev=>append?[...prev,...r]:r);setMore(r.length===100)
  }
  useEffect(()=>{run(()=>load())},[])
  function toggle(r){if(confirm((r.blocked?'Разблокировать ':'Заблокировать ')+r.email+'?'))run(async()=>{
    await request('customers/'+r.id,'PATCH',{blocked:!r.blocked});await load()
  })}
  return <article><h1>Покупатели</h1>
    <form className="back-tools" onSubmit={e=>{e.preventDefault();run(()=>load())}}><input aria-label="Поиск покупателя" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Имя, телефон, почта"/>
      <button disabled={busy}>Поиск</button></form>
    <div className="scroll"><table><thead><tr>{['Покупатель','Телефон','Организация','Заказы','Статус',''].map((h,i)=><th key={i}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(r=><tr key={r.id}><td>{r.name||'Без имени'}<br/><small>{r.email}</small></td><td>{r.phone||'—'}</td>
        <td>{r.organization||'—'}</td><td>{r.orders}</td><td>{r.blocked?'Заблокирован':'Активен'}</td><td>
        <button className="link" disabled={busy} onClick={()=>toggle(r)}>{r.blocked?'Разблокировать':'Заблокировать'}</button></td></tr>)}</tbody></table></div>
    {!rows.length&&<p>Покупатели не найдены</p>}
    {more&&<button disabled={busy} onClick={()=>run(()=>load(true))}>Показать ещё</button>}
  </article>
}

function StaffForm({row,request,run,busy,load}){
  return <form className="commerce-form" onSubmit={e=>{
    e.preventDefault();const form=e.currentTarget;const f=new FormData(form)
    run(async()=>{
      if(row)await request('staff/'+row.id,'PATCH',{role:f.get('role'),enabled:f.has('enabled'),password:f.get('password')||null})
      else await request('staff','POST',{username:f.get('username'),role:f.get('role'),password:f.get('password')})
      await load()
      form.reset()
    })
  }}>
    {row?<h3>{row.username}</h3>:<label>Логин<input name="username" required pattern="[a-z0-9_\-]{3,40}" maxLength={40}/></label>}
    <label>Роль<select name="role" defaultValue={row?.role||'catalog'}>
      {Object.entries(roles).filter(([id])=>id!=='owner').map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
    <label>{row?'Новый пароль (если меняется)':'Пароль'}<input type="password" name="password" minLength={12} maxLength={128} required={!row} autoComplete="new-password"/></label>
    {row&&<label><input type="checkbox" name="enabled" defaultChecked={row.enabled}/>Доступ разрешён</label>}
    <button disabled={busy}>{row?'Сохранить доступ':'Создать сотрудника'}</button>
  </form>
}
export function Staff({request,run,busy}){
  const [rows,setRows]=useState(null)
  const [revision,setRevision]=useState(0)
  async function load(){setRows(await request('staff'));setRevision(r=>r+1)}
  useEffect(()=>{run(load)},[])
  return <article><h1>Сотрудники и доступ</h1><p>Владелец управляет всеми разделами. Изменение роли, блокировка и сброс пароля завершают сеансы сотрудника.</p>
    {!rows?<button disabled={busy} onClick={()=>run(load)}>Загрузить сотрудников</button>:<StaffForm key={'new-'+revision} request={request} run={run} busy={busy} load={load}/>}
    {rows?.map(r=>r.role==='owner'?<p key={r.id}><b>{r.username}</b> · Владелец</p>:
      <StaffForm key={r.id+'-'+revision} row={r} request={request} run={run} busy={busy} load={load}/>)}
  </article>
}

export function Audit({request,run,busy}){
  const [rows,setRows]=useState([])
  const [more,setMore]=useState(false)
  async function load(append=false){const r=await request('audit'+(append?'?before='+rows.at(-1).id:''))
    setRows(prev=>append?[...prev,...r]:r);setMore(r.length===100)}
  useEffect(()=>{run(()=>load())},[])
  return <article><section><h1>Журнал действий</h1><button disabled={busy} onClick={()=>run(()=>load())}>Обновить</button></section>
    <div className="scroll"><table><thead><tr>{['Дата','Сотрудник','Действие','Ресурс','Детали'].map(h=><th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(r=><tr key={r.id}><td>{new Date(r.created*1000).toLocaleString('ru-RU')}</td><td>{r.username}</td>
        <td>{r.action}</td><td>{r.path}</td><td>{Object.entries(r.details||{}).map(([k,v])=>k+': '+String(v)).join(' · ')}</td></tr>)}</tbody></table></div>
    {more&&<button disabled={busy} onClick={()=>run(()=>load(true))}>Показать ещё</button>}
  </article>
}

const deliveryStates={pending:'Ожидает',sending:'Отправляется',retry:'Повторная попытка',sent:'Отправлено',skipped:'Пропущено',failed:'Ошибка'}
export function Notifications({request,run,busy}){
  const [data,setData]=useState(null)
  async function load(){setData(await request('notifications'))}
  useEffect(()=>{run(load)},[])
  return <article>
    <section><h1>Почтовые уведомления</h1><button disabled={busy} onClick={()=>run(load)}>Обновить</button></section>
    {data&&<>
      <p>Почта: {data.email_enabled?'включена':'выключена'} · Redis: {data.redis_configured?'настроен':'не настроен'} · RabbitMQ: {data.rabbitmq_configured?'настроен':'не настроен'}</p>
      <p className="chart-caption">Настройки подключения не означают, что сервисы доступны. Проверка: uv run main.py check.</p>
      <div className="metrics">{[
        ['В очереди БД',data.outbox_pending],['Отправлено',data.counts.sent||0],
        ['В обработке / повторе',(data.counts.pending||0)+(data.counts.sending||0)+(data.counts.retry||0)],
        ['Ошибки',data.counts.failed||0],['Пропущено',data.counts.skipped||0]
      ].map(([label,value])=><div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
      {data.outbox_oldest&&<p>Старейшее событие в БД: {new Date(data.outbox_oldest*1000).toLocaleString('ru-RU')}</p>}
      <h2>Последние события</h2>
      <p className="chart-caption">Адреса, коды и содержание писем не сохраняются здесь.</p>
      <div className="scroll"><table><thead><tr>{['Событие','Статус','Попытки','Дата','Ошибка'].map(h=><th key={h}>{h}</th>)}</tr></thead>
        <tbody>{data.recent.map(r=><tr key={r.id}><td>{r.topic}<br/><small>{r.id}</small></td>
          <td>{deliveryStates[r.state]||r.state}</td><td>{r.attempts}</td><td>{new Date(r.updated*1000).toLocaleString('ru-RU')}</td><td>{r.error||'—'}</td></tr>)}</tbody></table></div>
      {!data.recent.length&&<p>Пока нет обработанных сообщений</p>}
    </>}
  </article>
}
