export const sections = [
  ['home', 'Главная'],
  ['featured', 'Новинки и популярное'],
  ['men', 'Мужская одежда', [
    ['jackets', 'Куртки и жилеты'], ['pants', 'Брюки и джинсы'],
    ['shirts', 'Футболки и рубашки'], ['sweatshirts', 'Толстовки'],
    ['overalls', 'Комбинезоны']
  ]],
  ['women', 'Женская одежда'],
  ['kids', 'Детская одежда'],
  ['shoes', 'Обувь'],
  ['accessories', 'Аксессуары'],
  ['ppe', 'Средства индивидуальной защиты', [
    ['visibility', 'Сигнальная одежда'], ['fire', 'Огнестойкая одежда'],
    ['safety-shoes', 'Защитная обувь']
  ]],
  ['jobs', 'Подбор по профессии', [
    ['construction', 'Строительство'], ['agriculture', 'Сельское хозяйство'],
    ['mechanics', 'Автомеханики'], ['electricians', 'Электрики'], ['medicine', 'Медицина']
  ]],
  ['sale', 'Акции'],
  ['business', 'Корпоративным клиентам'],
  ['account', 'Личный кабинет'],
  ['cart', 'Корзина'],
  ['help', 'Помощь покупателям']
]

export const banners = [['work', 'Рабочая одежда'], ['military', 'Военная одежда']]
export const routes = new Map()
for (const [id, label, children = []] of [...sections, ...banners]) {
  routes.set(id, { label, children })
  for (const [key, title] of children) routes.set(key, { label: title, parent: id })
}

export const products = [
  { id: 0, audience: 2, name: 'Куртка рабочая «Профи»', price: 5990,
    tags: ['women', 'work', 'construction', 'agriculture', 'featured'] },
  { id: 1, audience: 0, name: 'Ботинки рабочие «Оптима»', price: 4490,
    tags: ['shoes', 'work', 'construction', 'mechanics', 'featured'] },
  { id: 2, audience: 1, name: 'Куртка тактическая «Тактика»', price: 7990,
    tags: ['jackets', 'military', 'featured'] },
  { id: 3, audience: 0, name: 'Перчатки тактические «Грип»', price: 1290,
    tags: ['accessories', 'military', 'featured'] },
]

export function matches(item, key) {
  return key === 'home' || item.tags.some(tag => key === tag || routes.get(tag).parent === key)
}
