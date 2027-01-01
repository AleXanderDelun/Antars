import React,{useEffect,useState} from 'react'
import {authorization} from './useAccount'
import {money} from './Shopping'

const fields=[
 ['name','Наименование организации',160],['inn','ИНН',12],['kpp','КПП (если есть)',9],['ogrn','ОГРН / ОГРНИП (если есть)',15],
 ['address','Юридический адрес',500],['contact','Контактное лицо',120],['phone','Телефон',32]
]
const statuses={new:'На рассмотрении',offered:'Предложение готово',expired:'Срок предложения истёк',accepted:'Принято',declined:'Закрыто'}
async function request(path='',method='GET',body) {
  const r=await fetch('/api/business'+path,{method,headers:{...authorization(),'Content-Type':'application/json'},body:JSON.stringify(body)})
  const result=await r.json()
  if(!r.ok)throw Error(typeof result.detail==='string'?result.detail:'Проверьте заполненные поля')
  return result
}
async function pdf(number,kind) {
  const r=await fetch('/api/business/requests/'+number+'/'+kind+'.pdf',{headers:authorization()})
  if(!r.ok)throw Error('Документ пока недоступен')
  const url=URL.createObjectURL(await r.blob())
  const a=document.createElement('a');a.href=url;a.download='antars-'+kind+'-'+number+'.pdf';a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
export default function Business({profile,products,onAccepted}) {
  const [data,setData]=useState(null)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [message,setMessage]=useState('')
  const [orgDraft,setOrgDraft]=useState(null)
  const [picked,setPicked]=useState('')
  const [qty,setQty]=useState(1)
  const [lines,setLines]=useState([])
  const [method,setMethod]=useState('pickup')
  const options=products.filter(p=>p.column===undefined).flatMap(p=>p.variants.length ?
    p.variants.map(v=>({id:p.id,key:v.key,label:[p.name,v.size,v.height,v.color].filter(Boolean).join(' · ')})):
    [{id:p.id,key:null,label:p.name}])
  const option=options.find(o=>o.id+':'+(o.key||'')===picked)
  async function load(){
    const next=await request()
    setData(next)
    setOrgDraft(prev=>prev && data?.organization?.version===next.organization?.version ? prev :
      Object.fromEntries(fields.map(([name])=>[name,next.organization?.details[name]??(name==='contact'?profile.name:name==='phone'?profile.phone:'')])))
  }
  async function run(action){setBusy(true);setError('');setMessage('')
    try{await action()}catch(e){setError(e.message || 'Ошибка связи')}finally{setBusy(false)}
  }
  useEffect(()=>{if(profile)run(load)},[profile?.email])
  if(!profile)return <div className="account"><section><h3>Оптовые закупки для организаций</h3>
    <p>Войдите или зарегистрируйтесь, чтобы сохранить реквизиты, запросить индивидуальные цены и получить счёт.</p>
    <a className="primary" href="#account">Войти в личный кабинет</a></section></div>
  if(!data||!orgDraft)return <p>{error||'Загрузка…'} {error&&<button onClick={()=>run(load)}>Повторить</button>}</p>
  const org=data.organization
  return <div className="account corporate">
    {error&&<p className="corporate-message" role="alert">{error}</p>}
    {message&&<p className="corporate-message" role="status">{message}</p>}
    <form key={org?.version||0} onSubmit={e=>{e.preventDefault();const values=Object.fromEntries(new FormData(e.currentTarget))
      run(async()=>{await request('/organization','PUT',{...values,version:org?.version||0});await load();setMessage('Реквизиты сохранены')})}}>
      <h3>Реквизиты организации</h3>
      <p>{org?.verified?'Реквизиты проверены менеджером':org?'Ожидает проверки менеджером':'Заполните данные организации или ИП'}</p>
      {fields.map(([name,label,max])=><label key={name}>{label}<input name={name} maxLength={max} disabled={busy}
        required={!['kpp','ogrn'].includes(name)} value={orgDraft?.[name]||''} onChange={e=>setOrgDraft(prev=>({...prev,[name]:e.target.value}))}/></label>)}
      <button className="primary" disabled={busy}>Сохранить реквизиты</button>
    </form>
    <form onSubmit={e=>{
      e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget))
      run(async()=>{await request('/requests','POST',{method,address:f.address||'',comment:f.comment,lines:lines.map(({id,key,quantity})=>({product_id:id,variant:key,quantity}))})
        setLines([]);await load();setMessage('Заявка отправлена менеджеру')})
    }}>
      <h3>Запрос коммерческого предложения</h3>
      <label>Товар и вариант<select value={picked} onChange={e=>setPicked(e.target.value)}>
        <option value="">Выберите товар</option>{options.map(o=><option key={o.id+':'+(o.key||'')} value={o.id+':'+(o.key||'')}>{o.label}</option>)}
      </select></label>
      <label>Количество, шт.<input type="number" min="1" max="10000" value={qty} onChange={e=>setQty(e.target.value)}/></label>
      <button className="text-action" type="button" disabled={!option||Number(qty)<1||Number(qty)>10000||!Number.isInteger(Number(qty))||lines.length>=50}
        onClick={()=>{setLines(prev=>[...prev.filter(l=>l.id!==option.id||l.key!==option.key),{...option,quantity:Number(qty)}]);setPicked('')}}>+ Добавить позицию</button>
      {lines.map(l=><div className="corporate-line" key={l.id+':'+l.key}><span>{l.label} · {l.quantity} шт.</span>
        <button type="button" aria-label="Убрать позицию" onClick={()=>setLines(prev=>prev.filter(v=>v!==l))}>×</button></div>)}
      <label>Получение<select value={method} onChange={e=>setMethod(e.target.value)}><option value="pickup">Самовывоз</option><option value="delivery">Доставка</option></select></label>
      {method==='delivery'&&<label>Адрес доставки<input name="address" required minLength={5} maxLength={500} defaultValue={profile.addresses?.[0]}/></label>}
      <label>Комментарий<textarea name="comment" rows={3} maxLength={1000}/></label>
      <button className="primary" disabled={busy||!org||!lines.length}>Отправить заявку</button>
    </form>
    <section className="corporate-history"><h3>Мои заявки</h3><button className="text-action" onClick={()=>run(load)} disabled={busy}>Обновить</button>
      {!data.requests.length&&<p>Заявок пока нет</p>}
      {data.requests.map(r=><details key={r.id}>
        <summary>№ {r.id} · {statuses[r.status]} {r.offer&&' · '+money(r.offer.total)}</summary>
        {r.lines.map((l,i)=><p key={i}>{[l.name,l.size,l.height,l.color].filter(Boolean).join(' · ')} · {l.quantity} шт.
          {r.offer&&' × '+money(r.offer.lines[i].price)}</p>)}
        {r.offer&&<>
          <p>Доставка {money(r.offer.delivery_fee)} · Итого <b>{money(r.offer.total)}</b></p>
          <p>Действует до {new Date(r.offer.expires*1000).toLocaleString('ru-RU')}</p>
          {r.offer.terms&&<p>{r.offer.terms}</p>}
          <button className="text-action" disabled={busy} onClick={()=>run(()=>pdf(r.id,'offer'))}>Скачать КП (PDF)</button>
        </>}
        {r.status==='offered'&&<button className="primary" disabled={busy} onClick={()=>run(async()=>{
          await request('/requests/'+r.id+'/accept','POST',{version:r.version});await load();onAccepted?.();setMessage('Предложение принято, заказ создан')
        })}>Принять предложение и заказать</button>}
        {['new','offered','expired'].includes(r.status)&&<button className="text-action" disabled={busy} onClick={()=>run(async()=>{
          await request('/requests/'+r.id+'/decline','POST',{version:r.version});await load()
        })}>Закрыть заявку</button>}
        {r.order_id&&<p><a href="#account">Заказ № {r.order_id}</a> {r.order_status!=='cancelled'&&<button className="text-action"
          disabled={busy} onClick={()=>run(()=>pdf(r.id,'invoice'))}>Скачать счёт (PDF)</button>}</p>}
        <button className="text-action" disabled={busy} onClick={()=>run(async()=>{
          await request('/requests/'+r.id+'/repeat','POST');await load();setMessage('Создана новая заявка с актуальными товарами')
        })}>Повторить заявку</button>
      </details>)}
    </section>
  </div>
}
