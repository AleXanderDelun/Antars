export const services = [
  ['business', 'Корпоративным клиентам'], ['account', 'Личный кабинет'],
  ['favorites', 'Избранное'], ['cart', 'Корзина'], ['help', 'Помощь покупателям']
]

export function navigation(categories) {
  const buttons = categories.filter(c => c.banner_label).map(c => [c.key, c.banner_label])
  const people = [['men', 'Мужчины'], ['women', 'Женщины'], ['kids', 'Дети']]
  const groups = []
  const routes = new Map()
  for (const c of categories) {
    const children = categories.filter(sub => sub.parent === c.key).map(sub => [sub.key, sub.name])
    if (['shoes','accessories','ppe','work','military'].includes(c.key)) {
      children.unshift(...people.slice(0,2).map(([id,title]) => [c.key + '/' + id, title]))
    }
    routes.set(c.key, { label: c.name, children, parent:c.parent, photo:c.photo })
    for (const [id,label] of children) if (id.includes("/")) routes.set(id, { label, parent: c.key })
    if (!c.parent && !['work','military'].includes(c.key)) groups.push([c.key,c.name,children])
  }
  const sections = [['home', 'Главная'], ...groups, ...services]
  for (const [id,label] of [['home','Главная'], ...services]) routes.set(id, { label })

  function matches(item, key) {
    if (key === 'home') return true
    if (key === 'sale') return item.discount_percent > 0
    const [root, gender] = key.split('/')
    if (gender && item.audience && item.audience !== (gender === 'men' ? 1 : 2)) return false
    return item.tags.some(tag => {
      const parent = routes.get(tag)?.parent
      return root === tag || parent === root || routes.get(parent)?.parent === root
    })
  }
  return { sections, routes, groups, matches, buttons }
}
