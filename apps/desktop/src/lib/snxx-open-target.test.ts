import { describe, expect, it } from 'vitest'

import {
  normalizeSnxxOpenString,
  pathFromSnxxDeepLink,
  pathFromOpenDeepLink,
  resolveSnxxOpenPath
} from './snxx-open-target'

describe('normalizeSnxxOpenString', () => {
  it('accepts hash-router paths and strips a leading hash', () => {
    expect(normalizeSnxxOpenString('/index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeSnxxOpenString('#/index-network/intent/1')).toBe('/index-network/intent/1')
  })

  it('maps plugin-scoped snxx:// deep links to the same path', () => {
    expect(normalizeSnxxOpenString('snxx://index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeSnxxOpenString('snxx://index-network/intent/1?focus=true')).toBe(
      '/index-network/intent/1?focus=true'
    )
  })

  it('maps snxx://open/… deep links by stripping the open host', () => {
    expect(normalizeSnxxOpenString('snxx://open/index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeSnxxOpenString('snxx://open/settings/plugins')).toBe('/settings/plugins')
  })

  it('rejects reserved snxx kinds and unsafe paths', () => {
    expect(normalizeSnxxOpenString('snxx://blueprint/morning-brief')).toBeNull()
    expect(normalizeSnxxOpenString('snxx://plugin/install')).toBeNull()
    expect(normalizeSnxxOpenString('https://example.com/x')).toBeNull()
    expect(normalizeSnxxOpenString('/../etc/passwd')).toBeNull()
    expect(normalizeSnxxOpenString('index-network')).toBeNull()
  })
})

describe('resolveSnxxOpenPath', () => {
  it('merges structured path + params', () => {
    expect(resolveSnxxOpenPath({ path: '/index-network/intent/1', params: { focus: 'true' } })).toBe(
      '/index-network/intent/1?focus=true'
    )
  })

  it('resolves href the same as a bare string', () => {
    expect(resolveSnxxOpenPath({ href: 'snxx://index-network/intent/1' })).toBe('/index-network/intent/1')
  })
})

describe('pathFromSnxxDeepLink', () => {
  it('builds the navigate path from a plugin-scoped deep-link payload', () => {
    expect(pathFromSnxxDeepLink('index-network', 'intent/1')).toBe('/index-network/intent/1')
  })

  it('builds the navigate path from snxx://open/… payloads', () => {
    expect(pathFromOpenDeepLink('index-network/intent/1')).toBe('/index-network/intent/1')
    expect(pathFromSnxxDeepLink('open', 'agent/42')).toBe('/agent/42')
  })

  it('ignores reserved kinds', () => {
    expect(pathFromSnxxDeepLink('blueprint', 'morning-brief')).toBeNull()
    expect(pathFromSnxxDeepLink('plugin', 'install')).toBeNull()
  })
})
