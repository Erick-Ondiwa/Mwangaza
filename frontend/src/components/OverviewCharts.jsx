import { Activity, ArrowDownRight, ArrowUpRight, ShieldCheck } from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

const money = (value) => new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 0,
}).format(Number(value || 0))

function PanelTitle({ eyebrow, title, caption, action }) {
  return (
    <div className="panel-heading">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h2>{title}</h2>
        <p>{caption}</p>
      </div>
      {action}
    </div>
  )
}

function TrendPanel({ rows, summary }) {
  const data = rows.map((row) => ({
    ...row,
    monthLabel: new Date(`${row.month}-01T00:00:00`).toLocaleDateString('en', { month: 'short' }),
    amountNumber: Number(row.amount),
  }))
  const last = data.at(-1)?.amountNumber || 0
  const previous = data.at(-2)?.amountNumber || 0
  const positive = last >= previous
  const ratio = previous ? Math.round((Math.abs(last - previous) / previous) * 100) : 0
  return (
    <section className="panel trend-panel">
      <PanelTitle
        eyebrow="REPAYMENT PERFORMANCE"
        title="Repayments over time"
        caption="Monthly collections received across your selected portfolio."
        action={<span className={`trend-delta ${positive ? 'trend-up' : 'trend-down'}`}>{positive ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}{ratio}% <span>vs prior month</span></span>}
      />
      {data.length ? (
        <div className="trend-chart">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 16, right: 12, left: 4, bottom: 0 }}>
              <defs><linearGradient id="trendGradient" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#2b7c67" stopOpacity={0.17} /><stop offset="100%" stopColor="#2b7c67" stopOpacity={0} /></linearGradient></defs>
              <CartesianGrid stroke="#eef1ed" vertical={false} />
              <XAxis dataKey="monthLabel" axisLine={false} tickLine={false} tick={{ fill: '#8b9691', fontSize: 11 }} dy={10} />
              <YAxis axisLine={false} tickLine={false} tickFormatter={(value) => `${Math.round(Number(value) / 1000)}k`} tick={{ fill: '#9aa39f', fontSize: 10 }} width={40} />
              <Tooltip formatter={(value) => [money(value), 'Repayments']} labelFormatter={(_, payload) => payload?.[0]?.payload?.month || ''} contentStyle={{ border: '1px solid #e8ece8', borderRadius: 12, boxShadow: '0 12px 30px #182f2614' }} />
              <Area type="monotone" dataKey="amountNumber" stroke="#286f5e" strokeWidth={2.5} fill="url(#trendGradient)" activeDot={{ r: 5, fill: '#286f5e', stroke: '#fff', strokeWidth: 3 }} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="empty-chart"><div className="empty-chart-icon"><Activity size={21} /></div><strong>Waiting for repayments</strong><span>Imported repayment data will appear as a trend.</span></div>
      )}
      <div className="chart-footnote"><span><i className="chart-key" /> Received repayments</span><span>{summary?.query_id ? `Query #${summary.query_id}` : 'Verified API data'}</span></div>
    </section>
  )
}

function RiskSnapshot({ rows }) {
  const counts = [
    { name: '1–29 days', count: rows.filter((item) => item.days_past_due < 30).length, color: '#b7d4c3' },
    { name: '30–59 days', count: rows.filter((item) => item.days_past_due >= 30 && item.days_past_due < 60).length, color: '#ecc78f' },
    { name: '60–89 days', count: rows.filter((item) => item.days_past_due >= 60 && item.days_past_due < 90).length, color: '#e7a18d' },
    { name: '90+ days', count: rows.filter((item) => item.days_past_due >= 90).length, color: '#cc7369' },
  ]
  const total = rows.length || 1
  return (
    <section className="panel risk-snapshot">
      <PanelTitle eyebrow="EARLY WARNING" title="Delinquency watch" caption={`${rows.length} active loans need attention`} />
      <div className="risk-total"><strong>{rows.length}</strong><span>loans with overdue installments</span></div>
      <div className="risk-stack">
        {counts.map((bucket) => <span key={bucket.name} style={{ width: `${(bucket.count / total) * 100}%`, background: bucket.color }} title={`${bucket.name}: ${bucket.count}`} />)}
      </div>
      <div className="risk-buckets">
        {counts.map((bucket) => (
          <div className="risk-bucket" key={bucket.name}>
            <span className="risk-bucket-dot" style={{ background: bucket.color }} />
            <span>{bucket.name}</span>
            <strong>{bucket.count}</strong>
          </div>
        ))}
      </div>
      <div className="risk-note"><ShieldCheck size={15} /><span>Prioritized by days past due and arrears share.</span></div>
    </section>
  )
}

export default function OverviewCharts({ trends, risks, summary }) {
  return (
    <div className="overview-charts">
      <TrendPanel rows={trends} summary={summary} />
      <RiskSnapshot rows={risks} />
    </div>
  )
}
