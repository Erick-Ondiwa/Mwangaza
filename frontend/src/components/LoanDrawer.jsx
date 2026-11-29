import { useCallback, useEffect, useState } from 'react'
import { CalendarClock, CircleDollarSign, Clock3, Phone, X } from 'lucide-react'
import { api } from '../lib/api'

const money = (value) => new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 0,
}).format(Number(value || 0))

const dateLabel = (value) => value
  ? new Date(value).toLocaleDateString('en-KE', { day: 'numeric', month: 'short', year: 'numeric' })
  : '—'

export default function LoanDrawer({ loanId, user, onClose, onChanged }) {
  const [loan, setLoan] = useState(null)
  const [actions, setActions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [saving, setSaving] = useState(false)
  const [repayment, setRepayment] = useState('')
  const [channel, setChannel] = useState('mobile_money')
  const [actionType, setActionType] = useState('call')
  const [outcome, setOutcome] = useState('reached')
  const [notes, setNotes] = useState('')
  const [followUp, setFollowUp] = useState('')
  const canWork = ['admin', 'loan_officer'].includes(user.role)

  const fetchLoan = useCallback(async () => {
    const loanResult = await api.loan(loanId)
    const actionResult = canWork ? await api.collectionActions(loanId) : null
    return { loan: loanResult.data, actions: actionResult?.data || [] }
  }, [loanId, canWork])

  const refresh = useCallback(async () => {
    try {
      const data = await fetchLoan()
      setLoan(data.loan)
      setActions(data.actions)
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoading(false)
    }
  }, [fetchLoan])

  useEffect(() => {
    let cancelled = false
    fetchLoan()
      .then((data) => {
        if (cancelled) return
        setLoan(data.loan)
        setActions(data.actions)
      })
      .catch((loadError) => { if (!cancelled) setError(loadError.message) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [fetchLoan])

  async function saveAction(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')
    try {
      await api.createCollectionAction(loanId, {
        action_type: actionType,
        outcome,
        notes: notes.trim() || null,
        next_follow_up_at: followUp ? new Date(followUp).toISOString() : null,
      })
      setNotes('')
      setFollowUp('')
      setNotice('Follow-up logged to the loan timeline.')
      setLoading(true)
      await refresh()
      onChanged()
    } catch (saveError) {
      setError(saveError.message)
    } finally {
      setSaving(false)
    }
  }

  async function saveRepayment(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')
    try {
      const result = await api.recordRepayment(loanId, {
        amount: Number(repayment).toFixed(2),
        channel,
      })
      setRepayment('')
      setNotice(`Payment recorded. Remaining schedule: ${money(result.data.remaining_scheduled_balance)}.`)
      setLoading(true)
      await refresh()
      onChanged()
    } catch (saveError) {
      setError(saveError.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="drawer-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <aside className="loan-drawer" role="dialog" aria-modal="true" aria-labelledby="loan-drawer-title">
        <div className="drawer-header">
          <div>
            <span className="eyebrow">LOAN ACCOUNT</span>
            <h2 id="loan-drawer-title">{loan?.loan_number || 'Loan details'}</h2>
          </div>
          <button className="icon-button" onClick={onClose} aria-label="Close loan details"><X size={20} /></button>
        </div>
        {loading && <div className="drawer-loading"><span className="spinner" /> Loading verified loan data…</div>}
        {!loading && error && <div role="alert" className="error-banner">{error}</div>}
        {!loading && loan && (
          <div className="drawer-content">
            <div className="drawer-summary">
              <div><span>MEMBER</span><strong>{loan.member_number}</strong></div>
              <div><span>OUTSTANDING</span><strong>{money(loan.outstanding)}</strong></div>
              <div><span>PRINCIPAL</span><strong>{money(loan.principal)}</strong></div>
              <div><span>MATURITY</span><strong>{dateLabel(loan.maturity_date)}</strong></div>
            </div>
            <section className="drawer-section">
              <div className="panel-heading">
                <div><h3>Repayment schedule</h3><p>Outstanding amounts allocated to each scheduled installment</p></div>
              </div>
              <div className="drawer-table-wrap">
                <table className="data-table compact-table">
                  <thead><tr><th>Installment</th><th>Due</th><th className="align-right">Due</th><th className="align-right">Paid</th></tr></thead>
                  <tbody>
                    {loan.installments.map((item) => (
                      <tr key={item.installment_number}>
                        <td>#{item.installment_number}</td>
                        <td>{dateLabel(item.due_date)}</td>
                        <td className="align-right">{money(item.amount_due)}</td>
                        <td className={`align-right ${Number(item.outstanding) > 0 ? 'amount-open' : 'amount-paid'}`}>{Number(item.outstanding) > 0 ? money(item.outstanding) : 'Paid'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {canWork ? (
              <>
                <section className="drawer-section">
                  <div className="panel-heading">
                    <div className="section-title-icon"><Phone size={16} /><div><h3>Log a follow-up</h3><p>Keep collection context with the loan</p></div></div>
                  </div>
                  <form className="drawer-form" onSubmit={saveAction}>
                    <div className="form-grid-two">
                      <label>Contact method
                        <select value={actionType} onChange={(event) => setActionType(event.target.value)}>
                          <option value="call">Phone call</option><option value="sms">SMS</option><option value="visit">Field visit</option><option value="promise_to_pay">Promise to pay</option><option value="other">Other</option>
                        </select>
                      </label>
                      <label>Outcome
                        <select value={outcome} onChange={(event) => setOutcome(event.target.value)}>
                          <option value="reached">Reached member</option><option value="no_answer">No answer</option><option value="promise_to_pay">Promise to pay</option><option value="refused">Declined</option><option value="other">Other</option>
                        </select>
                      </label>
                    </div>
                    <label>Notes <textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows="2" maxLength="2000" placeholder="Add context for the next officer…" /></label>
                    <label>Next follow-up <input type="datetime-local" value={followUp} onChange={(event) => setFollowUp(event.target.value)} /></label>
                    <button className="button button-dark" type="submit" disabled={saving}><CalendarClock size={16} /> {saving ? 'Saving…' : 'Log follow-up'}</button>
                  </form>
                </section>
                <section className="drawer-section">
                  <div className="panel-heading">
                    <div className="section-title-icon"><CircleDollarSign size={17} /><div><h3>Record repayment</h3><p>Automatically allocated to the oldest unpaid installment</p></div></div>
                  </div>
                  <form className="drawer-form" onSubmit={saveRepayment}>
                    <div className="form-grid-two">
                      <label>Amount (KES)<input type="number" min="0.01" step="0.01" max={loan.outstanding} value={repayment} onChange={(event) => setRepayment(event.target.value)} required /></label>
                      <label>Channel<select value={channel} onChange={(event) => setChannel(event.target.value)}><option value="mobile_money">Mobile money</option><option value="bank">Bank transfer</option><option value="cash">Cash</option><option value="other">Other</option></select></label>
                    </div>
                    <button className="button button-primary" type="submit" disabled={saving || !Number(repayment)}><CircleDollarSign size={16} /> {saving ? 'Recording…' : 'Record payment'}</button>
                  </form>
                </section>
                <section className="drawer-section">
                  <div className="panel-heading">
                    <div className="section-title-icon"><Clock3 size={16} /><div><h3>Follow-up timeline</h3><p>{actions.length} logged {actions.length === 1 ? 'action' : 'actions'}</p></div></div>
                  </div>
                  {actions.length ? (
                    <div className="action-timeline">
                      {actions.map((action) => (
                        <article className="timeline-item" key={action.id}>
                          <span className="timeline-dot" />
                          <div><strong>{action.action_type.replaceAll('_', ' ')} · {action.outcome.replaceAll('_', ' ')}</strong><time>{dateLabel(action.created_at)}</time>{action.notes && <p>{action.notes}</p>}</div>
                        </article>
                      ))}
                    </div>
                  ) : <p className="muted-copy">No collection actions have been logged.</p>}
                </section>
              </>
            ) : (
              <div className="notice-banner">Your analyst role can review this schedule. Loan servicing actions are reserved for branch officers.</div>
            )}
            {notice && <div role="status" className="success-banner">{notice}</div>}
          </div>
        )}
      </aside>
    </div>
  )
}
