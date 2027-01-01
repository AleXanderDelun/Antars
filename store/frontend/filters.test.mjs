import test from 'node:test'
import assert from 'node:assert/strict'
import {filterItems,choices} from './src/filters.js'
import {navigation} from './src/catalog.js'

const {routes,matches} = navigation([{key:'jobs',name:'Профессии'},{key:'builder',parent:'jobs',name:'Строитель'}])
const jacket = {price_kopecks:99999, old_price_kopecks:150000, audience:0, tags:['builder'],
  attributes:[{name:' СЕЗОН ',value:'Зима, Демисезон'}],variants:[
    {size:'M',color:'Синий',height:'180',stock:1},{size:'L',color:'Чёрный',height:'170',stock:0}]}
const plain = {...jacket,variants:[],stock:2,audience:3,price_kopecks:50000}
const run = f => filterItems([jacket,plain],f,matches)
test('Один вариант должен удовлетворять всем условиям',() => {
  assert.equal(run({size:['m'],color:['черный']}).length,0)
  assert.equal(run({color:['черный'],stock:true}).length,0)
  assert.equal(run({size:['m','l'],height:['180'],stock:true})[0].variants.length,1)
  assert.equal(jacket.variants.length,2)
  assert.equal(run({stock:true}).length,2)
})
test('Цена после скидки с точностью до копейки и сортировка',() => {
  assert.equal(run({min:'999.99',max:'999.99'}).length,1)
  assert.equal(run({max:'0'}).length,0)
  assert.equal(run({sort:'asc'})[0],plain)
})
test('Сезон, профессия, унисекс и дети',() => {
  assert.equal(run({season:['демисезон'],job:['builder'],audience:['2']}).length,1)
  assert.deepEqual(run({audience:['3']}),[plain])
  assert.equal(run({season:['лето']}).length,0)
  assert.equal(choices([jacket],routes,matches).find(([key])=>key==='job')[2][0][1],'Строитель')
})
