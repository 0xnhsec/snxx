import type { Usage } from '@snxx/shared/gateway-events'

export { usageFromTick } from '@snxx/shared/usage-tick'

export const ZERO: Usage = { calls: 0, input: 0, output: 0, total: 0 }
