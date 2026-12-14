import { describe, expect, it } from 'vitest'

import { logo, LOGO_WIDTH } from '../banner.js'
import { DARK_THEME } from '../theme.js'

// The banner is the operator's first read of the console: one word (SNXX), one color.
// A product suffix ("AGENT") made it 80 columns wide and fought the layout tiers.
describe('banner wordmark', () => {
  it('renders the SNXX wordmark alone, without a product suffix', () => {
    const text = logo(DARK_THEME.color)
      .map(([, glyphs]) => glyphs)
      .join('\n')

    // The SNXX block wordmark, one word: no product suffix.
    expect(text).toContain('██████  ███▄    █ ▒██   ██▒▒██   ██▒')
    expect(text).not.toContain('AGENT')
    expect(LOGO_WIDTH).toBeLessThan(40)
  })

  it('paints every row in the theme logo color (crimson by default)', () => {
    const lines = logo(DARK_THEME.color)

    expect(lines.every(([color]) => color === DARK_THEME.color.logo)).toBe(true)
    expect(DARK_THEME.color.logo).toBe(DARK_THEME.color.primary)
  })

  it('lets a skin override the wordmark color', () => {
    const skinned = { ...DARK_THEME.color, logo: '#FF3B30' }

    expect(logo(skinned)[0]?.[0]).toBe('#FF3B30')
  })
})
