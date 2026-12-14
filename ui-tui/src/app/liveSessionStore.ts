import { atom } from 'nanostores'

import type { LiveSessionStatus, SessionActiveItem } from '../gatewayTypes.js'

/** A live session as the tab bar needs it: identity + a status that survives both
 *  transports (the canonical `session.list` sends `running: bool`, the sidecar
 *  `session.active_list` sends `status`). */
export interface LiveSessionTab {
  current: boolean
  id: string
  status: LiveSessionStatus
  title: string
}

type LiveSessionRow = Omit<SessionActiveItem, 'status'> & {
  running?: boolean
  status?: LiveSessionStatus
}

const LIVE_STATUSES: readonly LiveSessionStatus[] = ['idle', 'starting', 'waiting', 'working']

const isLiveStatus = (value: unknown): value is LiveSessionStatus =>
  typeof value === 'string' && (LIVE_STATUSES as readonly string[]).includes(value)

export const normalizeLiveSession = (row: LiveSessionRow, currentSid: null | string): LiveSessionTab => ({
  current: row.current === true || (!!currentSid && row.id === currentSid),
  id: row.id,
  status: isLiveStatus(row.status) ? row.status : row.running ? 'working' : 'idle',
  title: (row.title || row.preview || '').trim()
})

export const normalizeLiveSessions = (
  rows: readonly LiveSessionRow[] | undefined,
  currentSid: null | string
): LiveSessionTab[] => (rows ?? []).map(row => normalizeLiveSession(row, currentSid))

const sameTab = (a: LiveSessionTab, b: LiveSessionTab) =>
  a.current === b.current && a.id === b.id && a.status === b.status && a.title === b.title

/** The live roster for the session tab bar. Kept out of `$uiState` on purpose:
 *  the 1.5s poll must not re-render every transcript consumer; only the tab bar
 *  subscribes here. */
export const $liveSessions = atom<LiveSessionTab[]>([])

export const setLiveSessions = (next: readonly LiveSessionTab[]): void => {
  const prev = $liveSessions.get()

  if (prev.length === next.length && prev.every((row, i) => sameTab(row, next[i]!))) {
    return
  }

  $liveSessions.set([...next])
}

export const clearLiveSessions = (): void => setLiveSessions([])

/** Drop one tab without waiting for the 1.5s roster poll (a failed close is
 *  re-added by the next poll, so this is an optimistic removal only). */
export const removeLiveSession = (id: string): void => {
  const prev = $liveSessions.get()

  if (prev.some(tab => tab.id === id)) {
    $liveSessions.set(prev.filter(tab => tab.id !== id))
  }
}

/** Alt+1…Alt+9 select the Nth visible live session (0-based). Returns null for
 *  every other chord so the global input handler can keep falling through. */
export const sessionTabHotkeyIndex = (
  ch: string,
  key: { ctrl: boolean; meta: boolean; shift: boolean; super: boolean }
): null | number => {
  if (!key.meta || key.ctrl || key.shift || key.super || !/^[1-9]$/.test(ch)) {
    return null
  }

  return Number(ch) - 1
}
