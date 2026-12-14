import { describe, expect, it, vi } from 'vitest'

import { SWITCH_MODES } from '../app/slash/commands/session.js'
import { findSlashCommand } from '../app/slash/registry.js'

const context = (request = vi.fn(async () => ({ output: 'ok' }))) => {
  const sys = vi.fn()

  return {
    ctx: {
      gateway: { gw: { request } },
      guarded: <T>(fn: (r: T) => void) => (r: T) => fn(r),
      guardedErr: vi.fn(),
      sid: 'session-1',
      transcript: { sys },
      ui: { storedSid: null }
    } as never,
    request,
    sys
  }
}

describe('/switch', () => {
  it('resolves to the mode command, not the sessions picker', () => {
    expect(findSlashCommand('switch')?.name).toBe('switch')
    expect(findSlashCommand('sessions')?.name).toBe('sessions')
    expect(findSlashCommand('switch')?.name).not.toBe('sessions')
  })

  it('lists the three modes', () => {
    expect(SWITCH_MODES).toEqual(['build', 'redwolf', 'plan'])
  })

  it('prints the mode chooser for a bare command, without opening sessions', () => {
    const { ctx, request, sys } = context()

    findSlashCommand('switch')!.run('', ctx)

    expect(sys).toHaveBeenCalledWith(expect.stringContaining('Choose a mode'))
    expect(request).not.toHaveBeenCalled()
  })

  it('rejects an unknown mode with the valid choices', () => {
    const { ctx, request, sys } = context()

    findSlashCommand('switch')!.run('nope', ctx)

    expect(sys).toHaveBeenCalledWith(expect.stringContaining('Unknown mode'))
    expect(sys).toHaveBeenCalledWith(expect.stringContaining('build, redwolf, plan'))
    expect(request).not.toHaveBeenCalled()
  })

  it('forwards a valid mode to the gateway and shows its reply', async () => {
    const { ctx, request, sys } = context()

    await findSlashCommand('switch')!.run('redwolf', ctx)

    expect(request).toHaveBeenCalledWith('slash.exec', {
      command: 'switch redwolf',
      session_id: 'session-1'
    })
    expect(sys).toHaveBeenCalledWith('ok')
  })

  it('/opsec forwards to the gateway without touching the sessions picker', async () => {
    const { ctx, request } = context()

    await findSlashCommand('opsec')!.run('validate', ctx)

    expect(findSlashCommand('opsec')?.name).toBe('opsec')
    expect(request).toHaveBeenCalledWith('slash.exec', {
      command: 'opsec validate',
      session_id: 'session-1'
    })
  })
})
