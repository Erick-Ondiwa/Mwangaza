import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  BadgeAlert,
  Bell,
  BriefcaseBusiness,
  Building2,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Download,
  FileUp,
  Filter,
  HandCoins,
  LayoutDashboard,
  Leaf,
  LogOut,
  Menu,
  MessageSquareText,
  Plus,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Users,
  WalletCards,
  X,
} from 'lucide-react'
import LoanDrawer from './components/LoanDrawer'
import LoginPage from './components/LoginPage'
import { api, clearToken, getToken, setToken } from './lib/api'

const ChartCard = lazy(() => import('./components/ChartCard'))
const OverviewCharts = lazy(() => import('./components/OverviewCharts'))

const money = (value, compact = false) => new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 0,
  notation: compact ? 'compact' : 'standard',
}).format(Number(value || 0))

const dateTime = (value) => value
  ? new Date(value).toLocaleString('en-KE', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  : '—'

const navItems = [
  { id: 'overview', title: 'Overview', icon: LayoutDashboard },
  { id: 'portfolio', title: 'Loan portfolio', icon: WalletCards },
  { id: 'collections', title: 'Collections', icon: HandCoins, badge: true },
  { id: 'assistant', title: 'AI assistant', icon: MessageSquareText, assistant: true },
  { id: 'operations', title: 'Operations', icon: BriefcaseBusiness, staff: true },
  { id: 'imports', title: 'Data imports', icon: FileUp, admin: true },
]

function Logo({ light = false }) {
  return (
    <div className={`brand-lockup ${light ? 'brand-lockup-light' : ''}`}>
      <div className="brand-mark"><Leaf size={19} strokeWidth={2.2} /></div>
      <span>mwangaza<span className="brand-dot">.</span></span>
    </div>
  )
}

function MetricCard({ title, value, caption, icon: Icon, tone = 'green', change, onClick }) {
  return (
    <button className={`metric-card metric-${tone} ${onClick ? 'metric-clickable' : ''}`} onClick={onClick} type="button">
      <div className="metric-top">
        <div className={`metric-icon metric-icon-${tone}`}><Icon size={18} strokeWidth={1.9} /></div>
        {change && <span className="metric-change"><ArrowUpRight size={13} /> {change}</span>}
      </div>
      <span className="metric-title">{title}</span>
      <strong className="metric-value">{value}</strong>
      <span className="metric-caption">{caption}</span>
    </button>
  )
}

function PanelTitle({ eyebrow, title, caption, action }) {
  return (
    <div className="panel-heading">
      <div>
        {eyebrow && <span className="eyebrow">{eyebrow}</span>}
        <h2>{title}</h2>
        {caption && <p>{caption}</p>}
      </div>
      {action}
    </div>
  )
}

function RiskPill({ band }) {
  return <span className={`risk-pill risk-${band || 'low'}`}><i />{band || 'low'} risk</span>
}

function LoanTable({ loans, onSelect, emptyText = 'No loans match this view.' }) {
  if (!loans.length) {
    return (
      <div className="empty-table">
        <div className="empty-chart-icon"><WalletCards size={21} /></div>
        <strong>No loans to show</strong>
        <span>{emptyText}</span>
      </div>
    )
  }
  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr><th>Loan / member</th><th>Branch</th><th>Outstanding</th><th>Days overdue</th><th>Risk</th><th /></tr>
        </thead>
        <tbody>
          {loans.map((loan) => {
            const risk = loan.risk_band || 'low'
            return (
              <tr key={loan.loan_id || loan.id} onClick={() => onSelect(loan.loan_id || loan.id)} className="clickable-row">
                <td><div className="loan-identity"><span className="loan-avatar">{(loan.member_number || loan.loan_number || 'L').slice(-2)}</span><div><strong>{loan.loan_number}</strong><span>{loan.member_number || `Member #${loan.member_id}`}</span></div></div></td>
                <td><span className="branch-cell"><Building2 size={13} /> Branch {loan.branch_id}</span></td>
                <td><strong className="table-amount">{money(loan.outstanding_amount ?? loan.outstanding)}</strong><span className="table-subtext">{loan.overdue_amount !== undefined ? `${money(loan.overdue_amount)} overdue` : 'scheduled balance'}</span></td>
                <td>{loan.days_past_due ? <span className={`days-late ${loan.days_past_due >= 30 ? 'days-late-alert' : ''}`}>{loan.days_past_due} days</span> : <span className="muted-copy">Current</span>}</td>
                <td><RiskPill band={risk} /></td>
                <td><button className="row-arrow" aria-label={`Open ${loan.loan_number}`}><ArrowRight size={16} /></button></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function OverviewPage({ data, branchId, onNavigate, onSelectLoan, busy }) {
  const { summary, trends, risks, branches } = data
  const highRisk = risks.filter((row) => row.risk_band === 'high').length
  const branchCount = branchId ? 1 : branches.length
  return (
    <>
      <div className="welcome-strip">
        <div>
          <span className="eyebrow">YOUR PORTFOLIO, AT A GLANCE</span>
          <h1>Good work starts with <em>good insight.</em></h1>
          <p>Here’s what’s happening across your lending portfolio today.</p>
        </div>
        <div className="welcome-art" aria-hidden="true"><div className="sun-disc" /><span className="art-line art-line-one" /><span className="art-line art-line-two" /><span className="art-leaf"><Leaf size={56} strokeWidth={1.1} /></span><span className="art-sparkle">✳</span></div>
      </div>

      <div className="metric-grid">
        <MetricCard title="Portfolio outstanding" value={money(summary?.total_outstanding, true)} caption={`${summary?.active_loans ?? 0} active loans`} icon={WalletCards} tone="green" />
        <MetricCard title="PAR 30" value={`${(Number(summary?.par_30_ratio || 0) * 100).toFixed(1)}%`} caption={`${money(summary?.par_30_amount)} overdue 30+`} icon={Activity} tone="amber" onClick={() => onNavigate('collections')} />
        <MetricCard title="At-risk loans" value={risks.length.toLocaleString()} caption={`${highRisk} in high-risk band`} icon={BadgeAlert} tone="rose" onClick={() => onNavigate('collections')} />
        <MetricCard title="Branches in view" value={branchCount.toLocaleString()} caption="Securely scoped to your role" icon={Building2} tone="blue" />
      </div>

      <Suspense fallback={<div className="loading-panel"><span className="spinner" /> Loading portfolio charts…</div>}>
        <OverviewCharts trends={trends} risks={risks} summary={summary} />
      </Suspense>

      <section className="panel recent-panel">
        <PanelTitle
          eyebrow="ACT ON WHAT MATTERS"
          title="Priority follow-ups"
          caption="Loans with the highest current repayment risk."
          action={<button className="text-button" onClick={() => onNavigate('collections')}>View collection queue <ArrowRight size={15} /></button>}
        />
        <LoanTable loans={risks.slice(0, 5)} onSelect={onSelectLoan} emptyText="Your portfolio has no overdue installments." />
        {busy && <div className="soft-loading"><span className="spinner" /> Updating portfolio data…</div>}
      </section>
    </>
  )
}

function PortfolioPage({ data, onSelectLoan, onLoadMore, hasMore, loadingMore, status, onStatusChange }) {
  const [search, setSearch] = useState('')
  const loans = data.loans.filter((loan) => {
    const text = `${loan.loan_number} ${loan.member_number} ${loan.branch_id}`.toLowerCase()
    return text.includes(search.toLowerCase())
  })
  return (
    <>
      <PageIntro eyebrow="LENDING BOOK" title="Loan portfolio" caption="Review your active accounts and follow each schedule down to the installment." />
      <div className="panel">
        <div className="portfolio-toolbar">
          <div className="search-field"><Search size={16} /><input placeholder="Search loan, member or branch…" value={search} onChange={(event) => setSearch(event.target.value)} /></div>
          <div className="toolbar-filters">
            <label className="select-with-icon"><Filter size={15} /><select value={status} onChange={(event) => onStatusChange(event.target.value)}><option value="active">Active loans</option><option value="">All statuses</option><option value="closed">Closed</option><option value="defaulted">Defaulted</option></select><ChevronDown size={14} /></label>
            <span className="result-count">{loans.length} shown</span>
          </div>
        </div>
        <LoanTable loans={loans} onSelect={onSelectLoan} />
        {hasMore && (
          <div className="load-more-row"><button type="button" className="button button-outline" disabled={loadingMore} onClick={() => onLoadMore(status)}>{loadingMore ? 'Loading…' : 'Load more accounts'} <ChevronRight size={16} /></button></div>
        )}
      </div>
    </>
  )
}

function CollectionsPage({ risks, onSelectLoan }) {
  const [filter, setFilter] = useState('all')
  const rows = risks.filter((loan) => filter === 'all' || loan.risk_band === filter)
  const totalOverdue = rows.reduce((sum, loan) => sum + Number(loan.overdue_amount || 0), 0)
  return (
    <>
      <PageIntro eyebrow="MEMBER FOLLOW-UP" title="Collections queue" caption="A prioritized view of accounts with missed scheduled installments." />
      <div className="collection-summary">
        <div className="collection-summary-icon"><HandCoins size={19} /></div>
        <div><span>OVERDUE AMOUNT IN QUEUE</span><strong>{money(totalOverdue)}</strong></div>
        <span className="collection-summary-divider" />
        <div><span>ACCOUNTS TO CONTACT</span><strong>{rows.length}</strong></div>
        <div className="collection-summary-note"><ShieldCheck size={16} /> Scoped to your branch access</div>
      </div>
      <div className="panel">
        <div className="portfolio-toolbar">
          <div><span className="eyebrow">ORDERED BY RISK SCORE</span><p className="toolbar-caption">Use the loan detail to log a contact, payment or follow-up date.</p></div>
          <div className="toolbar-filters"><label className="select-with-icon"><Filter size={15} /><select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="all">All risk bands</option><option value="high">High risk</option><option value="medium">Medium risk</option><option value="low">Low risk</option></select><ChevronDown size={14} /></label></div>
        </div>
        <LoanTable loans={rows} onSelect={onSelectLoan} emptyText="No accounts need follow-up for this risk band." />
      </div>
    </>
  )
}

function PageIntro({ eyebrow, title, caption, action }) {
  return (
    <div className="page-intro">
      <div><span className="eyebrow">{eyebrow}</span><h1>{title}</h1><p>{caption}</p></div>
      {action}
    </div>
  )
}

function AssistantPage({ branchName }) {
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const bottomRef = useRef(null)
  const suggestions = [
    'What is our current portfolio at risk?',
    'Which loans need collection follow-up?',
    'Show me our monthly repayment trend.',
  ]

  async function sendQuestion(text = question) {
    const value = text.trim()
    if (!value || busy) return
    setQuestion('')
    setError('')
    setMessages((items) => [...items, { role: 'user', content: value }])
    setBusy(true)
    try {
      const { data } = await api.ask(value)
      setMessages((items) => [...items, {
        role: 'assistant',
        content: data.answer,
        result: data,
      }])
    } catch (requestError) {
      setMessages((items) => [...items, {
        role: 'assistant',
        content: requestError.message,
        error: true,
      }])
    } finally {
      setBusy(false)
      setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }), 50)
    }
  }

  return (
    <>
      <PageIntro eyebrow="ASK YOUR PORTFOLIO" title="A better question. A clearer answer." caption={`Verified lending analytics for ${branchName || 'your permitted branches'}.`} />
      <div className="assistant-layout">
        <section className="panel chat-panel">
          <div className="chat-header">
            <div className="chat-avatar"><Sparkles size={18} /></div>
            <div><strong>Mwangaza assistant</strong><span><i className="live-dot" /> Connected to governed portfolio tools</span></div>
            <div className="chat-model-tag"><ShieldCheck size={13} /> Local model</div>
          </div>
          <div className="chat-transcript">
            <div className="assistant-message">
              <div className="message-avatar"><Sparkles size={15} /></div>
              <div className="message-body">
                <div className="message-bubble"><strong>Habari! I’m your portfolio assistant.</strong><p>Ask about repayment trends, PAR 30, or which loans need follow-up. Every answer comes from your permitted branch data.</p></div>
                <span className="message-time">GOVERNED ANALYTICS · NO FREE-FORM SQL</span>
              </div>
            </div>
            {messages.map((message, index) => (
              <div className={`chat-message chat-${message.role}`} key={`${message.role}-${index}`}>
                {message.role === 'assistant' && <div className={`message-avatar ${message.error ? 'message-avatar-error' : ''}`}><Sparkles size={15} /></div>}
                <div className="message-body">
                  <div className={`message-bubble ${message.error ? 'message-bubble-error' : ''}`}>{message.role === 'assistant' ? message.content : message.content}</div>
                  {message.result && (
                    <>
                      <div className="answer-provenance"><ShieldCheck size={13} /><span>Source: <code>{message.result.tool}</code></span><span>Query #{message.result.query_id}</span><span>{dateTime(message.result.as_of)}</span></div>
                      <Suspense fallback={<div className="loading-panel"><span className="spinner" /> Loading chart…</div>}>
                        <ChartCard title="Answer, grounded in your data" description="Choose a view. Every point below comes from an approved data tool." data={message.result.data} tool={message.result.tool} compact />
                      </Suspense>
                    </>
                  )}
                  {message.error && <div className="assistant-hint"><CircleHelp size={13} /> Configure `AI_BASE_URL` and `AI_MODEL` in the backend `.env` to enable the local chat model.</div>}
                </div>
              </div>
            ))}
            {busy && <div className="assistant-message"><div className="message-avatar"><Sparkles size={15} /></div><div className="typing-indicator"><i /><i /><i /><span>Checking approved data tools…</span></div></div>}
            <div ref={bottomRef} />
          </div>
          {!messages.length && (
            <div className="suggested-questions"><span>TRY ASKING</span>{suggestions.map((item) => <button key={item} type="button" onClick={() => sendQuestion(item)}>{item}<ArrowUpRight size={14} /></button>)}</div>
          )}
          {error && <div role="alert" className="error-banner">{error}</div>}
          <form className="chat-composer" onSubmit={(event) => { event.preventDefault(); sendQuestion() }}>
            <textarea value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask a question about your lending portfolio…" rows="1" maxLength="2000" onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendQuestion() } }} />
            <button type="submit" className="send-button" disabled={busy || !question.trim()} aria-label="Send question"><Send size={17} /></button>
            <span className="composer-note"><ShieldCheck size={12} /> Answers use approved tools and your access scope</span>
          </form>
        </section>
        <aside className="assistant-side">
          <section className="assistant-side-card assistant-note-card">
            <div className="assistant-note-icon"><ShieldCheck size={18} /></div><span className="eyebrow">BUILT FOR TRUST</span>
            <h3>Numbers with a source.</h3>
            <p>The assistant can only call approved analytics tools. It has no direct database access and cannot write SQL.</p>
            <ul><li>Branch scope applied before every query</li><li>Verified values shown beside the answer</li><li>Each response carries a query ID and timestamp</li></ul>
          </section>
          <section className="assistant-side-card">
            <span className="eyebrow">A GOOD QUESTION TO START</span>
            <button type="button" className="starter-question" onClick={() => sendQuestion('Which loans need collection follow-up?')}><span>“Which members need a call today?”</span><ArrowUpRight size={15} /></button>
            <button type="button" className="starter-question" onClick={() => sendQuestion('Show me our monthly repayment trend.')}><span>“How are repayments trending?”</span><ArrowUpRight size={15} /></button>
          </section>
          <div className="assistant-disclaimer"><CircleHelp size={15} /><p>Early-warning scores prioritize human review. They are not credit approval decisions.</p></div>
        </aside>
      </div>
    </>
  )
}

function ImportsPage({ onImported }) {
  const [entity, setEntity] = useState('branches')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const entities = [
    ['branches', 'Branches'],
    ['members', 'Members'],
    ['loans', 'Loans'],
    ['installments', 'Installments'],
    ['repayments', 'Repayments'],
    ['repayment_allocations', 'Repayment allocations'],
  ]

  async function submit(event) {
    event.preventDefault()
    if (!file) return
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const response = await api.importCsv(entity, file)
      setResult(response.data)
      await onImported()
    } catch (uploadError) {
      setError(uploadError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageIntro eyebrow="DATA IN, DECISIONS OUT" title="Bring in your data" caption="Import a CSV into the governed portfolio layer. Upload related files in dependency order." />
      <div className="import-layout">
        <section className="panel import-panel">
          <PanelTitle eyebrow="CSV INGESTION" title="Start a new import" caption="Files are validated and recorded as an auditable import batch." />
          <form className="import-form" onSubmit={submit}>
            <label>What are you importing?
              <select value={entity} onChange={(event) => { setEntity(event.target.value); setResult(null) }}>
                {entities.map(([value, title]) => <option value={value} key={value}>{title}</option>)}
              </select>
            </label>
            <label className="drop-zone">
              <input type="file" accept=".csv,text/csv" onChange={(event) => { setFile(event.target.files?.[0] || null); setResult(null) }} />
              <span className="drop-icon"><FileUp size={21} /></span>
              <strong>{file ? file.name : 'Choose a CSV file'}</strong>
              <span>{file ? `${(file.size / 1024).toFixed(1)} KB · UTF-8 CSV` : 'Browse files or drop one here'}</span>
              <small>Maximum file size: 25 MB</small>
            </label>
            {error && <div role="alert" className="error-banner">{error}</div>}
            {result && <div role="status" className="success-banner"><Check size={16} /> {result.status === 'already_imported' ? 'This file was already imported.' : 'Import complete.'} {result.imported_rows} rows · batch #{result.batch_id}</div>}
            <button type="submit" className="button button-primary import-submit" disabled={!file || busy}>{busy ? <><span className="spinner spinner-light" /> Validating and importing…</> : <><FileUp size={16} /> Import {file ? file.name : 'CSV'}</>}</button>
          </form>
        </section>
        <aside className="import-aside">
          <section className="assistant-side-card">
            <span className="eyebrow">IMPORT IN THIS ORDER</span>
            <ol className="import-order">{entities.map(([value, label], index) => <li className={entity === value ? 'import-order-active' : ''} key={value}><span>{index + 1}</span>{label}</li>)}</ol>
            <p className="import-order-note">Each file is committed separately. A failed file rolls back fully; fix it and retry safely.</p>
          </section>
          <section className="import-security"><ShieldCheck size={17} /><div><strong>Governed by default</strong><p>Only administrators can import. Branch and foreign-key references are validated before commit. File uploads are idempotent.</p></div></section>
          <div className="download-template"><Download size={15} /><span>Generate realistic, correctly linked demo CSVs with <code>python scripts/generate_demo_data.py</code></span></div>
        </aside>
      </div>
    </>
  )
}

function OperationsPage({ user, branches, onChanged }) {
  const [tab, setTab] = useState(user.role === 'admin' ? 'member' : 'loan')
  const [members, setMembers] = useState([])
  const [search, setSearch] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [memberForm, setMemberForm] = useState({ branch_id: user.branch_id || '', member_number: '', full_name: '', phone_number: '' })
  const [loanForm, setLoanForm] = useState(() => ({ branch_id: user.branch_id || '', member_id: '', loan_number: '', principal: '', annual_interest_rate: '18', term_months: '12', disbursed_at: new Date().toISOString().slice(0, 10) }))
  const [branchForm, setBranchForm] = useState({ code: '', name: '', county: '' })
  const [userForm, setUserForm] = useState({ username: '', password: '', role: 'loan_officer', branch_id: '' })
  const canAdmin = user.role === 'admin'

  const loadMembers = useCallback(async () => {
    try {
      const response = await api.members(search)
      setMembers(response.data)
    } catch (loadError) {
      setError(loadError.message)
    }
  }, [search])

  useEffect(() => {
    let cancelled = false
    api.members(search)
      .then((response) => { if (!cancelled) setMembers(response.data) })
      .catch((loadError) => { if (!cancelled) setError(loadError.message) })
    return () => { cancelled = true }
  }, [search])

  async function submit(event, action, payload, success) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const response = await action(payload)
      setNotice(success(response.data))
      await loadMembers()
      await onChanged()
    } catch (submitError) {
      setError(submitError.message)
    } finally {
      setBusy(false)
    }
  }

  const choices = [
    { id: 'member', label: 'Add member', icon: Users },
    { id: 'loan', label: 'Create loan', icon: WalletCards },
    ...(canAdmin ? [{ id: 'branch', label: 'Add branch', icon: Building2 }, { id: 'user', label: 'Invite user', icon: ShieldCheck }] : []),
  ]

  return (
    <>
      <PageIntro eyebrow="DAY-TO-DAY SERVICING" title="Operations" caption="Capture branch activity and keep each lending decision traceable." />
      <div className="operations-layout">
        <nav className="operations-tabs" aria-label="Operations">
          {choices.map(({ id, label, icon: Icon }) => <button type="button" key={id} onClick={() => { setTab(id); setError(''); setNotice('') }} className={tab === id ? 'operations-tab-active' : ''}><Icon size={16} />{label}<ChevronRight size={15} /></button>)}
        </nav>
        <section className="panel operation-form-panel">
          {tab === 'member' && (
            <>
              <PanelTitle eyebrow="MEMBER RECORD" title="Add a member" caption="Create a branch-scoped member record. Contact data is limited to servicing roles." />
              <form className="operation-form" onSubmit={(event) => submit(event, api.createMember, { ...memberForm, branch_id: Number(memberForm.branch_id), joined_at: new Date().toISOString() }, (result) => `Member ${result.member_number} created.`)}>
                <label>Branch<select value={memberForm.branch_id} onChange={(event) => setMemberForm({ ...memberForm, branch_id: event.target.value })} required>{branches.map((branch) => <option value={branch.id} key={branch.id}>{branch.name}</option>)}</select></label>
                <div className="form-grid-two"><label>Member number<input required value={memberForm.member_number} onChange={(event) => setMemberForm({ ...memberForm, member_number: event.target.value })} placeholder="e.g. MEM-2026-001" /></label><label>Full name<input required value={memberForm.full_name} onChange={(event) => setMemberForm({ ...memberForm, full_name: event.target.value })} placeholder="Member's full name" /></label></div>
                <label>Phone number <span className="optional-label">Optional</span><input value={memberForm.phone_number} onChange={(event) => setMemberForm({ ...memberForm, phone_number: event.target.value })} placeholder="+254 7xx xxx xxx" /></label>
                <SubmitFeedback error={error} notice={notice} />
                <button className="button button-primary" disabled={busy || !memberForm.branch_id}><Plus size={16} /> {busy ? 'Saving member…' : 'Create member'}</button>
              </form>
            </>
          )}
          {tab === 'loan' && (
            <>
              <PanelTitle eyebrow="LOAN ORIGINATION" title="Create a loan" caption="An equal-principal schedule is generated for the selected member and term." />
              <form className="operation-form" onSubmit={(event) => submit(event, api.createLoan, { ...loanForm, branch_id: Number(loanForm.branch_id), member_id: Number(loanForm.member_id), principal: Number(loanForm.principal), annual_interest_rate: Number(loanForm.annual_interest_rate), term_months: Number(loanForm.term_months), disbursed_at: new Date(`${loanForm.disbursed_at}T00:00:00Z`).toISOString() }, (result) => `Loan ${result.loan_number} created with ${result.installments.length} scheduled installments.`)}>
                <div className="form-grid-two">
                  <label>Branch<select value={loanForm.branch_id} onChange={(event) => setLoanForm({ ...loanForm, branch_id: event.target.value, member_id: '' })} required>{branches.map((branch) => <option value={branch.id} key={branch.id}>{branch.name}</option>)}</select></label>
                  <label>Member<select value={loanForm.member_id} onChange={(event) => setLoanForm({ ...loanForm, member_id: event.target.value })} required><option value="">Select a member</option>{members.filter((member) => Number(member.branch_id) === Number(loanForm.branch_id)).map((member) => <option value={member.id} key={member.id}>{member.member_number} · {member.full_name}</option>)}</select></label>
                </div>
                {!members.length && <span className="form-hint">No member records found. Add a member first or import member data.</span>}
                <div className="form-grid-two"><label>Loan number<input required value={loanForm.loan_number} onChange={(event) => setLoanForm({ ...loanForm, loan_number: event.target.value })} placeholder="e.g. LN-2026-0001" /></label><label>Principal (KES)<input type="number" min="1" step="0.01" required value={loanForm.principal} onChange={(event) => setLoanForm({ ...loanForm, principal: event.target.value })} placeholder="150,000" /></label></div>
                <div className="form-grid-three"><label>Annual rate (%)<input type="number" min="0" max="100" step="0.01" value={loanForm.annual_interest_rate} onChange={(event) => setLoanForm({ ...loanForm, annual_interest_rate: event.target.value })} required /></label><label>Term (months)<input type="number" min="1" max="120" value={loanForm.term_months} onChange={(event) => setLoanForm({ ...loanForm, term_months: event.target.value })} required /></label><label>Disbursed on<input type="date" value={loanForm.disbursed_at} onChange={(event) => setLoanForm({ ...loanForm, disbursed_at: event.target.value })} required /></label></div>
                <SubmitFeedback error={error} notice={notice} />
                <button className="button button-primary" disabled={busy || !loanForm.member_id}><Plus size={16} /> {busy ? 'Creating schedule…' : 'Create loan & schedule'}</button>
              </form>
            </>
          )}
          {tab === 'branch' && canAdmin && (
            <>
              <PanelTitle eyebrow="ORGANIZATION" title="Add a branch" caption="Branches define the access boundary for member and loan data." />
              <form className="operation-form" onSubmit={(event) => submit(event, api.createBranch, branchForm, (result) => `${result.name} added to your organization.`)}>
                <div className="form-grid-two"><label>Branch code<input required value={branchForm.code} onChange={(event) => setBranchForm({ ...branchForm, code: event.target.value })} placeholder="e.g. NKR-01" /></label><label>Branch name<input required value={branchForm.name} onChange={(event) => setBranchForm({ ...branchForm, name: event.target.value })} placeholder="Nakuru Central" /></label></div>
                <label>County <span className="optional-label">Optional</span><input value={branchForm.county} onChange={(event) => setBranchForm({ ...branchForm, county: event.target.value })} placeholder="Nakuru" /></label>
                <SubmitFeedback error={error} notice={notice} />
                <button className="button button-primary" disabled={busy}><Plus size={16} /> {busy ? 'Creating…' : 'Create branch'}</button>
              </form>
            </>
          )}
          {tab === 'user' && canAdmin && (
            <>
              <PanelTitle eyebrow="ACCESS CONTROL" title="Invite a user" caption="Assign a role and branch. Non-administrator accounts must have a branch." />
              <form className="operation-form" onSubmit={(event) => submit(event, api.createUser, { ...userForm, branch_id: userForm.role === 'admin' ? null : Number(userForm.branch_id) }, (result) => `${result.username} added as ${result.role.replaceAll('_', ' ')}.`)}>
                <label>Work email<input type="email" required minLength="3" maxLength="120" value={userForm.username} onChange={(event) => setUserForm({ ...userForm, username: event.target.value })} placeholder="colleague@your-sacco.org" /></label>
                <div className="form-grid-two"><label>Temporary password<input type="password" minLength="12" maxLength="256" autoComplete="new-password" required value={userForm.password} onChange={(event) => setUserForm({ ...userForm, password: event.target.value })} placeholder="At least 12 characters" /></label><label>Role<select value={userForm.role} onChange={(event) => setUserForm({ ...userForm, role: event.target.value, branch_id: event.target.value === 'admin' ? '' : userForm.branch_id })}><option value="loan_officer">Loan officer</option><option value="analyst">Analyst</option><option value="admin">Administrator</option></select></label></div>
                {userForm.role !== 'admin' && <label>Assigned branch<select required value={userForm.branch_id} onChange={(event) => setUserForm({ ...userForm, branch_id: event.target.value })}><option value="">Select a branch</option>{branches.map((branch) => <option value={branch.id} key={branch.id}>{branch.name}</option>)}</select></label>}
                <SubmitFeedback error={error} notice={notice} />
                <button className="button button-primary" disabled={busy}><Plus size={16} /> {busy ? 'Creating…' : 'Create account'}</button>
              </form>
            </>
          )}
          {tab === 'member' && <div className="inline-search"><Search size={15} /><input placeholder="Search existing members" value={search} onChange={(event) => setSearch(event.target.value)} /><span>{members.length} available</span></div>}
        </section>
      </div>
    </>
  )
}

function SubmitFeedback({ error, notice }) {
  return <>{error && <div role="alert" className="error-banner">{error}</div>}{notice && <div role="status" className="success-banner"><Check size={16} />{notice}</div>}</>
}

function Sidebar({ active, setActive, user, riskCount, onLogout, open, onClose }) {
  const items = navItems.filter((item) => (!item.admin || user.role === 'admin') && (!item.staff || ['admin', 'loan_officer'].includes(user.role)))
  return (
    <>
      {open && <button className="mobile-sidebar-backdrop" aria-label="Close navigation" onClick={onClose} />}
      <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
        <div className="sidebar-brand"><Logo light /><span className="brand-caption">LENDING INTELLIGENCE</span><button className="mobile-close icon-button" onClick={onClose} aria-label="Close navigation"><X size={18} /></button></div>
        <div className="org-switcher"><div className="org-icon"><Building2 size={17} /></div><div><strong>Imara SACCO</strong><span>Financial cooperative</span></div><ChevronDown size={15} /></div>
        <div className="nav-caption">WORKSPACE</div>
        <nav className="side-nav">
          {items.map(({ id, title, icon: Icon, badge, assistant }) => (
            <button type="button" key={id} onClick={() => { setActive(id); onClose() }} className={`nav-item ${active === id ? 'nav-item-active' : ''}`}>
              <Icon size={18} strokeWidth={1.8} /><span>{title}</span>{badge && riskCount > 0 && <span className="nav-badge">{riskCount > 99 ? '99+' : riskCount}</span>}{assistant && <span className="nav-sparkle"><Sparkles size={13} /></span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <div className="sidebar-help"><div className="help-icon"><CircleHelp size={17} /></div><div><strong>Need a hand?</strong><span>Explore your API docs</span></div><a href={`${import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'}/docs`} target="_blank" rel="noreferrer" aria-label="Open API documentation"><ArrowUpRight size={15} /></a></div>
        <div className="sidebar-user">
          <div className="user-avatar">{user.username?.slice(0, 1).toUpperCase() || 'U'}</div><div className="user-info"><strong>{user.username}</strong><span>{user.role.replaceAll('_', ' ')}</span></div>
          <button type="button" onClick={onLogout} className="icon-button logout-button" title="Sign out"><LogOut size={17} /></button>
        </div>
      </aside>
    </>
  )
}

function Dashboard() {
  const [token, setAuthToken] = useState(getToken())
  const [user, setUser] = useState(null)
  const [branches, setBranches] = useState([])
  const [branchId, setBranchId] = useState('')
  const [active, setActive] = useState('overview')
  const [summary, setSummary] = useState(null)
  const [trends, setTrends] = useState([])
  const [risks, setRisks] = useState([])
  const [loans, setLoans] = useState([])
  const [hasMoreLoans, setHasMoreLoans] = useState(false)
  const [currentLoanStatus, setCurrentLoanStatus] = useState('active')
  const [selectedLoan, setSelectedLoan] = useState(null)
  const [error, setError] = useState('')
  const [authBusy, setAuthBusy] = useState(Boolean(getToken()))
  const [loadingData, setLoadingData] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [mobileNav, setMobileNav] = useState(false)
  const [todayLabel] = useState(() => new Date().toLocaleDateString('en', { day: 'numeric', month: 'short', year: 'numeric' }))

  const signOut = useCallback(() => {
    clearToken()
    setAuthToken(null)
    setAuthBusy(false)
    setLoadingData(false)
    setUser(null)
    setBranches([])
    setSummary(null)
  }, [])

  const login = async (credentials) => {
    const response = await api.login(credentials)
    setAuthBusy(true)
    setToken(response.data.access_token)
    setAuthToken(response.data.access_token)
  }

  useEffect(() => {
    if (!token) return
    let cancelled = false
    Promise.all([api.me(), api.branches()])
      .then(([meResult, branchResult]) => {
        if (cancelled) return
        setUser(meResult.data)
        setBranches(branchResult.data)
        setBranchId(meResult.data.role === 'admin' ? '' : String(meResult.data.branch_id))
        setLoadingData(true)
        setError('')
      })
      .catch((authError) => {
        if (cancelled) return
        setError(authError.message)
        signOut()
      })
      .finally(() => { if (!cancelled) setAuthBusy(false) })
    return () => { cancelled = true }
  }, [token, signOut])

  const fetchPortfolio = useCallback(async () => {
    const scope = branchId || undefined
    const loansStatus = active === 'portfolio' ? currentLoanStatus : 'active'
    const [summaryResult, trendResult, riskResult, loansResult] = await Promise.all([
      api.summary(scope),
      api.repaymentTrends(scope, 12),
      api.atRisk(scope, undefined, 100),
      api.loans(scope, loansStatus || undefined, 100, 0),
    ])
    const riskByLoan = new Map(riskResult.data.map((item) => [item.loan_id, item]))
    return {
      summary: summaryResult.data,
      trends: trendResult.data.months || [],
      risks: riskResult.data,
      loans: loansResult.data.map((loan) => ({
        ...loan,
        ...(riskByLoan.get(loan.id) || { days_past_due: 0, risk_band: 'low' }),
      })),
      loansStatus,
      hasMoreLoans: loansResult.data.length === 100,
    }
  }, [branchId, currentLoanStatus, active])

  const refresh = useCallback(async () => {
    if (!token || !user) return
    try {
      const data = await fetchPortfolio()
      setSummary(data.summary)
      setTrends(data.trends)
      setRisks(data.risks)
      setLoans(data.loans)
      setCurrentLoanStatus(data.loansStatus)
      setHasMoreLoans(data.hasMoreLoans)
      setError('')
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoadingData(false)
    }
  }, [token, user, fetchPortfolio])

  useEffect(() => {
    if (!token || !user) return
    let cancelled = false
    fetchPortfolio()
      .then((data) => {
        if (cancelled) return
        setSummary(data.summary)
        setTrends(data.trends)
        setRisks(data.risks)
        setLoans(data.loans)
        setCurrentLoanStatus(data.loansStatus)
        setHasMoreLoans(data.hasMoreLoans)
        setError('')
      })
      .catch((loadError) => { if (!cancelled) setError(loadError.message) })
      .finally(() => { if (!cancelled) setLoadingData(false) })
    return () => { cancelled = true }
  }, [token, user, fetchPortfolio])

  const refreshAndShowLoading = async () => {
    setLoadingData(true)
    await refresh()
  }

  const navigate = (page) => {
    if (page !== active) setLoadingData(true)
    setActive(page)
  }

  const changeBranch = (value) => {
    if (value !== branchId) setLoadingData(true)
    setBranchId(value)
  }

  const changeLoanStatus = (value) => {
    if (value !== currentLoanStatus) setLoadingData(true)
    setCurrentLoanStatus(value)
  }

  async function loadMore(status = currentLoanStatus) {
    setLoadingMore(true)
    try {
      const response = await api.loans(branchId || undefined, status || undefined, 100, loans.length)
      setLoans((existing) => [...existing, ...response.data])
      setHasMoreLoans(response.data.length === 100)
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoadingMore(false)
    }
  }

  async function recompute() {
    setLoadingData(true)
    try {
      await api.recomputeRisk()
      await refresh()
    } catch (computeError) {
      setError(computeError.message)
      setLoadingData(false)
    }
  }

  if (!token) return <LoginPage onLogin={login} />
  if (authBusy || !user) return <div className="full-page-loading"><span className="spinner" /><span>Opening your secure workspace…</span></div>

  const selectedBranch = branches.find((branch) => String(branch.id) === branchId)
  const scopedBranchName = selectedBranch?.name || 'All branches'
  const pageTitles = {
    overview: ['Portfolio overview', 'Your lending portfolio'],
    portfolio: ['Loan portfolio', 'Account-level repayment schedules'],
    collections: ['Collections', 'Early action, better outcomes'],
    assistant: ['Portfolio assistant', 'Ask your lending data'],
    operations: ['Operations', 'Branch servicing workspace'],
    imports: ['Data imports', 'Managed ingestion'],
  }
  const [pageTitle, pageSubheading] = pageTitles[active] || pageTitles.overview
  const canRecompute = ['admin', 'analyst'].includes(user.role)

  return (
    <div className="app-shell">
      <Sidebar active={active} setActive={navigate} user={user} riskCount={risks.length} onLogout={signOut} open={mobileNav} onClose={() => setMobileNav(false)} />
      <main className="main-shell">
        <header className="topbar">
          <div className="topbar-left"><button className="mobile-menu icon-button" onClick={() => setMobileNav(true)} aria-label="Open navigation"><Menu size={21} /></button><div className="breadcrumb"><span>Workspace</span><ChevronRight size={13} /><strong>{pageTitle}</strong></div></div>
          <div className="topbar-right">
            <label className="branch-select"><Building2 size={15} /><select value={branchId} onChange={(event) => changeBranch(event.target.value)} disabled={user.role !== 'admin'} aria-label="Select branch"><option value="">All branches</option>{branches.map((branch) => <option value={branch.id} key={branch.id}>{branch.name}</option>)}</select><ChevronDown size={13} /></label>
            <span className="topbar-divider" />
            <span className="live-status"><i /> Live data</span>
            <button className="icon-button notification-button" title="Refresh data" onClick={refreshAndShowLoading}><Bell size={18} /><i /></button>
            <div className="topbar-date"><CalendarDays size={15} /> {todayLabel}</div>
          </div>
        </header>
        <div className="page-content">
          <div className="content-topline">
            <div><h2>{pageTitle}</h2><p>{active === 'overview' ? `${pageSubheading} · ${scopedBranchName}` : pageSubheading}</p></div>
            <div className="content-top-actions">
              {canRecompute && active !== 'assistant' && active !== 'imports' && <button className="button button-outline" onClick={recompute} disabled={loadingData}><RefreshCw size={15} className={loadingData ? 'spin-icon' : ''} /> Recompute risk</button>}
              <span className="last-updated"><i />{summary?.as_of ? `Updated ${dateTime(summary.as_of)}` : 'Connecting…'}</span>
            </div>
          </div>
          {error && <div role="alert" className="error-banner page-error"><BadgeAlert size={16} /><span>{error}</span><button className="icon-button" onClick={refreshAndShowLoading} title="Retry"><RefreshCw size={15} /></button></div>}
          {!summary && loadingData && <div className="loading-panel"><span className="spinner" /> Loading verified portfolio data…</div>}
          {summary && (
            <>
              {active === 'overview' && <OverviewPage data={{ summary, trends, risks, loans, branches }} branchId={branchId} onNavigate={navigate} onSelectLoan={setSelectedLoan} busy={loadingData} />}
              {active === 'portfolio' && <PortfolioPage data={{ loans }} onSelectLoan={setSelectedLoan} onLoadMore={loadMore} hasMore={hasMoreLoans} loadingMore={loadingMore} status={currentLoanStatus} onStatusChange={changeLoanStatus} />}
              {active === 'collections' && <CollectionsPage risks={risks} onSelectLoan={setSelectedLoan} />}
              {active === 'assistant' && <AssistantPage branchName={scopedBranchName} />}
              {active === 'operations' && <OperationsPage user={user} branches={branches} onChanged={async () => { const response = await api.branches(); setBranches(response.data); await refreshAndShowLoading() }} />}
              {active === 'imports' && <ImportsPage onImported={refreshAndShowLoading} />}
            </>
          )}
          {!summary && !loadingData && !error && <div className="loading-panel">No summary data returned by the API.</div>}
        </div>
        <footer className="app-footer"><span>MWANGAZA · LENDING INTELLIGENCE</span><span><ShieldCheck size={13} /> Branch-scoped, auditable insight</span></footer>
      </main>
      {selectedLoan && <LoanDrawer loanId={selectedLoan} user={user} onClose={() => setSelectedLoan(null)} onChanged={refreshAndShowLoading} />}
    </div>
  )
}

export default function App() {
  return <Dashboard />
}
