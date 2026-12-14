import { PassThrough } from 'stream'

import { renderSync } from '@snxx/ink'
import { stripAnsi } from '@snxx/shared/ansi'
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  type LiveSessionTab,
  normalizeLiveSessions,
  sessionTabHotkeyIndex
} from '../app/liveSessionStore.js'
import {
  sessionTabBudget,
  sessionTabStatus,
  SessionTabsView,
  sessionTabTitle,
  visibleSessionTabs
} from '../components/sessionTabs.js'
import { messages } from '../i18n/runtime.js'
import { DEFAULT_THEME } from '../theme.js'

type ReactNodeLike = React.ReactNode

const textContent = (node: ReactNodeLike): string => {
  if (node === null || node === undefined || typeof node === 'boolean') {
    return ''
  }

  if (typeof node === 'string' || typeof node === 'number') {
    return String(node)
  }

  if (Array.isArray(node)) {
    return node.map(textContent).join('')
  }

  if (React.isValidElement(node)) {
    return textContent(node.props.children)
  }

  return ''
}

const findClickableWithText = (node: ReactNodeLike, needle: string): React.ReactElement | null => {
  if (node === null || node === undefined || typeof node === 'boolean') {
    return null
  }

  if (Array.isArray(node)) {
    for (const child of node) {
      const found = findClickableWithText(child, needle)

      if (found) {
        return found
      }
    }

    return null
  }

  if (!React.isValidElement(node)) {
    return null
  }

  // Search children first so a nested close button wins over the tab's outer
  // click target.
  const deeper = findClickableWithText(node.props.children, needle)

  if (deeper) {
    return deeper
  }

  return typeof node.props.onClick === 'function' && textContent(node).includes(needle) ? node : null
}

const collectClickables = (node: ReactNodeLike): React.ReactElement[] => {
  if (node === null || node === undefined || typeof node === 'boolean') {
    return []
  }

  if (Array.isArray(node)) {
    return node.flatMap(collectClickables)
  }

  if (!React.isValidElement(node)) {
    return []
  }

  const self = typeof node.props.onClick === 'function' ? [node] : []

  return [...self, ...collectClickables(node.props.children)]
}

const tab = (id: string, status: LiveSessionTab['status'], patch: Partial<LiveSessionTab> = {}): LiveSessionTab => ({
  current: false,
  id,
  status,
  title: id.toUpperCase(),
  ...patch
})

describe('live session roster normalization', () => {
  it('maps the canonical running flag and the sidecar status to the same tab status', () => {
    const rows = normalizeLiveSessions(
      [
        { id: 'canonical-live', running: true, title: 'Build parser' },
        { id: 'sidecar-idle', status: 'idle', title: 'Recon' },
        { id: 'sidecar-waiting', status: 'waiting', preview: 'Approve this' }
      ] as never,
      'canonical-live'
    )

    expect(rows).toEqual([
      { current: true, id: 'canonical-live', status: 'working', title: 'Build parser' },
      { current: false, id: 'sidecar-idle', status: 'idle', title: 'Recon' },
      { current: false, id: 'sidecar-waiting', status: 'waiting', title: 'Approve this' }
    ])
  })

  it('falls back to the preview when the title is empty', () => {
    const [row] = normalizeLiveSessions([{ id: 'a', preview: '  Recon notes  ', status: 'idle' }] as never, null)

    expect(row?.title).toBe('Recon notes')
  })
})

describe('session tab status', () => {
  it('lets the live turn state override a stale poll for the current tab', () => {
    expect(sessionTabStatus({ current: true, status: 'idle' }, { busy: true, waiting: false })).toBe('working')
    expect(sessionTabStatus({ current: true, status: 'working' }, { busy: true, waiting: true })).toBe('waiting')
    expect(sessionTabStatus({ current: true, status: 'working' }, { busy: false, waiting: false })).toBe('idle')
    expect(sessionTabStatus({ current: true, status: 'starting' }, { busy: false, waiting: false })).toBe('starting')
  })

  it('never rewrites a background session from the active turn state', () => {
    expect(sessionTabStatus({ current: false, status: 'idle' }, { busy: true, waiting: true })).toBe('idle')
    expect(sessionTabStatus({ current: false, status: 'working' }, { busy: false, waiting: false })).toBe('working')
  })
})

describe('session tab overflow and labels', () => {
  const tabs = [
    tab('a', 'idle'),
    tab('b', 'working'),
    tab('c', 'idle'),
    tab('d', 'waiting'),
    tab('e', 'idle', { current: true })
  ]

  it('keeps the current tab visible when it falls outside the budget', () => {
    const visible = visibleSessionTabs(tabs, 'e', 3)

    expect(visible.tabs.map(row => row.id)).toEqual(['a', 'b', 'e'])
    expect(visible.hidden).toBe(2)
  })

  it('does not displace anything when the current tab is already visible', () => {
    const visible = visibleSessionTabs(tabs, 'a', 3)

    expect(visible.tabs.map(row => row.id)).toEqual(['a', 'b', 'c'])
    expect(visible.hidden).toBe(2)
  })

  it('bounds the tab budget and truncates long titles', () => {
    expect(sessionTabBudget(20)).toBe(1)
    expect(sessionTabBudget(80)).toBe(2)
    expect(sessionTabBudget(120)).toBe(4)
    expect(sessionTabBudget(160)).toBe(5)
    expect(sessionTabTitle('Build the websocket orchestrator panel', 'untitled')).toBe('Build the websock…')
    expect(sessionTabTitle('  ', 'untitled')).toBe('untitled')
  })

  it('reserves Alt+1…9 and ignores other modifier chords', () => {
    expect(sessionTabHotkeyIndex('3', { ctrl: false, meta: true, shift: false, super: false })).toBe(2)
    expect(sessionTabHotkeyIndex('0', { ctrl: false, meta: true, shift: false, super: false })).toBeNull()
    expect(sessionTabHotkeyIndex('3', { ctrl: true, meta: true, shift: false, super: false })).toBeNull()
    expect(sessionTabHotkeyIndex('3', { ctrl: false, meta: false, shift: false, super: false })).toBeNull()
  })
})

describe('SessionTabsView', () => {
  const labels = messages()

  const actions = {
    activateLiveSession: vi.fn(),
    interruptTurn: vi.fn(),
    newLiveSession: vi.fn()
  }

  const onClose = vi.fn()

  beforeEach(() => {
    vi.clearAllMocks()
  })

  const view = (busy: boolean) =>
    SessionTabsView({
      actions,
      busy,
      cols: 100,
      currentSid: 'a',
      currentTitle: 'Build parser',
      labels,
      onClose,
      tabs: [
        tab('a', 'idle', { current: true, title: 'Build parser' }),
        tab('b', 'working', { title: 'Recon' })
      ],
      theme: DEFAULT_THEME,
      waiting: false
    })

  it('shows the active title, the live status, and a stop affordance', () => {
    const text = textContent(view(true))

    expect(text).toContain('● Build parser')
    expect(text).toContain('● Recon')
    expect(text).toContain('running')
    expect(text).toContain('■ stop')
  })

  it('shows idle without a stop affordance when the turn is over', () => {
    const text = textContent(view(false))

    expect(text).toContain('○ Build parser')
    expect(text).toContain('idle')
    expect(text).not.toContain('■ stop')
  })

  it('offers close only on idle tabs, never on a running one', () => {
    const element = view(false)
    const closes = collectClickables(element).filter(node => textContent(node).trim() === '×')

    // Build parser is idle (closable); Recon is working (not closable).
    expect(closes).toHaveLength(1)
  })

  it('closes an idle tab without switching to it', () => {
    const element = SessionTabsView({
      actions,
      busy: false,
      cols: 100,
      currentSid: 'a',
      currentTitle: 'Build parser',
      labels,
      onClose,
      tabs: [tab('a', 'idle', { current: true, title: 'Build parser' }), tab('b', 'idle', { title: 'Recon' })],
      theme: DEFAULT_THEME,
      waiting: false
    })

    const closes = collectClickables(element).filter(node => textContent(node).trim() === '×')

    closes[1]?.props.onClick({ stopImmediatePropagation: () => {} })

    expect(onClose).toHaveBeenCalledWith('b')
    expect(actions.activateLiveSession).not.toHaveBeenCalled()
  })

  it('does not render a close button for a single tab', () => {
    const element = SessionTabsView({
      actions,
      busy: false,
      cols: 100,
      currentSid: 'a',
      currentTitle: 'Build parser',
      labels,
      onClose,
      tabs: [tab('a', 'idle', { current: true, title: 'Build parser' })],
      theme: DEFAULT_THEME,
      waiting: false
    })

    expect(collectClickables(element).filter(node => textContent(node).trim() === '×')).toHaveLength(0)
  })

  it('shows waiting and hides stop while a prompt owns the turn', () => {
    const text = textContent(
      SessionTabsView({
        actions,
        busy: true,
        cols: 100,
        currentSid: 'a',
        currentTitle: 'Build parser',
        labels,
        onClose,
        tabs: [tab('a', 'idle', { current: true, title: 'Build parser' })],
        theme: DEFAULT_THEME,
        waiting: true
      })
    )

    expect(text).toContain('◐ waiting')
    expect(text).not.toContain('■ stop')
  })

  it('blocks tab switching while a prompt owns the keyboard', () => {
    const element = SessionTabsView({
      actions,
      busy: true,
      cols: 100,
      currentSid: 'a',
      currentTitle: 'Build parser',
      labels,
      onClose,
      tabs: [tab('a', 'idle', { current: true, title: 'Build parser' }), tab('b', 'idle', { title: 'Recon' })],
      theme: DEFAULT_THEME,
      waiting: true
    })

    findClickableWithText(element, 'Recon')?.props.onClick({ stopImmediatePropagation: () => {} })

    expect(actions.activateLiveSession).not.toHaveBeenCalled()
  })

  it('renders nothing before a session exists', () => {
    expect(
      SessionTabsView({
        actions,
        busy: false,
        cols: 100,
        currentSid: null,
        currentTitle: '',
        labels,
        onClose,
        tabs: [],
        theme: DEFAULT_THEME,
        waiting: false
      })
    ).toBeNull()
  })

  it('mounts through Ink as a live row', () => {
    const stdout = new PassThrough()
    const stdin = new PassThrough()
    const stderr = new PassThrough()

    Object.assign(stdout, { columns: 100, isTTY: false, rows: 20 })
    Object.assign(stdin, { isTTY: false })
    Object.assign(stderr, { isTTY: false })

    let output = ''

    stdout.on('data', chunk => {
      output += chunk.toString()
    })

    const instance = renderSync(view(true), {
      patchConsole: false,
      stderr: stderr as NodeJS.WriteStream,
      stdin: stdin as NodeJS.ReadStream,
      stdout: stdout as NodeJS.WriteStream
    })

    instance.unmount()
    instance.cleanup()

    const text = stripAnsi(output)

    expect(text).toContain('Build parser')
    expect(text).toContain('running')
    expect(text).toContain('stop')
  })

  it('routes a tab click to the session activation action', () => {
    const target = findClickableWithText(view(false), 'Recon')

    target?.props.onClick({ stopImmediatePropagation: () => {} })

    expect(actions.activateLiveSession).toHaveBeenCalledWith('b')
  })

  it('routes the stop click through the interrupt action', () => {
    const stop = findClickableWithText(view(true), 'stop')

    stop?.props.onClick({ stopImmediatePropagation: () => {} })

    expect(actions.interruptTurn).toHaveBeenCalledOnce()
  })
})
