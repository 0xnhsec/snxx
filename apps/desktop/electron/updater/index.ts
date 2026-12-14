// updater/index.ts — the desktop update strategy surface.
//
// Standalone build: Snxx never pulls updates from git or GitHub, so every
// install shape resolves to 'external' (the package-owner strategy) and the
// app runs no in-app check or apply that would reach the network. The per-shape
// mechanisms below remain as the vocabulary the build stamp still emits.
//
// Every install shape updates through a different owner:
//   app-installer   out-of-store MSIX on win32 — the OS App Installer owns
//                   the apply (the .appinstaller feed registered at install).
//   microsoft-store StoreContext checks and requests the package update.
//   external        Steward-owned deployments with no in-app updater.
//   windows-handoff git checkout on win32 — detached updater binary or the
//                   repo hand-off script owns the swap.
//   posix-handoff   git checkout on macOS/Linux — the repo posix hand-off
//                   script owns the swap.
//   manual          checkout with no staged updater — the user runs
//                   `snxx update` themselves.
//
// The build stamp declares the owner. Runtime dispatch needs no payload probe
// or Store inference; the strategy reports its mechanism to the renderer.

import type { InstallStamp } from '../install-stamp'

import type { ChannelRetirementStatus } from './channel-strategy'

export type UpdaterMechanism =
  'app-installer' | 'electron-updater' | 'external' | 'microsoft-store' | 'windows-handoff' | 'posix-handoff' | 'manual'

/** The facts the mechanism dispatch keys on. Pure data — injectable for tests. */
export interface MechanismFacts {
  platform: NodeJS.Platform
  source?: InstallStamp['source']
  updateMechanism: InstallStamp['updateMechanism'] | undefined
}

/**
 * The stamp names the artifact owner. A missing payload must never turn a
 * packaged app into a checkout, and Light needs no payload to update itself.
 *
 * Standalone build: the answer is always 'external' — see the file header.
 */
export function resolveUpdaterMechanism(facts: MechanismFacts): UpdaterMechanism {
  void facts

  return 'external'
}

/** The status shape main.ts already sends over `snxx:updates:check`. */
export interface UpdaterStatusWire {
  supported: boolean
  mechanism?: UpdaterMechanism
  updateAvailable?: boolean
  branch?: string
  currentBranch?: string
  reason?: string
  message?: string
  advice?: string
  error?: string
  behind?: number | null
  currentSha?: string
  currentVersion?: string
  channel?: string
  /** source_check can persist a channel; runtimes older than the selector cannot. */
  channelSelectable?: boolean
  retirement?: ChannelRetirementStatus
  latestTag?: string | null
  targetSha?: string
  commits?: { sha: string; summary: string; author: string; at: number }[]
  dirty?: boolean
  snxxRoot?: string
  fetchedAt?: number
}

/** The result shape main.ts already sends over `snxx:updates:apply`. */
export interface UpdaterApplyResultWire {
  ok: boolean
  mechanism?: UpdaterMechanism
  error?: string
  message?: string
  manual?: boolean
  bundled?: boolean
  command?: string
  snxxRoot?: string
  handedOff?: boolean
  updater?: string
  [key: string]: unknown
}

export interface UpdaterStrategy {
  readonly mechanism: UpdaterMechanism
  check(opts?: { force?: boolean }): Promise<UpdaterStatusWire>
  apply(): Promise<UpdaterApplyResultWire>
}
