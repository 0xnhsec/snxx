import { beforeEach, describe, expect, it, vi } from 'vitest'

import { sessionCommands } from '../app/slash/commands/session.js'
import type { TokensReportDocument } from '../app/slash/usagePanel.js'
import { t } from '../i18n/runtime.js'

const tokensCommand = sessionCommands.find(cmd => cmd.name === 'tokens')!

const guarded =
  <T>(fn: (r: T) => void) =>
  (r: null | T) => {
    if (r) {
      fn(r)
    }
  }

/** The owner's `session.tokens_report` document (`snxx_cli/subcommands/tokens.py::tokens_document`). */
const report = (overrides: Partial<TokensReportDocument> = {}): TokensReportDocument => ({
  by_model: [
    { cost_usd: 1.2, model: 'reads-model', total_tokens: 900, input_tokens: 700, output_tokens: 200 },
    { cost_usd: 0.1, model: 'writer-model', total_tokens: 334, input_tokens: 300, output_tokens: 34 }
  ],
  by_task: [{ cost_usd: 0.25, task: 'curator', total_tokens: 120 }],
  ledger: { events: 2, totals: { cost_usd: 0.05, total_tokens: 40 } },
  scope: { parents_only: true, session_id: null, since: null },
  top_sessions: [{ cost_usd: 1.3, session_id: 's1', title: 'weekly-digest', tokens: 1234 }],
  totals: {
    api_calls: 11,
    cache_read_tokens: 20,
    cache_write_tokens: 10,
    cost_usd: 1.3,
    input_tokens: 1000,
    output_tokens: 234,
    reasoning_tokens: 0,
    session_count: 3,
    total_tokens: 1234
  },
  ...overrides
})

/** Build a ctx whose rpc routes by method name to a supplied map of results. */
const buildCtx = (results: Record<string, unknown>, sid: null | string = 'sid-1') => {
  const sys = vi.fn()
  const panel = vi.fn()

  const rpc = vi.fn((method: string, _params: unknown) => Promise.resolve(results[method]))

  const ctx = {
    gateway: { rpc },
    guarded,
    guardedErr: vi.fn(),
    sid,
    stale: () => false,
    transcript: { page: vi.fn(), panel, sys }
  }

  const run = async (arg: string) => {
    tokensCommand.run(arg, ctx as any, 'tokens')

    if (rpc.mock.results[0]) {
      await rpc.mock.results[0].value
      await Promise.resolve()
      await Promise.resolve()
    }
  }

  return { ctx, panel, run, rpc, sys }
}

const printed = (sys: ReturnType<typeof vi.fn>) => sys.mock.calls.map(c => c[0]).join('\n')

const rowsOf = (panel: ReturnType<typeof vi.fn>, title: string) =>
  panel.mock.calls.find(c => c[0] === title)?.[1]?.[0]?.rows as [string, string][] | undefined

describe('/tokens slash command', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('asks for the whole ledger by default and renders every breakdown panel', async () => {
    const { panel, run, rpc } = buildCtx({ 'session.tokens_report': report() })

    await run('')

    expect(rpc).toHaveBeenCalledWith('session.tokens_report', {
      scope: 'all',
      session_id: 'sid-1',
      top: 10
    })

    const titles = panel.mock.calls.map(c => c[0])
    expect(titles).toEqual([
      t('slashCmd.session.tokens.titleAll'),
      t('slashCmd.session.tokens.byModel'),
      t('slashCmd.session.tokens.byTask'),
      t('slashCmd.session.tokens.topSessions')
    ])

    const totals = rowsOf(panel, t('slashCmd.session.tokens.titleAll'))
    expect(totals).toContainEqual([t('slashCmd.session.tokens.rowTotal'), '1,234'])
    expect(totals).toContainEqual([t('slashCmd.session.tokens.rowCost'), '$1.30'])
    expect(totals).toContainEqual([t('slashCmd.session.tokens.rowSessions'), '3'])

    const byModel = rowsOf(panel, t('slashCmd.session.tokens.byModel'))
    expect(byModel).toContainEqual(['reads-model', '900 tok · $1.20'])
    expect(byModel).toContainEqual(['writer-model', '334 tok · $0.10'])

    expect(rowsOf(panel, t('slashCmd.session.tokens.byTask'))).toContainEqual(['curator', '120 tok · $0.25'])
    expect(rowsOf(panel, t('slashCmd.session.tokens.topSessions'))).toContainEqual([
      'weekly-digest',
      '1,234 tok · $1.30'
    ])
  })

  it('names the sessionless ledger line when the fallback ledger recorded events', async () => {
    const { panel, run } = buildCtx({ 'session.tokens_report': report() })

    await run('')

    const sections = panel.mock.calls.find(c => c[0] === t('slashCmd.session.tokens.titleAll'))?.[1] as
      | { text?: string }[]
      | undefined

    const body = (sections ?? []).map(s => s.text ?? '').join('\n')
    expect(body).toContain('Sessionless ledger')
    expect(body).toContain('40 tok')
    expect(body).toContain('2 calls')
  })

  it('`session` narrows to this session and the title claims it', async () => {
    const { panel, run, rpc } = buildCtx({
      'session.tokens_report': report({ scope: { parents_only: false, session_id: 'sid-1', since: null } })
    })

    await run('session')

    expect(rpc).toHaveBeenCalledWith('session.tokens_report', {
      scope: 'session',
      session_id: 'sid-1',
      top: 10
    })
    expect(panel.mock.calls[0]?.[0]).toBe(t('slashCmd.session.tokens.titleSession'))
  })

  it('--days/--top translate to a `since` cutoff and the top-N hint', async () => {
    const before = Math.floor(Date.now() / 1000) - 7 * 86400
    const { run, rpc } = buildCtx({ 'session.tokens_report': report() })

    await run('--days 7 --top 5')
    const after = Math.floor(Date.now() / 1000) - 7 * 86400

    const params = rpc.mock.calls[0]?.[1] as { since: number; top: number }
    expect(params.top).toBe(5)
    expect(params.since).toBeGreaterThanOrEqual(before)
    expect(params.since).toBeLessThanOrEqual(after)
  })

  it('rejects an unknown token or non-positive count with the usage line, without calling the gateway', async () => {
    for (const arg of ['--days x', '--top 0', 'nonsense']) {
      const { run, rpc, sys } = buildCtx({ 'session.tokens_report': report() })

      await run(arg)

      expect(printed(sys)).toContain(t('slashCmd.session.tokens.usage'))
      expect(rpc).not.toHaveBeenCalled()
    }
  })

  it('answers "no ledger yet" for a report with no totals and for a session-less ctx', async () => {
    const empty = buildCtx({ 'session.tokens_report': { ledger: {}, scope: {} } })
    await empty.run('')
    expect(printed(empty.sys)).toContain(t('slashCmd.session.tokens.noReport'))
    expect(empty.panel).not.toHaveBeenCalled()

    const noSession = buildCtx({ 'session.tokens_report': report() }, null)
    await noSession.run('')
    expect(printed(noSession.sys)).toContain(t('slashCmd.session.tokens.noReport'))
    expect(noSession.rpc).not.toHaveBeenCalled()
  })
})
