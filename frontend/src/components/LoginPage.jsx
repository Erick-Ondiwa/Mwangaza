import { useState } from 'react'
import { ArrowUpRight, CircleCheck, Leaf, LockKeyhole, Mail, ShieldCheck } from 'lucide-react'

export default function LoginPage({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await onLogin({ username: username.trim(), password })
    } catch (loginError) {
      setError(loginError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="login-shell">
      <section className="login-story">
        <div className="brand-lockup brand-lockup-light">
          <div className="brand-mark"><Leaf size={19} strokeWidth={2.2} /></div>
          <span>mwangaza<span className="brand-dot">.</span></span>
        </div>
        <div className="story-content">
          <div className="story-kicker"><span className="live-dot" /> LENDING INTELLIGENCE</div>
          <h1>Better lending<br />starts with <em>clarity.</em></h1>
          <p>One trusted view of your portfolio, your members, and the next best action.</p>
          <div className="story-stats">
            <div><strong>01</strong><span>One portfolio view</span></div>
            <div><strong>02</strong><span>Earlier risk signals</span></div>
            <div><strong>03</strong><span>More human follow-up</span></div>
          </div>
        </div>
        <div className="story-footer"><ShieldCheck size={16} /> Governed insights for community finance</div>
      </section>

      <section className="login-panel">
        <div className="mobile-brand brand-lockup">
          <div className="brand-mark"><Leaf size={19} strokeWidth={2.2} /></div>
          <span>mwangaza<span className="brand-dot">.</span></span>
        </div>
        <div className="login-form-wrap">
          <div className="login-welcome">
            <div className="login-icon"><LockKeyhole size={21} /></div>
            <span className="eyebrow">WELCOME BACK</span>
            <h2>Sign in to your workspace</h2>
            <p>Your portfolio intelligence, right where you left it.</p>
          </div>
          <form onSubmit={submit} className="login-form">
            <label htmlFor="username">Work email</label>
            <div className="input-with-icon">
              <Mail size={17} />
              <input
                id="username"
                autoComplete="username"
                inputMode="email"
                placeholder="you@your-sacco.org"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                required
              />
            </div>
            <div className="password-label">
              <label htmlFor="password">Password</label>
              <span>Secure sign-in</span>
            </div>
            <div className="input-with-icon">
              <LockKeyhole size={17} />
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                placeholder="Enter your password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </div>
            {error && <div role="alert" className="error-banner">{error}</div>}
            <button type="submit" className="button button-primary login-submit" disabled={busy}>
              {busy ? 'Signing in…' : 'Sign in'}
              {!busy && <ArrowUpRight size={17} />}
            </button>
          </form>
          <div className="login-assurance"><CircleCheck size={15} /> Your account is protected with secure, expiring sessions.</div>
        </div>
        <footer className="login-bottom"><span>MWANGAZA · LENDING INTELLIGENCE</span><span>BUILT FOR COMMUNITY FINANCE</span></footer>
      </section>
    </main>
  )
}
