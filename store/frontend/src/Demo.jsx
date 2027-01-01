import React from 'react'

const examples = [
  ['Куртка рабочая «Профи»', 5990, 2, ['women-jackets','work','construction','agriculture'], ['44–46','48–50'], 'Синий с оранжевым'],
  ['Ботинки рабочие «Оптима»', 4490, 0, ['shoes','work','construction','mechanics'], ['41','42','43'], 'Чёрный'],
  ['Куртка тактическая «Тактика»', 7990, 1, ['jackets','military'], ['48–50','52–54'], 'Оливковый'],
  ['Перчатки тактические «Грип»', 1290, 0, ['accessories','military'], ['M','L'], 'Оливковый']
]

export const demos = examples.map(([name,price,audience,tags,sizes,color],column) => {
  const variants = sizes.map((size,i) => ({
    key: String(i), size, height: '', color, stock: 3 - i
  }))
  const discount = [20, 0, 0, 15][column]
  return {
    id: 'demo-' + column, column, name, sku: 'DEMO-00' + (column+1),
    price_kopecks: price * (100 - discount), discount_percent: discount,
    old_price_kopecks: discount ? price * 100 : null, audience, tags: [...tags,'featured'],
    stock: variants.reduce((n, v) => n + v.stock, 0),
    size_guide: column === 0 ? [{name:'44–46',value:'Обхват груди 88–92 см (пример)'},
      {name:'48–50',value:'Обхват груди 96–100 см (пример)'}] : [],
    photos: ['front','back'], attributes: [{name:'Сезон', value:['Зима','Демисезон','Лето','Всесезонный'][column]}], variants,
    description: 'Демонстрационная модель. Цена, размеры и остатки указаны для примера.'
  }
})

export function ProductImage({ item, index, size, ...props }) {
  if (item.column === undefined) {
    return <img {...props} src={'/api/catalog/' + item.id + '/' + item.photos[index] + '/' + size}/>
  }
  return <div role="img" aria-label={item.name} hidden={props.hidden} className={'demo-image ' + size}
    style={{ backgroundPosition: (item.column * 100 / 3) + '% ' + (index * 100) + '%' }}/>
}
