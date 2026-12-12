import { InteractionRequiredAuthError, InteractionStatus, PublicClientApplication } from '@azure/msal-browser'
import { MsalProvider, useMsal } from '@azure/msal-react'
import { useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { createApi } from './api'
import { readConfig, type Config } from './config'
import { Brand, Workspace } from './Workspace'
import './styles.css'

function Entry({ config }: { config: Config }) {
  const { instance, accounts, inProgress } = useMsal()
  const account = accounts[0]
  const [error, setError] = useState('')
  const sessionReady = inProgress === InteractionStatus.None
  const api = useMemo(() => createApi(config.apiBase, async () => {
    if (!account) throw new Error('Sign in to access your datasets.')
    try {
      const response = await instance.acquireTokenSilent({ account, scopes: config.scopes })
      return response.accessToken
    } catch (cause) {
      if (cause instanceof InteractionRequiredAuthError) {
        throw new Error('Your session needs attention. Sign out and sign in again to reconnect.')
      }
      throw new Error('A secure session could not be established. Try signing in again.')
    }
  }), [account, config, instance])

  function signOut() {
    void instance.logoutRedirect({ account, postLogoutRedirectUri: location.origin + '/' })
      .catch(() => setError('Sign-out could not start. Try again.'))
  }

  if (account && inProgress !== InteractionStatus.Startup && inProgress !== InteractionStatus.HandleRedirect) {
    return <>
      {error && <p className="error session-error" role="alert">{error}</p>}
      <Workspace key={account.homeAccountId} api={api}
        displayName={account.name || 'Signed in'} signOut={signOut}
        measurementId={config.ga} analyticsDebug={config.gaDebug} />
    </>
  }
  return <SignIn error={error} busy={!sessionReady} signIn={() => {
    setError('')
    void instance.loginRedirect({ scopes: config.scopes }).catch(() =>
      setError('Sign-in could not start. Verify the connection and try again.'))
  }} />
}

function SignIn({ error, busy, signIn }: { error: string; busy?: boolean; signIn?: () => void }) {
  return <div className="sign-in">
    <header className="topbar"><div className="shell topbar-inner"><Brand /></div></header>
    <main className="sign-in-card panel">
      <span className="empty-mark" aria-hidden="true"><i /><i /><i /></span>
      <h1>Dataset workspace</h1>
      <p>Sign in with your Microsoft account to upload and analyze CSV datasets.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {signIn && <button className="button primary" disabled={busy} onClick={signIn}>
        {busy ? 'Connecting…' : 'Sign in with Microsoft'}
      </button>}
    </main>
  </div>
}

const root = createRoot(document.getElementById('root')!)
try {
  const config = readConfig()
  const instance = new PublicClientApplication({
    auth: {
      clientId: config.client,
      authority: 'https://login.microsoftonline.com/' + config.tenant,
      redirectUri: location.origin + '/redirect.html',
      postLogoutRedirectUri: location.origin + '/',
    },
    cache: { cacheLocation: 'sessionStorage' },
  })
  root.render(<MsalProvider instance={instance}><Entry config={config} /></MsalProvider>)
} catch (error) {
  root.render(<SignIn error={error instanceof Error ? error.message : 'Review the frontend configuration.'} />)
}
