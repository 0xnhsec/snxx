import { t } from '../../i18n/runtime.js'
import { fmtCost } from '../../lib/subagentTree.js'
import type { PanelSection } from '../../types.js'

/** Main's `/usage` session-totals panel (model, input / output / total tokens, API calls, session
 * spend, the context line, compressions), from main's `Usage` shape: the sidecar's `session.usage`
 * RPC, or a canonical owner's `session.stats` mapped through `usageFromTick`. */
export interface UsageTotals {
  calls?: null | number
  compressions?: null | number
  context_estimated?: boolean | null
  context_max?: null | number
  context_percent?: null | number
  context_used?: null | number
  cost_status?: null | string
  cost_usd?: null | number
  input?: null | number
  model?: null | string
  output?: null | number
  total?: null | number
}

export function usageTotalsSections(r: UsageTotals): PanelSection[] {
  const f = (v: null | number | undefined) => (v ?? 0).toLocaleString()

  const rows: [string, string][] = [
    [t('slashCmd.session.usage.rowModel'), r.model ?? ''],
    [t('slashCmd.session.usage.rowInputTokens'), f(r.input)],
    [t('slashCmd.session.usage.rowOutputTokens'), f(r.output)],
    [t('slashCmd.session.usage.rowTotalTokens'), f(r.total)],
    [t('slashCmd.session.usage.rowApiCalls'), f(r.calls)]
  ]

  // Session spend, same formatter as the status bar's `$` segment; `~` marks a rate-card
  // estimate, `$0.00`-before-priced stays hidden rather than claiming a cost of zero.
  const cost = typeof r.cost_usd === 'number' ? fmtCost(r.cost_usd) : ''

  if (cost) {
    rows.push([t('slashCmd.session.usage.rowCost'), `${r.cost_status === 'estimated' ? '~' : ''}${cost}`])
  }

  const sections: PanelSection[] = [{ rows }]

  if (r.context_max) {
    const mark = r.context_estimated ? '~' : ''
    sections.push({
      text: t(
        'slashCmd.session.usage.context',
        `${mark}${f(r.context_used)}`,
        f(r.context_max),
        `${mark}${r.context_percent}`
      )
    })
  }

  if (r.compressions) {
    sections.push({ text: t('slashCmd.session.usage.compressions', String(r.compressions)) })
  }

  return sections
}

/** `session.tokens_report` document (`snxx_cli/subcommands/tokens.py::tokens_document`): the complete
 * ledger — state.db session rows merged with the sessionless JSONL ledger (cron, curator, hygiene). */
export interface TokensReportRow {
  api_calls?: null | number
  cache_read_tokens?: null | number
  cache_write_tokens?: null | number
  cost_usd?: null | number
  input_tokens?: null | number
  model?: null | string
  output_tokens?: null | number
  reasoning_tokens?: null | number
  task?: null | string
  total_tokens?: null | number
}

export interface TokensReportSessionRow {
  cost_usd?: null | number
  session_id?: null | string
  title?: null | string
  tokens?: null | number
}

export interface TokensReportDocument {
  by_model?: TokensReportRow[]
  by_task?: TokensReportRow[]
  ledger?: null | { events?: null | number; totals?: null | TokensReportRow }
  scope?: null | { parents_only?: null | boolean; session_id?: null | string; since?: null | number }
  top_sessions?: TokensReportSessionRow[]
  totals?: null | (TokensReportRow & { session_count?: null | number })
}

const count = (v: null | number | undefined) => (v ?? 0).toLocaleString()
const money = (v: null | number | undefined) => fmtCost(v ?? 0) || '$0.00'

/** One panel per ledger view: totals + sessionless ledger, by model, by task, top sessions. */
export function tokensReportPanels(doc: TokensReportDocument): Array<{ sections: PanelSection[]; title: string }> {
  const panels: Array<{ sections: PanelSection[]; title: string }> = []
  const totals = doc.totals ?? {}

  const rows: [string, string][] = [
    [t('slashCmd.session.tokens.rowTotal'), count(totals.total_tokens)],
    [t('slashCmd.session.tokens.rowInput'), count(totals.input_tokens)],
    [t('slashCmd.session.tokens.rowOutput'), count(totals.output_tokens)],
    [t('slashCmd.session.tokens.rowCacheRead'), count(totals.cache_read_tokens)],
    [t('slashCmd.session.tokens.rowCacheWrite'), count(totals.cache_write_tokens)],
    [t('slashCmd.session.tokens.rowReasoning'), count(totals.reasoning_tokens)],
    [t('slashCmd.session.tokens.rowApiCalls'), count(totals.api_calls)],
    [t('slashCmd.session.tokens.rowCost'), money(totals.cost_usd)]
  ]

  if (typeof totals.session_count === 'number') {
    rows.push([t('slashCmd.session.tokens.rowSessions'), count(totals.session_count)])
  }

  const sections: PanelSection[] = [{ rows }]
  const ledger = doc.ledger

  if (ledger && (ledger.events ?? 0) > 0) {
    sections.push({
      text: t(
        'slashCmd.session.tokens.ledger',
        count(ledger.totals?.total_tokens),
        money(ledger.totals?.cost_usd),
        count(ledger.events)
      )
    })
  }

  panels.push({
    sections,
    title: t(doc.scope?.parents_only === false ? 'slashCmd.session.tokens.titleSession' : 'slashCmd.session.tokens.titleAll')
  })

  const breakdown = (list: TokensReportRow[] | undefined, name: 'model' | 'task', title: string) => {
    if (!list?.length) {
      return
    }

    panels.push({
      sections: [
        {
          rows: list.map(row => [
            String(row[name] ?? '') || t('slashCmd.session.tokens.unknown'),
            `${count(row.total_tokens)} tok · ${money(row.cost_usd)}`
          ])
        }
      ],
      title
    })
  }

  breakdown(doc.by_model, 'model', t('slashCmd.session.tokens.byModel'))
  breakdown(doc.by_task, 'task', t('slashCmd.session.tokens.byTask'))

  if (doc.top_sessions?.length) {
    panels.push({
      sections: [
        {
          rows: doc.top_sessions.map(row => [
            String(row.title ?? '').slice(0, 48) || t('slashCmd.session.tokens.untitled'),
            `${count(row.tokens)} tok · ${money(row.cost_usd)}`
          ])
        }
      ],
      title: t('slashCmd.session.tokens.topSessions')
    })
  }

  return panels
}
