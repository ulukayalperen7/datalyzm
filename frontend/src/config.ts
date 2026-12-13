const env = import.meta.env
const idPattern = /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i

export function readConfig() {
  const tenant = env.VITE_ENTRA_TENANT_ID?.trim()
  const client = env.VITE_ENTRA_WEB_CLIENT_ID?.trim()
  const audience = env.VITE_ENTRA_API_CLIENT_ID?.trim()
  if (![tenant, client, audience].every((id) => idPattern.test(id ?? ''))) {
    throw new Error('Configure the Entra tenant, SPA client, and API client identifiers.')
  }
  const invalidApiUrl = 'Configure an HTTPS API URL or a localhost development endpoint.'
  let url: URL
  try {
    url = new URL(env.VITE_API_BASE_URL ?? '')
  } catch {
    throw new Error(invalidApiUrl)
  }
  if (url.username || url.password || url.search || url.hash || (url.protocol !== 'https:' &&
      !(url.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(url.hostname)))) {
    throw new Error(invalidApiUrl)
  }
  return {
    tenant, client, apiBase: url.href.replace(/\/$/, ''),
    scopes: ['api://' + audience + '/access_as_user'],
    ga: /^G-[A-Z0-9]+$/.test(env.VITE_GA_MEASUREMENT_ID ?? '') ? env.VITE_GA_MEASUREMENT_ID : '',
    gaDebug: env.VITE_GA_DEBUG === 'true',
  }
}

export type Config = ReturnType<typeof readConfig>
