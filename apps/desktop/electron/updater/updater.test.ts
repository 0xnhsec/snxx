// updater/updater.test.ts — resolution precedence + wire-shape contracts
// for the strategy layer. Pure DI: no Electron, no payload.

import { describe, expect, it } from 'vitest'

import { buildStampPayload } from '../../scripts/write-build-stamp.mjs'

import { buildManualUpdateCommand } from './checkout'

import { resolveUpdaterMechanism } from './index'

describe('build stamp → update ownership', () => {
  const provenance = { commit: 'a'.repeat(40), branch: 'main', dirty: false, source: 'ci' }

  const runtime = {
    repoDir: 'app',
    toolsDir: 'tools',
    storePython: 'tools/python/python',
    sitePackages: 'deps',
    commands: { snxx: 'bin/snxx' }
  }

  it.each([
    ['win32', 'bundled', 'app-installer'],
    ['win32', 'store', 'microsoft-store'],
    ['win32', 'light', 'external'],
    ['darwin', 'bundled', 'electron-updater'],
    ['darwin', 'light', 'electron-updater'],
    ['darwin', 'store', 'microsoft-store'],
    ['linux', 'bundled', 'external'],
    ['linux', 'light', 'external'],
    ['win32', '', 'self'],
    ['darwin', '', 'self'],
    ['linux', '', 'self']
  ] as const)('%s %s stamps still declare %s', (platform, variant, declared) => {
    const stamp: ReturnType<typeof buildStampPayload> = buildStampPayload(
      provenance,
      { SNXX_DESKTOP_VARIANT: variant, SNXX_PAYLOAD_TAG: 'v1.2.3' },
      platform,
      { runtime }
    )

    expect(stamp.updateMechanism).toBe(declared)
    expect(stamp.payload).toBe(variant === 'store' ? 'bundled' : variant || 'bootstrap')
    expect(stamp.tag).toBe('v1.2.3')
    expect(stamp.distribution).toBe('desktop-app')
    expect(stamp).not.toHaveProperty('store')
    // Standalone build: whatever the stamp declares, runtime dispatch never runs
    // an in-app updater — every shape resolves to the external strategy.
    expect(resolveUpdaterMechanism({ platform, updateMechanism: stamp.updateMechanism })).toBe('external')
  })

  it.each(['win32', 'darwin', 'linux'] as const)('unstamped %s development refuses in-app updates too', platform => {
    expect(resolveUpdaterMechanism({ platform, updateMechanism: undefined })).toBe('external')
  })
})

describe('buildManualUpdateCommand', () => {
  it('bare command on main and detached HEAD', () => {
    expect(buildManualUpdateCommand('main')).toBe('snxx update')
    expect(buildManualUpdateCommand('HEAD')).toBe('snxx update')
    expect(buildManualUpdateCommand(null)).toBe('snxx update')
  })

  it('branch-pinned for non-main checkouts', () => {
    expect(buildManualUpdateCommand('ethie/pm')).toBe('snxx update --branch ethie/pm')
  })
})
