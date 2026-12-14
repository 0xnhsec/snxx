import { PassThrough } from 'stream'

import { renderSync } from '@snxx/ink'
import React from 'react'
import { describe, expect, it } from 'vitest'

import { SessionPanel } from '../components/branding.js'
import { DEFAULT_THEME } from '../theme.js'

// The panel's counts line splits everyday skills from the operator's OFFSEC pack:
// a skill counts as OFFSEC when it lives under the security category (any
// sub-path) or under one of the offensive aliases.
const render = async (skills: Record<string, string[]>, tools: Record<string, string[]>) => {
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
    React.createElement(SessionPanel, {
      info: { cwd: '/tmp', model: 'm', provider: 'p', skills, tools } as never,
      sid: 's',
      t: DEFAULT_THEME
    }),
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

describe('session panel counts', () => {
  it('counts security-category skills as OFFSEC', async () => {
    const frame = await render(
      {
        creative: ['a', 'b'],
        'software-development': ['c'],
        security: ['web-pentest'],
        'security/appsec': ['red-web']
      },
      { file: ['a', 'b', 'c'], terminal: ['d'] }
    )

    expect(frame).toContain('4 tools')
    expect(frame).toContain('3 common skills')
    expect(frame).toContain('2 OFFSEC skills')
  })

  it('counts offensive aliases as OFFSEC', async () => {
    const frame = await render({ offsec: ['a'], 'red-team': ['b'], creative: ['c'] }, {})

    expect(frame).toContain('1 common skills')
    expect(frame).toContain('2 OFFSEC skills')
  })
})
