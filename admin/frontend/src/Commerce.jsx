import React,{useEffect,useState} from 'react'
import {kopecks} from './PriceFields'

const rubles = n=>n==null?'':(n/100).toFixed(2)
const date = n=>n==null?'':new Date(n*1000).toISOString().slice(0,10)
const amount=(form,key)=>form.get(key)===''?null:kopecks(form.get(key))

function Coupon({item,request,run,busy,refresh}) {
  const [code,setCode]=useState(item?.code || '')
  return <form className="commerce-form" onSubmit={e=>{
    e.preventDefault()
    const f=new FormData(e.currentTarget)
    run(async()=>{
      await request('commerce/promos/'+code.trim(),'PUT',{
        percent:Number(f.get('percent')),minimum:amount(f,'minimum') || 0,
        enabled:f.has('enabled'),expires:f.get('expires')?Math.floor(Date.parse(f.get('expires')+'T23:59:59Z')/1000):null
      })
      await refresh()
      if(!item)setCode('')
    })
  }}>
    <label>Промокод<input name="code" value={code} readOnly={!!item} onChange={e=>setCode(e.target.value.toUpperCase())}
      required pattern="[A-Z0-9_\-]{1,32}" maxLength={32}/></label>
    <div className="commerce-row">
      <label>Скидка, %<input type="number" name="percent" min="1" max="99" defaultValue={item?.percent || 10} required/></label>
      <label>Минимум заказа, ₽<input name="minimum" inputMode="decimal" pattern="[0-9]{1,10}([.,][0-9]{1,2})?" defaultValue={rubles(item?.minimum ?? 0)} required/></label>
      <label>Действует по (UTC)<input type="date" name="expires" defaultValue={date(item?.expires)}/></label>
    </div>
    <label><input type="checkbox" name="enabled" defaultChecked={item?.enabled ?? true}/>Активен</label>
    <button disabled={busy}>{item?'Сохранить промокод':'Создать промокод'}</button>
  </form>
}

export default function Commerce({request,run,busy}) {
  const [data,setData]=useState(null)
  const [revision,setRevision]=useState(0)
  async function refresh() {setData(await request('commerce'));setRevision(r=>r+1)}
  useEffect(()=>{run(refresh)},[])
  if(!data)return <article><h2>Доставка и промокоды</h2><button disabled={busy} onClick={()=>run(refresh)}>Загрузить настройки</button></article>
  const d=data.delivery
  return <article className="commerce">
    <h2>Доставка и самовывоз</h2>
    <form className="commerce-form" key={'delivery-'+revision} onSubmit={e=>{
      e.preventDefault()
      const f=new FormData(e.currentTarget)
      run(async()=>{
        await request('commerce/delivery','PUT',{
          pickup_enabled:f.has('pickup_enabled'),delivery_enabled:f.has('delivery_enabled'),
          delivery_fee:amount(f,'delivery_fee'),free_from:amount(f,'free_from'),
          pickup_details:f.get('pickup_details'),delivery_details:f.get('delivery_details')
        })
        await refresh()
      })
    }}>
      <label><input type="checkbox" name="pickup_enabled" defaultChecked={d.pickup_enabled}/>Самовывоз доступен</label>
      <label>Адрес и условия самовывоза<textarea name="pickup_details" maxLength={500} defaultValue={d.pickup_details}/></label>
      <label><input type="checkbox" name="delivery_enabled" defaultChecked={d.delivery_enabled}/>Доставка доступна</label>
      <div className="commerce-row">
        <label>Стоимость доставки, ₽<input name="delivery_fee" inputMode="decimal" pattern="[0-9]{1,10}([.,][0-9]{1,2})?" placeholder="По согласованию" defaultValue={rubles(d.delivery_fee)}/></label>
        <label>Бесплатно при заказе от, ₽<input name="free_from" inputMode="decimal" pattern="[0-9]{1,10}([.,][0-9]{1,2})?" placeholder="Без порога" defaultValue={rubles(d.free_from)}/></label>
      </div>
      <p>Порог считается после всех скидок. Пустая стоимость означает согласование с менеджером, пустой порог отключает бесплатную доставку от суммы.</p>
      <label>Условия доставки<textarea name="delivery_details" maxLength={500} defaultValue={d.delivery_details}/></label>
      <button disabled={busy}>Сохранить доставку</button>
    </form>
    <h2>Промокоды</h2>
    <p>Промокод действует на стоимость товаров после скидок. Отключите код, чтобы прекратить его действие.</p>
    <Coupon key={'new-'+revision} request={request} run={run} busy={busy} refresh={refresh}/>
    {data.promos.map(item=><Coupon key={item.code+'-'+revision} item={item} request={request} run={run} busy={busy} refresh={refresh}/>)}
  </article>
}
