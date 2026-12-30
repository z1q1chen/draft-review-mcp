/*
 * Inline draft review. Coordinates follow Python's half-open Unicode code point
 * offsets, not UTF-16, so the same quote is safe to use in MCP and the browser.
 */
;(() => {
  'use strict'
  const node = (tag, cls, label) => {
    const el = document.createElement(tag)
    if (cls) el.className = cls
    if (label != null) el.textContent = label
    return el
  }
  const button = (label, cls, handler) => {
    const el = node('button', cls, label)
    el.type = 'button'
    el.onclick = handler
    return el
  }
  const length = text => Array.from(text).length
  const para = c => '第 ' + c.paragraph +
    (c.end_paragraph && c.end_paragraph !== c.paragraph ? '–' + c.end_paragraph : '') + ' 段'
  const markIcon = '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.9" aria-hidden="true"><path d="M6 18H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2h-7l-6 4Z"/><path d="M12 7v7m-3.5-3.5h7"/></svg>'

  function mount({draft, sidebar, text, card, save, toast = () => {}, reload}) {
    const editable = card.decision === 'pending' && !card.unavailable
    const controller = new AbortController()
    const listen = (el, type, fn, capture = false) =>
      el.addEventListener(type, fn, {capture, signal:controller.signal})
    const doc = node('div', 'da-doc')
    const tools = node('div','da-tools')
    const jump = button('', 'da-jump', () => {
      const first = sidebar.querySelector('.da-selected .da-link') || sidebar.querySelector('.da-link')
      if (first) focusComment(first)
    })
    const heading = node('span', 'da-help', editable ? '选中文字松手就能写意见，点气泡选整段' : '已审版本 · 批注只读')
    tools.append(heading, jump)
    draft.classList.add('da-draft')
    draft.replaceChildren(tools, doc)
    sidebar.classList.add('da-side')
    sidebar.setAttribute('aria-label','逐段批注')
    let selected = '', dialog = null, pending = false, positionFrame, touchTimer
    let comments = card.comments || []
    let version = card.comment_version || 0
    const chars = Array.from(text)
    const lines = []
    let offset = 0
    for (const line of text.split('\n')) {
      const start = offset, end = offset + length(line)
      offset = end + 1
      if (!line.trim()) continue
      const index = lines.length
      const row = node('div','da-line')
      const p = node('p', index === 0 && line.length < 112 ? 'lead' : '')
      if (index && start === lines[index - 1].end + 1) row.classList.add('da-adjacent')
      p.dataset.line = String(index)
      row.append(p)
      lines.push({start, end, p, row})
      if (editable) {
        const whole = button('', 'da-whole', () => compose(anchor(start,end)))
        whole.title = '批注第 ' + (index+1) + ' 段'
        whole.setAttribute('aria-label', whole.title)
        whole.innerHTML = markIcon
        row.append(whole)
      }
      doc.append(row)
    }
    function anchor(lo, hi) {
      const value = chars.slice(lo,hi).join('')
      if (!value.trim()) return null
      const start = lo + length(value) - length(value.trimStart())
      const end = hi - length(value) + length(value.trimEnd())
      const index = point => lines.findIndex(r => r.start <= point && point < r.end) + 1
      return {start, end, quote:chars.slice(start,end).join(''),
        paragraph:index(start), end_paragraph:index(end-1)}
    }

    // Count UTF-16 fragments within the actual paragraph, then convert to code
    // points. Never search by string: the same words may occur more than once.
    function coordinate(container, position) {
      if (!doc.contains(container)) return null
      if (container === doc) return lines[position]?.start ?? lines.at(-1)?.end
      const el = container.nodeType === Node.TEXT_NODE ? container.parentElement : container
      const row = el.closest('.da-line')
      if (!row) return null
      const p = row.firstElementChild, line = lines[Number(p.dataset.line)]
      if (!p.contains(container)) return container === row && position === 0 ? line.start : line.end
      const prefix = document.createRange()
      prefix.selectNodeContents(p)
      prefix.setEnd(container,position)
      return line.start + length(prefix.toString())
    }
    function readSelection() {
      const sel = window.getSelection()
      if (!sel || sel.isCollapsed || !sel.rangeCount) return null
      const range = sel.getRangeAt(0)
      const start = coordinate(range.startContainer, range.startOffset)
      const end = coordinate(range.endContainer, range.endOffset)
      if (start == null || end == null || start >= end) return null
      const target = anchor(start, end)
      return target && {target, range}
    }
    function dismiss() {
      clearTimeout(touchTimer)
      if (readSelection()) window.getSelection()?.removeAllRanges()
    }
    if (editable) {
      let pointerInside = false, touch = false, fingerDown = false
      function openSelection() {
        if (dialog || pending || document.querySelector('dialog[open]')) return
        const result = readSelection()
        if (result) compose(result.target)
      }
      function settled() {
        clearTimeout(touchTimer)
        if (positionFrame) cancelAnimationFrame(positionFrame)
        if (touch) {
          // Touch selection handles may settle after the finger leaves the display.
          touchTimer = setTimeout(() => {if (!pointerInside && !fingerDown) openSelection()}, 360)
        } else {
          positionFrame = requestAnimationFrame(openSelection)
        }
      }
      listen(document,'pointerdown',e => {
        clearTimeout(touchTimer)
        if (positionFrame) cancelAnimationFrame(positionFrame)
        pointerInside = e.isPrimary && e.button === 0 && !dialog && doc.contains(e.target)
        touch = pointerInside && e.pointerType === 'touch'
      },true)
      function release(e) {
        if (!pointerInside || !e.isPrimary) return
        pointerInside = false
        if (e.type !== 'pointercancel' || touch) settled()
      }
      // A long press can issue pointercancel before the user's finger is up.
      listen(document,'touchstart',e => {
        fingerDown = e.touches.length > 0
        clearTimeout(touchTimer)
      },true)
      function lifted(e) {
        fingerDown = e.touches.length > 0
        if (!fingerDown && touch && !dialog && !pointerInside) settled()
      }
      listen(document,'touchend',lifted,true)
      listen(document,'touchcancel',lifted,true)
      listen(document,'pointerup',release,true)
      listen(document,'pointercancel',release,true)
      listen(document,'selectionchange',() => {
        if (touch && !fingerDown && !dialog && !pointerInside && readSelection()) settled()
      })
      listen(document,'keyup',e => {
        if (e.key === 'Shift' && !dialog && !pointerInside) settled()
      })
      listen(document,'keydown',e => {
        if (dialog || e.isComposing) return
        if (e.key === 'Escape') dismiss()
        if ((e.metaKey || e.ctrlKey) && e.altKey && e.code === 'KeyM' && readSelection()) {
          e.preventDefault()
          openSelection()
        }
      })
    }

    function applyFocus(id) {
      selected = id
      doc.querySelectorAll('.da-mark').forEach(m => {
        m.classList.toggle('da-active',m.dataset.ids.split(' ').includes(id))
      })
      sidebar.querySelectorAll('.da-row').forEach(item =>
        item.classList.toggle('da-selected',item.dataset.id === id))
    }
    function locate(id) {
      applyFocus(id)
      const first = doc.querySelector('.da-active')
      if (first) {
        first.scrollIntoView({block:'center'})
        first.focus({preventScroll:true})
      }
    }
    function focusComment(link) {
      link.scrollIntoView({block:innerWidth <= 760 ? 'center' : 'nearest'})
      link.focus({preventScroll:true})
    }
    function showComment(ids) {
      if (readSelection()) return
      applyFocus(ids[(ids.indexOf(selected) + 1) % ids.length])
      const link = sidebar.querySelector('.da-selected .da-link')
      if (link) focusComment(link)
    }
    function highlight() {
      for (const {p,start,end} of lines) {
        p.replaceChildren()
        const covers = comments.filter(c => c.start < end && c.end > start)
        // Split at every boundary so intersecting comments remain addressable.
        const edges = new Set([start,end])
        for (const c of covers) {edges.add(Math.max(start,c.start)); edges.add(Math.min(end,c.end))}
        const positions = [...edges].sort((a,b) => a-b)
        for (let j=0; j<positions.length-1; j++) {
          const lo = positions[j], hi = positions[j+1]
          const content = chars.slice(lo,hi).join('')
          const ids = covers.filter(c => c.start < hi && c.end > lo).map(c => c.id)
          if (!ids.length) {p.append(document.createTextNode(content));continue}
          const mark = node('mark','da-mark',content)
          mark.dataset.ids = ids.join(' ')
          mark.setAttribute('role', 'button')
          mark.tabIndex = 0
          mark.title = ids.length === 1 ? '查看这条批注' : '查看此处的 ' + ids.length + ' 条批注'
          mark.onclick = () => showComment(ids)
          mark.onkeydown = event => {
            if (event.key === 'Enter' || event.key === ' ') {event.preventDefault();showComment(ids)}
          }
          p.append(mark)
        }
      }
    }

    function renderNotes() {
      sidebar.replaceChildren()
      jump.hidden = !comments.length
      jump.textContent = '查看 ' + comments.length + ' 条批注'
      tools.hidden = !editable && !comments.length
      if (!comments.length) return
      const title = node('h3','da-title','批注')
      title.append(node('span','da-count',String(comments.length)))
      const items = node('div','da-items')
      sidebar.append(title, items)
      for (const c of [...comments].sort((a,b) => a.start-b.start || a.end-b.end)) {
        const row = node('article','da-row')
        row.dataset.id = c.id
        const link = button('', 'da-link', () => locate(c.id))
        const meta = node('span','da-meta',para(c) + (c.author === 'mcp' ? ' · MCP' : ''))
        meta.append(node('span','da-go','定位原文'))
        link.append(meta, node('span','da-excerpt',c.quote), node('span','da-opinion',c.note))
        row.append(link)
        if (editable && c.author !== 'mcp') {
          const controls = node('div','da-controls')
          const edit = button('修改', 'da-change', () => compose(c,true))
          const remove = button('删除','da-drop',() => {
            controls.replaceChildren(node('span','da-sure','删除此批注？'),cancel,confirm)
            cancel.focus({preventScroll:true})
          })
          const reset = () => {
            controls.replaceChildren(edit,remove)
            remove.focus({preventScroll:true})
          }
          const cancel = button('取消', 'da-cancel', reset)
          const confirm = button('确认删除','da-drop', async () => {
            cancel.disabled = true; confirm.disabled = true
            try {
              await post({action:'comment_delete',comment_id:c.id})
              repaint('')
              toast('批注已删除')
            } catch (e) {
              controls.querySelector('.da-failure')?.remove()
              controls.append(errorBox(e))
            } finally {cancel.disabled = false;confirm.disabled = false}
          })
          controls.onkeydown = e => {
            if (e.key === 'Escape' && controls.contains(confirm) && !pending) reset()
          }
          controls.append(edit,remove)
          row.append(controls)
        }
        items.append(row)
      }
    }
    function repaint(id) {
      highlight()
      renderNotes()
      applyFocus(id)
      const item = sidebar.querySelector('.da-selected')
      if (item) item.parentNode.scrollTop = item.offsetTop - item.parentNode.offsetTop
    }
    function sync(next) {
      if (!next || !Array.isArray(next.comments)) throw Error('请重新打开当前审核页。')
      comments = card.comments = next.comments
      version = card.comment_version = next.comment_version
    }
    async function post(change) {
      if (pending) throw Error('正在保存，请稍候。')
      pending = true
      try {
        sync(await save({episode:card.episode,step:card.step,revision:card.revision,comment_version:version,...change}))
      } finally {pending = false}
    }
    function errorBox(error) {
      const box = node('div','da-failure')
      box.setAttribute('role','alert')
      box.textContent = /network|fetch|load failed/i.test(error.message) ? '未能保存。请确认审核台已打开。' : error.message
      if (reload) box.append(button('重新读取', 'da-reload', async event => {
        event.target.disabled = true
        try {
          const next = await reload()
          if (!next || next.decision !== 'pending') throw Error('这版已经处理，请取消后刷新。')
          sync(next)
          repaint('')
          box.remove()
          toast('已读取最新批注')
        } catch (e) {
          box.textContent = e.message
        }
      }))
      return box
    }
    function compose(target, editing=false) {
      if (!editable || !target || pending || dialog) return
      dismiss()
      const d = dialog = node('dialog','da-dialog')
      d.setAttribute('aria-label',editing ? '修改批注' : '怎么改？')
      const heading = node('h2','',editing ? '修改批注' : '怎么改？')
      heading.append(node('small','',para(target)))
      const quote = node('blockquote','da-quote',target.quote)
      const field = node('textarea','da-field')
      field.rows = 4
      field.maxLength = 3000
      field.setAttribute('aria-label','批注意见')
      field.placeholder = '直接写修改意见'
      field.value = editing ? target.note : ''
      field.autofocus = true
      const bar = node('div','da-bottom')
      const cancel = button('取消','da-cancel border',() => d.close())
      const commit = button(editing ? '保存修改' : '保存批注','da-save primary',perform)
      const warning = node('div','da-warning')
      field.oninput = () => warning.replaceChildren()
      const shortcut = /Mac/i.test(navigator.platform) ? '⌘ + Enter' : 'Ctrl + Enter'
      bar.append(node('small','',shortcut),cancel,commit)
      d.append(heading,quote,field,warning,bar)
      d.addEventListener('cancel',e => {if (pending) e.preventDefault()})
      d.onclose = () => {if (dialog === d) dialog = null;d.remove()}
      field.onkeydown = e => {
        if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && !e.isComposing) {
          e.preventDefault();perform()
        }
      }
      async function perform() {
        if (pending) return
        const note = field.value.trim()
        warning.replaceChildren()
        if (!note) {
          const err = node('p','da-failure','请写下批注意见。')
          err.setAttribute('role','alert')
          warning.append(err)
          field.focus()
          return
        }
        cancel.disabled = commit.disabled = true
        field.readOnly = true
        try {
          const oldIds = new Set(comments.map(c => c.id))
          await post(editing ? {action:'comment_edit',comment_id:target.id,note} :
            {action:'comment_add',start:target.start,end:target.end,quote:target.quote,note})
          const id = editing ? target.id : comments.find(c => !oldIds.has(c.id))?.id
          d.close()
          repaint(id)
          toast(editing ? '批注已更新' : '批注已保存，整稿仍待审')
        } catch (error) {
          warning.append(errorBox(error))
        } finally {
          field.readOnly = false
          cancel.disabled = commit.disabled = false
        }
      }
      document.body.append(d)
      d.showModal()
      field.focus()
    }
    repaint('')
    return {
      get editing(){return Boolean(dialog || pending)},
      unmount() {
        controller.abort()
        if (positionFrame) cancelAnimationFrame(positionFrame)
        clearTimeout(touchTimer)
        if (dialog) {dialog.close();dialog.remove();dialog=null}
      }
    }
  }
  window.DraftAnnotations = {mount}
})()
