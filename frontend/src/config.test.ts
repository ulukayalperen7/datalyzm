import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { readConfig } from './config'

beforeEach(() => {
  vi.stubEnv('VITE_ENTRA_TENANT_ID', '00000000-0000-0000-0000-000000000001')
  vi.stubEnv('VITE_ENTRA_WEB_CLIENT_ID', '00000000-0000-0000-0000-000000000002')
  vi.stubEnv('VITE_ENTRA_API_CLIENT_ID', '00000000-0000-0000-0000-000000000003')
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

it('loads production configuration in browsers without URL.parse', () => {
  class OlderBrowserURL extends URL {}
  Object.defineProperty(OlderBrowserURL, 'parse', { value: undefined })
  vi.stubGlobal('URL', OlderBrowserURL)
  vi.stubEnv('VITE_API_BASE_URL', 'https://api.example.test/')
  expect(readConfig().apiBase).toBe('https://api.example.test')
})

it.each(['broken URL', 'http://api.example.test/'])('rejects an invalid production API address: %s', (url) => {
  vi.stubEnv('VITE_API_BASE_URL', url)
  expect(() => readConfig()).toThrow('Configure an HTTPS API URL or a localhost development endpoint.')
})
