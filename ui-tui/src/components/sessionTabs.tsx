import { useStore } from '@nanostores/react'
import { Box, NoSelect, Text } from '@snxx/ink'
import { useCallback, useEffect, useState } from 'react'

import type { AppLayoutActions } from '../app/interfaces.js'
import { $liveSessions, type LiveSessionTab, removeLiveSession } from '../app/liveSessionStore.js'
import { $overlayState, hasPromptOpen, patchOverlayState } from '../app/overlayStore.js'
import { $uiState } from '../app/uiStore.js'
import type { LiveSessionStatus } from '../gatewayTypes.js'
import type { Translations } from '../i18n/types.js'
import { useT } from '../i18n/useT.js'
import type { Theme } from '../theme.js'

const MIN_TITLE = 8
const MAX_TITLE = 18

/** How many tabs fit before the `+N` overflow button takes over. One tab is
 *  always shown so the active session never disappears. */
export const sessionTabBudget = (cols: number): number =>
  Math.max(1, Math.min(5, Math.floor((cols - 30) / 20)))

export const sessionTabTitle = (title: string, fallback: string, max = MAX_TITLE): string => {
  const text = title.trim() || fallback
  const limit = Math.max(MIN_TITLE, max)

  return text.length > limit ? `${text.slice(0, limit - 1)}…` : text
}

/** The current session's status is driven by the live turn state, not the 1.5s
 *  poll: a turn that just started must read `running` immediately, and an
 *  approval prompt must read `waiting` before the next poll lands. */
export const sessionTabStatus = (
  tab: Pick<LiveSessionTab, 'current' | 'status'>,
  current: { busy: boolean; waiting: boolean }
): LiveSessionStatus => {
  if (!tab.current) {
    return tab.status
  }

  if (current.waiting) {
    return 'waiting'
  }

  if (current.busy) {
    return 'working'
  }

  return tab.status === 'starting' ? 'starting' : 'idle'
}

/** Keep the active session visible when the roster is longer than the budget:
 *  the last slot becomes the current tab, and `hidden` counts the rest. */
export const visibleSessionTabs = (
  tabs: readonly LiveSessionTab[],
  currentSid: null | string,
  budget: number
): { hidden: number; tabs: LiveSessionTab[] } => {
  const limit = Math.max(1, budget)

  if (tabs.length <= limit) {
    return { hidden: 0, tabs: [...tabs] }
  }

  const currentIndex = tabs.findIndex(tab => tab.current || (!!currentSid && tab.id === currentSid))
  const visible = tabs.slice(0, limit)

  if (currentIndex >= limit) {
    visible[visible.length - 1] = tabs[currentIndex]!
  }

  return { hidden: tabs.length - visible.length, tabs: visible }
}

const statusMeta = (status: LiveSessionStatus, t: Theme, labels: Translations) => {
  switch (status) {
    case 'working':
      return { color: t.color.ok, glyph: '●', label: labels.tabs.running }

    case 'waiting':
      return { color: t.color.warn, glyph: '◐', label: labels.tabs.waiting }

    case 'starting':
      return { color: t.color.muted, glyph: '◌', label: labels.tabs.starting }

    default:
      return { color: t.color.muted, glyph: '○', label: labels.tabs.idle }
  }
}

type TabClick = { stopImmediatePropagation?: () => void }

export interface SessionTabsViewProps {
  actions: Pick<AppLayoutActions, 'activateLiveSession' | 'interruptTurn' | 'newLiveSession'>
  busy: boolean
  closingId?: null | string
  cols: number
  currentSid: null | string
  currentTitle: string
  labels: Translations
  onClose: (id: string) => void
  tabs: readonly LiveSessionTab[]
  theme: Theme
  waiting: boolean
}

/** Pure view: the hook wrapper below feeds it `$uiState` / `$liveSessions`.
 *  Exported so tests can assert the rendered bar without mounting Ink. */
export function SessionTabsView({
  actions,
  busy,
  closingId = null,
  cols,
  currentSid,
  currentTitle,
  labels,
  onClose,
  tabs,
  theme,
  waiting
}: SessionTabsViewProps) {
  const rows = tabs
    .filter(tab => Boolean(tab.id) && tab.id !== closingId)
    .map(tab => ({ ...tab, current: currentSid ? tab.id === currentSid : tab.current }))

  // The roster poll can lag a freshly created session for one tick. Synthesize
  // the current tab so the bar never blanks out mid-switch. A tab being closed
  // is excluded: its replacement is already on the way.
  if (currentSid && currentSid !== closingId && !rows.some(tab => tab.id === currentSid)) {
    rows.unshift({
      current: true,
      id: currentSid,
      status: busy ? 'working' : 'idle',
      title: currentTitle
    })
  }

  if (!rows.length) {
    return null
  }

  const current = rows.find(tab => tab.current) ?? rows[0]!

  if (!current) {
    return null
  }

  const currentStatus = sessionTabStatus(current, { busy, waiting })
  const currentMeta = statusMeta(currentStatus, theme, labels)
  const { hidden, tabs: visible } = visibleSessionTabs(rows, currentSid, sessionTabBudget(cols))
  const showNew = cols >= 52
  const showStatus = cols >= 20
  const showStatusLabel = cols >= 58
  const showStop = currentStatus === 'working' && cols >= 34
  const titleMax = cols < 40 ? 12 : MAX_TITLE

  const activate = (id: string) => (event: TabClick) => {
    event.stopImmediatePropagation?.()

    if (!waiting && id !== currentSid) {
      actions.activateLiveSession(id)
    }
  }

  const openSwitcher = (event: TabClick) => {
    event.stopImmediatePropagation?.()

    if (!waiting) {
      patchOverlayState({ sessions: true })
    }
  }

  const startNew = (event: TabClick) => {
    event.stopImmediatePropagation?.()

    if (!waiting) {
      actions.newLiveSession()
    }
  }

  const stop = (event: TabClick) => {
    event.stopImmediatePropagation?.()

    if (!waiting) {
      actions.interruptTurn()
    }
  }

  const close = (id: string) => (event: TabClick) => {
    event.stopImmediatePropagation?.()

    if (!waiting) {
      onClose(id)
    }
  }

  const showClose = rows.length > 1

  return (
    <NoSelect flexDirection="row" flexShrink={0} height={1} paddingX={1}>
      {visible.map(tab => {
        const active = tab.id === currentSid || (!currentSid && tab.current)
        const status = sessionTabStatus(tab, { busy, waiting })
        const meta = statusMeta(status, theme, labels)
        // Close only an unused/idle tab; a running turn gets stopped first.
        const canClose = showClose && (status === 'idle' || status === 'starting')

        const title = sessionTabTitle(
          tab.title,
          active ? currentTitle || labels.tabs.untitled : labels.tabs.untitled,
          canClose ? titleMax - 2 : titleMax
        )

        return (
          <Box
            backgroundColor={active ? theme.color.completionCurrentBg : undefined}
            key={tab.id}
            marginRight={1}
            onClick={activate(tab.id)}
          >
            <Text
              backgroundColor={active ? theme.color.completionCurrentBg : undefined}
              bold={active}
              color={active ? theme.color.label : theme.color.muted}
            >
              {meta.glyph} {title}
            </Text>
            {canClose && (
              <Box onClick={close(tab.id)}>
                <Text color={theme.color.muted}> ×</Text>
              </Box>
            )}
          </Box>
        )
      })}

      {hidden > 0 && (
        <Box marginRight={1} onClick={openSwitcher}>
          <Text color={theme.color.muted}>{labels.tabs.more(hidden)}</Text>
        </Box>
      )}

      {showNew && (
        <Box marginRight={1} onClick={startNew}>
          <Text color={theme.color.muted}>+ {labels.tabs.new}</Text>
        </Box>
      )}

      <Box flexGrow={1} />

      {showStatus && (
        <Text color={currentMeta.color}>
          {currentMeta.glyph}
          {showStatusLabel ? ` ${currentMeta.label}` : ''}
        </Text>
      )}

      {showStop && (
        <Box marginLeft={1} onClick={stop}>
          <Text color={theme.color.error}>■ {labels.tabs.stop}</Text>
        </Box>
      )}
    </NoSelect>
  )
}

export interface SessionTabsProps {
  actions: Pick<
    AppLayoutActions,
    'activateLiveSession' | 'closeLiveSession' | 'interruptTurn' | 'newLiveSession'
  >
  cols: number
}

export function SessionTabs({ actions, cols }: SessionTabsProps) {
  const ui = useStore($uiState)
  const overlay = useStore($overlayState)
  const tabs = useStore($liveSessions)
  const labels = useT()
  const [closingId, setClosingId] = useState<null | string>(null)

  // Keep the closing tab hidden until the view actually moves to its
  // replacement (or a new session lands). A failed close restores it below.
  useEffect(() => {
    if (closingId && ui.sid !== closingId) {
      setClosingId(null)
    }
  }, [closingId, ui.sid])

  const closeTab = useCallback(
    (id: string) => {
      if (closingId) {
        return
      }

      setClosingId(id)

      void (async () => {
        try {
          const result = await actions.closeLiveSession(id)
          const closed = Boolean(result?.closed ?? result?.ok)

          if (!closed) {
            setClosingId(null)

            return
          }

          removeLiveSession(id)

          if (id !== ui.sid) {
            setClosingId(null)

            return
          }

          const next = $liveSessions.get().find(tab => tab.id !== id)

          if (next) {
            actions.activateLiveSession(next.id)
          } else {
            actions.newLiveSession()
          }
        } catch {
          // `closeLiveSession` already surfaced the error through sys().
          setClosingId(null)
        }
      })()
    },
    [actions, closingId, ui.sid]
  )

  return (
    <SessionTabsView
      actions={actions}
      busy={ui.busy}
      closingId={closingId}
      cols={cols}
      currentSid={ui.sid}
      currentTitle={ui.sessionTitle}
      labels={labels}
      onClose={closeTab}
      tabs={tabs}
      theme={ui.theme}
      waiting={hasPromptOpen(overlay)}
    />
  )
}
