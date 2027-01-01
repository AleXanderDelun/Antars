import React,{useEffect,useState} from 'react'
import {kopecks} from './PriceFields'

const fields=[
 ['name','Наименование',160],['inn','ИНН',12],['kpp','КПП (если есть)',9],['ogrn','ОГРН / ОГРНИП (если есть)',15],
 ['address','Юридический адрес',500],['bank','Банк',160],['bik','БИК',9],['account','Расчётный счёт',20],
 ['correspondent','Корреспондентский счёт',20],['tax_note','Налоговые условия для счёта',160]
]
const status={new:'Новая',offered:'Предложение отправлено',expired:'Срок истёк',accepted:'Принято',declined:'Закрыта'}
const rubles=n=>(n/100).toFixed(2)
async function pdf(id,kind){
  const r=await fetch('/api/business/requests/'+id+'/'+kind+'.pdf',{headers:{Authorization:'Bearer '+sessionStorage.getItem('token')}})
  if(!r.ok)throw Error('Документ пока недоступен')
  const url=URL.createObjectURL(await r.blob())
  const a=document.createElement('a');a.href=url;a.download='antars-'+kind+'-'+id+'.pdf';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
export default function Business({request,run,busy,currency}){
  const [data,setData]=useState(null)
  const [tab,setTab]=useState('requests')
  const [filter,setFilter]=useState('')
  const money=n=>currency.format(n/100)
  async function load(){setData(await request('business'))}
  useEffect(()=>{run(load)},[])
  if(!data)return <article><h2>Корпоративные клиенты</h2><button disabled={busy} onClick={()=>run(load)}>Загрузить</button></article>
  return <article className="business-admin">
    <h1>Корпоративные клиенты</h1>
    <section>
      {[['requests','Заявки'],['orgs','Организации'],['seller','Реквизиты продавца']].map(([key,title])=>
        <button key={key} className={tab===key?'':'link'} disabled={busy} onClick={()=>setTab(key)}>{title}</button>)}
      <button className="link" disabled={busy} onClick={()=>run(load)}>Обновить</button>
    </section>
    {tab==='seller'&&<form className="commerce-form" onSubmit={e=>{
      e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget))
      run(async()=>{await request('business/seller','PUT',f);await load()})
    }}>
      <h2>Реквизиты продавца для КП и счетов</h2>
      <p>Укажите фактические данные организации и расчётного счёта. Предложения сохраняют эти реквизиты на момент выставления.</p>
      <div className="commerce-row">{fields.map(([name,title,max])=><label key={name}>{title}<input name={name}
        required={!['kpp','ogrn'].includes(name)} maxLength={max} defaultValue={data.seller?.[name]||''}/></label>)}</div>
      <button disabled={busy}>Сохранить реквизиты продавца</button>
      {data.seller&&<p role="status">Реквизиты сохранены</p>}
    </form>}
    {tab==='orgs'&&<>
      <h2>Организации покупателей</h2>
      {!data.organizations.length&&<p>Организаций пока нет</p>}
      {data.organizations.map(o=><details key={o.customer_id}>
        <summary>{o.details.name} · ИНН {o.details.inn} · {o.verified?'Проверена':'Ожидает проверки'}</summary>
        <p>Адрес {o.details.address}<br/>КПП {o.details.kpp||'—'} · ОГРН {o.details.ogrn||'—'}</p>
        <p>{o.details.contact} · {o.details.phone}</p>
        <button disabled={busy} onClick={()=>run(async()=>{
          await request('business/organizations/'+o.customer_id,'PATCH',{version:o.version,verified:!o.verified});await load()
        })}>{o.verified?'Снять подтверждение':'Подтвердить реквизиты'}</button>
      </details>)}
    </>}
    {tab==='requests'&&<>
      {!data.seller&&<p>Заполните реквизиты продавца перед подготовкой предложения.</p>}
      <label>Статус заявки<select value={filter} onChange={e=>setFilter(e.target.value)}>
        <option value="">Все заявки</option>{Object.entries(status).map(([k,v])=><option key={k} value={k}>{v}</option>)}
      </select></label>
      {!data.requests.filter(r=>!filter||r.status===filter).length&&<p>Заявок нет</p>}
      {data.requests.filter(r=>!filter||r.status===filter).map(r=><details key={r.id}>
        <summary>№ {r.id} · {r.organization.name} · {status[r.status]} {r.offer&&' · '+money(r.offer.total)}</summary>
        <p>ИНН {r.organization.inn} · {r.organization.email} · {r.organization.phone}</p>
        <p>{r.method==='pickup'?'Самовывоз':r.address} {r.comment&&' · '+r.comment}</p>
        <form className="commerce-form" key={r.version} onSubmit={e=>{
          e.preventDefault();const f=new FormData(e.currentTarget)
          run(async()=>{await request('business/requests/'+r.id+'/offer','PUT',{
            version:r.version,prices:r.lines.map((_,i)=>kopecks(f.get('price-'+i))),
            delivery_fee:r.method==='pickup'?0:kopecks(f.get('delivery_fee')),
            valid_days:Number(f.get('valid_days')),terms:f.get('terms')
          });await load()})
        }}>
          {r.lines.map((l,i)=><div className="business-price" key={i}>
            <p><b>{l.name}</b> {l.sku} · {[l.size,l.height,l.color].filter(Boolean).join(' / ')} · {l.quantity} шт.<br/>
              Розничная цена при заявке {money(l.retail_price)}</p>
            <label>Цена за шт., ₽<input name={'price-'+i} defaultValue={rubles(r.offer?.lines[i].price??l.retail_price)}
              readOnly={['accepted','declined'].includes(r.status)} required inputMode="decimal" pattern="[0-9]{1,10}([.,][0-9]{1,2})?"/></label>
          </div>)}
          {!['accepted','declined'].includes(r.status)&&<>
            {r.method==='delivery'&&<label>Согласованная доставка, ₽<input name="delivery_fee" required defaultValue={rubles(r.offer?.delivery_fee??0)}
              pattern="[0-9]{1,10}([.,][0-9]{1,2})?" inputMode="decimal"/></label>}
            <label>Срок действия, дней<input name="valid_days" type="number" defaultValue={14} min="1" max="90" required/></label>
            <label>Условия предложения<textarea name="terms" maxLength={1000} defaultValue={r.offer?.terms||''}/></label>
            <button disabled={busy||!data.seller}>Выставить предложение</button>
          </>}
        </form>
        {r.offer&&<><p>Доставка {money(r.offer.delivery_fee)} · Итого {money(r.offer.total)}</p>
          <button className="link" disabled={busy} onClick={()=>run(()=>pdf(r.id,'offer'))}>Скачать КП</button></>}
        {r.order_id&&<p>Заказ № {r.order_id} {r.order_status!=='cancelled'&&<button className="link" disabled={busy}
          onClick={()=>run(()=>pdf(r.id,'invoice'))}>Скачать счёт</button>}</p>}
        {['new','offered','expired'].includes(r.status)&&<button className="link" disabled={busy} onClick={()=>run(async()=>{
          await request('business/requests/'+r.id+'/decline','POST',{version:r.version});await load()
        })}>Закрыть заявку</button>}
      </details>)}
    </>}
  </article>
}
