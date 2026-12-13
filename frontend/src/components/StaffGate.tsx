import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../services/api'
import Icon from './Icon'

export default function StaffGate({ children }: { children: ReactNode }) {
  const [staff, setStaff] = useState<boolean | null>(null)
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let active = true
    api.getSession().then(session => { if (active) setStaff(session.staff) }, cause => {
      if (active) { setStaff(false); setError(cause instanceof Error ? cause.message : 'Could not load staff access.') }
    })
    return () => { active = false }
  }, [])
  async function login(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true); setError('')
    try { const session = await api.staffLogin(code); setStaff(session.staff); setCode('') }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not sign in.') }
    finally { setBusy(false) }
  }
  if (staff === null) return <div className="access-loading"><span className="state-icon"><Icon name="store" /></span><p role="status">Opening the café workspace…</p></div>
  return <>
    {staff ? <>
      <div className="staff-access-bar"><span>Café staff access</span><button className="subtle-button" disabled={busy} onClick={async () => {
        setBusy(true); setError('')
        try { await api.staffLogout(); setStaff(false) }
        catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not sign out.') }
        finally { setBusy(false) }
      }}>Sign out</button></div>
      {error && <p role="alert" className="inline-error">{error}</p>}
      {children}
    </> : <section className="order-card staff-login">
      <span className="access-icon"><Icon name="store" /></span>
      <h1>Café staff access</h1><p>Enter your café’s access code to manage food and collections.</p>
      <form className="order-form" onSubmit={login}>
        <label>Café access code<input type="password" autoComplete="current-password" required maxLength={200} value={code} onChange={event => setCode(event.target.value)} /></label>
        {error && <p role="alert" className="inline-error">{error}</p>}
        <button className="primary-button" disabled={busy}>{busy ? 'Signing in…' : 'Open café workspace'}</button>
      </form>
    </section>}
  </>
}
