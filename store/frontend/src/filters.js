const clean = value => String(value ?? '').trim().toLowerCase().replaceAll('ё','е')
const fields = ['size','height','color']

function seasons(item) {
  return item.attributes.filter(a => ['сезон','сезонность'].includes(clean(a.name)))
    .flatMap(a => a.value.split(/[,;/]/)).map(v => v.trim()).filter(Boolean)
}

export function choices(items, routes, matches) {
  function options(values) {
    return [...new Map(values.filter(Boolean).map(v => [clean(v),v]))]
      .sort((a,b) => a[1].localeCompare(b[1],'ru',{numeric:true}))
  }
  const variants = items.flatMap(p => p.variants)
  const jobs = [...routes].filter(([id,r]) =>
    (r.parent === 'jobs' || routes.get(r.parent)?.parent === 'jobs') &&
    items.some(p => matches(p,id))).map(([id,r]) => [id,r.label])
  return [
    ['audience','Для кого',[['1','Мужчины'],['2','Женщины'],['3','Дети'],['0','Унисекс']]],
    ...fields.map((key,i) => [key,['Размер','Рост','Цвет'][i], options(variants.map(v => v[key]))]),
    ['season','Сезон',options(items.flatMap(seasons))],
    ['job','Профессия',jobs]
  ].filter(([, ,values]) => values.length)
}

export function filterItems(items, f, matches) {
  const selected = key => f[key]?.length
  function fits(v) {
    return (!f.stock || v.stock > 0) && fields.every(k => !selected(k) || f[k].includes(clean(v[k])))
  }
  const result = []
  for (const p of items) {
    if (f.min && p.price_kopecks < Math.round(Number(f.min)*100)) continue
    if (f.max && p.price_kopecks > Math.round(Number(f.max)*100)) continue
    if (selected('season') && !seasons(p).some(s => f.season.includes(clean(s)))) continue
    if (selected('job') && !f.job.some(id => matches(p,id))) continue
    if (selected('audience') && !f.audience.includes(String(p.audience)) &&
        !(p.audience === 0 && f.audience.some(id => id === '1' || id === '2'))) continue
    if (!p.variants.length) {
      if (fits(p)) result.push(p)
    } else {
      // Filter the card only. Checkout and the full product page use the original inventory.
      const variants = p.variants.filter(fits)
      if (variants.length) result.push({...p,variants})
    }
  }
  if (f.sort === 'asc') result.sort((a,b) => a.price_kopecks-b.price_kopecks)
  if (f.sort === 'desc') result.sort((a,b) => b.price_kopecks-a.price_kopecks)
  if (f.sort === 'discount') result.sort((a,b) => b.discount_percent-a.discount_percent)
  return result
}
