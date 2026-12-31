export const banners = [['work', 'Рабочая одежда'], ['military', 'Военная одежда']]
export const services = [
  ['business', 'Корпоративным клиентам'], ['account', 'Личный кабинет'],
  ['favorites', 'Избранное'], ['cart', 'Корзина'], ['help', 'Помощь покупателям']
]

export function navigation(categories) {
  const groups = categories.filter(c => !c.parent && !banners.some(([id]) => id === c.key))
    .map(c => [c.key, c.name, categories.filter(sub => sub.parent === c.key).map(sub => [sub.key, sub.name])])
  const sections = [['home', 'Главная'], ...groups, ...services]
  const routes = new Map()
  for (const [id, label, children = []] of [...sections, ...banners]) {
    routes.set(id, { label, children })
    for (const [key, title] of children) routes.set(key, { label: title, parent: id })
  }
  const matches = (item, key) => key === 'sale' ? item.discount_percent > 0 : key === 'home' ||
    item.tags.some(tag => key === tag || routes.get(tag)?.parent === key)
  return { sections, routes, groups, matches }
}
