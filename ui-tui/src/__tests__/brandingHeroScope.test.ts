import { PassThrough } from 'stream'

import { renderSync } from '@snxx/ink'
import React from 'react'
import { describe, expect, it } from 'vitest'

import { SessionPanel } from '../components/branding.js'
import { DEFAULT_THEME } from '../theme.js'

// The session panel's hero art is the product's own look. The LOCAL `snxx --tui`
// console drops it (the launcher says so through SNXX_TUI_HERO_ART) and keeps the
// panel to model id, working directory and inventory; every other surface — the
// desktop app, the dashboard — keeps the hero.

const info = {
  branch: 'main',
  cwd: '/home/nhsec/snxx',
  desktop_protocol: 'snxx-gateway-v1',
  lazy: true,
  model: 'deepseek-flash',
  provider: 'deepseek',
  release_date: '2026.9.24',
  skills: {},
  source: 'tui',
  tools: {},
  version: '0.18.0'
}

const render = async (): Promise<string> => {
  const stdout = new PassThrough()
  const stdin = new PassThrough()
  const stderr = new PassThrough()
  Object.assign(stdout, { columns: 120, isTTY: false, rows: 40 })
  Object.assign(stdin, { isTTY: false })
  Object.assign(stderr, { isTTY: false })
  let captured = ''
  stdout.on('data', chunk => {
    captured += chunk.toString()
  })

  const instance = renderSync(
    React.createElement(SessionPanel, { info: info as never, sid: 'local-abc', t: DEFAULT_THEME }),
    {
      patchConsole: false,
      stderr: stderr as unknown as NodeJS.WriteStream,
      stdin: stdin as unknown as NodeJS.ReadStream,
      stdout: stdout as unknown as NodeJS.WriteStream
    }
  )

  try {
    await new Promise(resolve => setTimeout(resolve, 30))

    // eslint-disable-next-line no-control-regex
    return captured.replace(/\u001b\[[0-9;?]*[A-Za-z]/g, '')
  } finally {
    instance.unmount()
    instance.cleanup()
  }
}

describe('session panel hero art', () => {
  it('keeps the hero art on the product default', async () => {
    delete process.env.SNXX_TUI_HERO_ART

    const frame = await render()

    expect(frame).toContain('●')
    expect(frame).toContain('deepseek-flash')
    expect(frame).toContain('/home/nhsec/snxx')
  })

  it('drops the hero art for the local snxx --tui console, keeping model and path', async () => {
    process.env.SNXX_TUI_HERO_ART = '0'

    try {
      const frame = await render()

      expect(frame).not.toContain('●')
      expect(frame).toContain('deepseek-flash')
      expect(frame).toContain('/home/nhsec/snxx')
    } finally {
      delete process.env.SNXX_TUI_HERO_ART
    }
  })
})
