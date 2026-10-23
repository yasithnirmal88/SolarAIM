import { describe, expect, it } from 'vitest'
import { pwaOptions } from '../../pwa.ts'

describe('pwa shell', () => {
  it('keeps runtime caching empty', () => {
    expect(pwaOptions.workbox?.runtimeCaching ?? []).toEqual([])
  })

  it('installs as a standalone SolarAIM app with 192 and 512 icons', () => {
    const manifest = pwaOptions.manifest
    expect(manifest?.name).toBe('SolarAIM')
    expect(manifest.display).toBe('standalone')
    expect(manifest.icons?.map((icon) => `${icon.sizes} ${icon.purpose}`)).toEqual([
      '192x192 any',
      '512x512 any',
      '512x512 maskable',
    ])
  })
})
