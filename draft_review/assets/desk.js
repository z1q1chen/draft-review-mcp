'use strict'

const $ = id => document.getElementById(id)
const make = (name, cls, text) => {
  const el = document.createElement(name)
  if (cls) el.className = cls
  if (text != null) el.textContent = text
  return el
}
const button = (name, cls, click) => {
  const el = make('button', cls, name)
  el.type = 'button'
  el.onclick = click
  return el
}
const labels = { approved: '已通过', rework: '已退回', pending: '待审核' }
const notes = new Map()
let cards = [], active, annotations, busy = false, toastTimer
let key = location.pathname + '/selected'
try { active = sessionStorage.getItem(key) } catch {}

function toast(message) {
  clearTimeout(toastTimer)
  $('status').textContent = message
  toastTimer = setTimeout(() => { $('status').textContent = '' }, 3200)
}

function fail(e) {
  const err = $('error')
  err.hidden = false
  err.replaceChildren(make('span', '', e.message+'　'), button('重新读取', 'border', refresh))
  err.scrollIntoView({ block: 'nearest' })
}

async function request(payload) {
  const options = payload
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }
    : {}
  const res = await fetch('api', options)
  const answer = await res.json()
  if (!res.ok) throw Error(answer.error || '请重新读取本机审核数据。')
  return answer
}

function keepNote() {
  if (active && $('note')) notes.set(active, $('note').value)
}

function lock(value) {
  busy = value
  document.querySelectorAll('#decision button, #queue button, #refresh').forEach(b => b.disabled = value)
}

async function refresh() {
  if (busy || annotations?.editing) return
  lock(true)
  try {
    const result = await request()
    keepNote()
    cards = result.cards
    $('modeLine').replaceChildren(
      make('span', result.demo ? 'tag' : '', result.demo ? '示例' : '本机审核'),
      make('span', '', result.demo ? '虚构稿件 · 服务关闭后清空' : '批注随版本保存在本机')
    )
    render()
  } catch (e) {
    fail(Error('无法读取。请确认本机审核服务仍在运行。'))
  } finally { lock(false) }
}

function select(id) {
  if (id === active || busy || annotations?.editing) return
  keepNote()
  active = id
  render()
  $('queue').querySelector('[aria-pressed=true]')?.focus({ preventScroll: true })
  $('content').scrollIntoView({ block: 'nearest' })
}

function makeQueue() {
  const queue = $('queue')
  queue.replaceChildren()
  for (const pending of [true, false]) {
    const items = cards.filter(c => (c.decision === 'pending') === pending)
    if (!items.length && !pending) continue
    const block = make('div', 'block')
    const title = make('h3', '', pending ? '待我审核' : '已处理')
    title.append(make('span', '', items.length))
    const list = make('div', 'items')
    for (const c of items) {
      const item = button('', 'item', () => select(c.revision))
      item.setAttribute('aria-pressed', String(c.revision === active))
      item.append(make('b', '', c.draft_id), make('small', '', '文案 · V'+c.version))
      if (!pending) item.append(make('em', c.decision === 'rework' ? 'bad' : '', labels[c.decision]))
      list.append(item)
    }
    block.append(title, list)
    queue.append(block)
  }
}

async function decide(card, action) {
  if (busy || annotations?.editing) return
  lock(true)
  keepNote()
  try {
    const result = await request({
      episode: card.draft_id, revision: card.revision,
      comment_version: card.comment_version, action, note: $('note')?.value.trim() || ''
    })
    cards = cards.map(c => c.revision === result.revision ? result : c)
    render()
    toast({ approve: '✓ 本版已通过', reject: '已退回，批注已随稿保存', undo: '已撤销，恢复待审核' }[action])
    $('decision').scrollIntoView({ block: 'nearest' })
  } catch(e) {
    fail(e)
  } finally { lock(false) }
}

function verdict(card) {
  const panel = $('decision')
  if (card.decision !== 'pending') {
    const ok = card.decision === 'approved'
    panel.append(make('h2', 'stamp' + (ok ? '' : ' bad'), (ok ? '✓ ' : '✕ ') + labels[card.decision]))
    panel.append(make('p', 'secondary', ok ? '已认可这一版。' : '已退回，附 '+card.comments.length+' 条批注，待作者改稿。'))
    if (card.note) panel.append(make('div', 'saved', card.note))
    if (card.undo) panel.append(button('撤销决定', 'border full', () => decide(card, 'undo')))
    const next = cards.find(c => c.decision === 'pending')
    if (next) panel.append(button('查看下一项 · '+next.draft_id, 'full', () => select(next.revision)))
    return
  }
  panel.append(make('h2', '', '整稿决定'),
    make('p', 'secondary', '保存批注后仍可继续审稿。点返工会连同批注退回本版。'))
  const label = make('label', 'read', '整稿意见（选填）')
  label.htmlFor = 'note'
  const note = make('textarea')
  note.id = 'note'
  note.rows = 3
  note.maxLength = 3000
  note.value = notes.get(active) || ''
  note.placeholder = '例如，开场直接进入故事'
  const bar = make('div', 'choices')
  bar.append(
    button('意见', 'mobileGo border', () => { note.focus(); note.scrollIntoView({block: 'center'}) }),
    button('✕ 返工', 'return', () => decide(card, 'reject')),
    button('✓ 通过', 'primary', () => decide(card, 'approve'))
  )
  panel.append(label, note, bar, make('p', 'tip', '单击即记录，提交下一版前可撤销。'))
}

function render() {
  annotations?.unmount()
  annotations = undefined
  $('error').hidden = true
  const card = cards.find(c => c.revision === active) || cards[0]
  active = card?.revision
  if (active) { try { sessionStorage.setItem(key, active) } catch {} }
  makeQueue()
  const content = $('content')
  content.replaceChildren()
  $('decision').replaceChildren()
  $('main').classList.toggle('empty', !card)
  if (!card) {
    const empty = make('div','emptyState')
    empty.append(make('h2', '', '暂无稿件'), make('p', '', '用命令行或 MCP 送审后，点刷新查看。'))
    content.append(empty)
    return
  }
  const title = make('div', 'titlerow')
  title.append(make('div', 'eyebrow', '第 '+card.version+' 版　·　'+labels[card.decision]),
    make('h1', '', card.draft_id))
  const draft = make('div', 'draft')
  content.append(title, draft)
  verdict(card)
  const sidebar = make('section')
  $('decision').append(sidebar)
  card.episode = card.draft_id
  annotations = window.DraftAnnotations.mount({
    draft, sidebar, card, text: card.text, toast,
    save: async payload => {
      if (busy || active !== card.revision) throw Error('请在当前文案上操作。')
      return request(payload)
    },
    reload: async () => (await request()).cards.find(c => c.revision === card.revision)
  })
}

$('refresh').onclick = refresh
refresh()
