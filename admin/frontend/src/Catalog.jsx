import React, { useEffect, useState } from 'react'

function tree(rows, parent = null, depth = 0, prefix = '') {
  return rows.filter(c => c.parent === parent).flatMap(c => [
    {...c, depth, path: prefix + c.name},
    ...tree(rows, c.key, depth + 1, prefix + c.name + ' / ')
  ])
}

export function Sections({ rows, refresh, request, run, busy }) {
  const [parent, setParent] = useState('')
  const levels = tree(rows).filter(c => c.depth < 2 && !['work','military'].includes(c.key))
  function update(c, suffix, method, body) {
    run(async () => {
      await request('categories/' + c.key + '/' + suffix, method, body)
      await refresh()
    })
  }
  const options = rows.filter(c => parent ? c.parent === parent :  !c.parent && !['work','military'].includes(c.key))
  const buttons = rows.filter(c => c.banner_label)
  const available = tree(rows).filter(c => !c.banner_label)
  const [target, setTarget] = useState('')
  const selected = available.find(c => c.key === target) || available[0]
  function saveButton(key, label) {
    run(async () => {
      await request('categories/' + key + '/banner', 'PATCH', { label })
      await refresh()
    })
  }
  return <article>
    <h2>Кнопки на баннере</h2>
    <p>До двух кнопок. При удалении кнопки раздел остаётся в каталоге.</p>
    {buttons.map(c => <div className="section-row" key={c.key}>
      <b>{c.banner_label} → {c.name}</b>
      <button className="link" disabled={busy} onClick={() => saveButton(c.key, null)}>Удалить кнопку</button>
    </div>)}
    {buttons.length < 2 && selected && <form onSubmit={e => {
      e.preventDefault()
      saveButton(selected.key, e.currentTarget.elements.caption.value)
    }}>
      <label>Раздел<select value={selected.key} onChange={e => setTarget(e.target.value)}>
        {available.map(c => <option key={c.key} value={c.key}>{c.path}</option>)}
      </select></label>
      <label>Текст кнопки<input key={selected.key} name="caption" required maxLength={24}
        defaultValue={selected.name.slice(0,24)}/></label>
      <button disabled={busy}>Добавить кнопку</button>
    </form>}
    <h2>Категории и профессии</h2>
    <label>Уровень каталога
      <select value={parent} onChange={e => setParent(e.target.value)}>
        <option value="">Основные разделы</option>
        {levels.map(c => <option value={c.key} key={c.key}>{c.path}</option>)}
      </select>
    </label>
    <form className="new-section" onSubmit={e => {
      e.preventDefault()
      const form = e.currentTarget
      run(async () => {
        await request('categories', 'POST', { name: form.elements.title.value, parent: parent || null })
        form.reset()
        await refresh()
      })
    }}>
      <input name="title" placeholder="Название раздела" required maxLength={90}/>
      <button disabled={busy}>Добавить</button>
    </form>
    {options.map((c,i) => <div className="section-row" key={c.key}>
      {c.photo && <Thumbnail key={c.photo} path={'categories/' + c.key + '/cover'}/>}
      <b>{c.name}{!c.visible && ' · Скрыто'}</b>
      {levels.some(l => l.key === c.key) && <button className="link" onClick={() => setParent(c.key)}>Подразделы</button>}
      {[-1,1].map(move => <button key={move} className="link" disabled={busy || !options[i+move]}
        onClick={() => update(c,'display','PATCH',{move})}>{move < 0 ? '↑ Выше' : '↓ Ниже'}</button>)}
      <button className="link" disabled={busy} onClick={() => update(c,'display','PATCH',{visible:!c.visible})}>
        {c.visible ? 'Скрыть' : 'Показать'}</button>
      <label className="cover-upload">{c.photo ? 'Заменить фото' : 'Добавить фото'}
        <input type="file" disabled={busy} accept="image/jpeg,image/png,image/webp" onChange={e => {
          const file = e.target.files[0]
          e.target.value = ''
          if (file) update(c,'cover','POST',file)
        }}/>
      </label>
      {c.photo && <button className="link" disabled={busy} onClick={() => update(c,'cover','DELETE')}>Удалить фото</button>}
      <button className="link" disabled={busy} onClick={() => {
        const name = window.prompt('Новое название', c.name)
        if (name) run(async () => {
          await request('categories/' + c.key, 'PUT', { name, parent: c.parent })
          await refresh()
        })
      }}>Переименовать</button>
      {c.key.startsWith('cat-') && <button className="link" disabled={busy} onClick={() => {
        if (confirm('Удалить раздел «' + c.name + '»?')) run(async () => {
          await request('categories/' + c.key, 'DELETE')
          await refresh()
        })
      }}>Удалить</button>}
    </div>)}
  </article>
}

export function Assignment({ rows, edit }) {

  return <>
    <label>Для кого<select name="audience" defaultValue={edit.audience || 0}>
      {['Унисекс','Мужчины','Женщины','Дети'].map((name,i) => <option key={i} value={i}>{name}</option>)}
    </select></label>
    <details>
      <summary>Разделы каталога и профессии</summary>
      {tree(rows).filter(c => c.key !== "sale").map(c =>
        <label key={c.key} style={{paddingLeft:c.depth * 18}} className={c.parent ? 'child' : ''}>
          <input type="checkbox" name="tags" value={c.key} defaultChecked={edit.tags?.includes(c.key)}/>
          {c.name}
        </label>)}
    </details>
    <label><input type="checkbox" name="published" defaultChecked={edit.published}/>Показывать на витрине</label>
  </>
}

export function Thumbnail({ path }) {
  const [url,setUrl] = useState('')
  useEffect(() => {
    let active = true, src
    fetch('/api/' + path, {headers: {Authorization:'Bearer ' + sessionStorage.getItem('token')}})
      .then(r => r.ok ? r.blob() : null).then(blob => {
        if (active && blob) { src = URL.createObjectURL(blob); setUrl(src) }
      }).catch(() => {})
    return () => { active = false; if (src) URL.revokeObjectURL(src) }
  }, [path])
  return url && <img src={url} alt="Фото товара" width="72" height="72"/>
}

export function Gallery({ item, update, run, request, busy }) {
  const path = 'products/' + item.id + '/photos'
  function order(photos) {
    run(async () => update(await request(path, 'PUT', { photos, version: item.version })))
  }
  return <article>
    <h2>Фото · {item.name}</h2>
    <p>Первое фото — обложка, второе видно при наведении. Изменения сохраняются сразу.</p>
    <label>До 10 фото · JPEG, PNG или WebP · до 8 МБ и 24 Мп каждое
      <input type="file" multiple accept="image/jpeg,image/png,image/webp" disabled={busy} onChange={e => {
        const files = Array.from(e.target.files)
        e.target.value = ''
        run(async () => {
          if (files.length + item.photos.length > 10) throw Error('Максимум 10 фотографий')
          let current = item
          for (const file of files) {
            current = await request(path + '?version=' + current.version, 'POST', file)
            update(current)
          }
        })
      }}/>
    </label>
    {item.photos.map((key,i) => <div className="section-row" key={key}>
      <Thumbnail path={path + '/' + key}/>
      <b>{i ? 'Фото ' + (i+1) : 'Обложка'}</b>
      {i > 0 && <button className="link" disabled={busy} onClick={() => {
        const next = [...item.photos]
        next.splice(i,1)
        next.splice(i-1,0,key)
        order(next)
      }}>Выше</button>}
      <button className="link" disabled={busy} onClick={() => {
        if (confirm('Удалить фотографию?')) order(item.photos.filter(k => k !== key))
      }}>Удалить</button>
    </div>)}
  </article>
}
