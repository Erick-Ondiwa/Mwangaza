import { useMemo, useState } from 'react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { BarChart3, CircleDot, Download, LineChart as LineIcon, PieChart as PieIcon, Table2, Waves } from 'lucide-react'

const chartModes = [
  { id: 'area', label: 'Area', icon: Waves },
  { id: 'line', label: 'Line', icon: LineIcon },
  { id: 'bar', label: 'Bar', icon: BarChart3 },
  { id: 'pie', label: 'Pie', icon: PieIcon },
  { id: 'scatter', label: 'Scatter', icon: CircleDot },
  { id: 'table', label: 'Table', icon: Table2 },
]

const palette = ['#176b5b', '#92c9ad', '#e7aa68', '#db786c', '#7a8ea7', '#b6a2d0']
const money = (value) => new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 0,
}).format(Number(value || 0))

function displayLabel(value) {
  if (!value) return '—'
  if (/^\d{4}-\d{2}$/.test(value)) {
    return new Date(`${value}-01T00:00:00`).toLocaleDateString('en', { month: 'short' })
  }
  return value
}

function makeRows(data, tool) {
  if (tool === 'get_public_financial_context' && Array.isArray(data?.observations)) {
    return data.observations.map((observation) => ({
      ...observation,
      label: String(observation.year),
      value: Number(observation.value),
    }))
  }
  if (Array.isArray(data)) {
    return data.map((item, index) => {
      if (item.month) {
        return { ...item, label: displayLabel(item.month), value: Number(item.amount || 0) }
      }
      const label = item.loan_number || item.label || `Record ${index + 1}`
      const value = Number(item.overdue_amount ?? item.outstanding_amount ?? item.probability ?? item.value ?? 0)
      return { ...item, label, value }
    })
  }
  if (data && typeof data === 'object') {
    if (tool === 'get_portfolio_summary') {
      return [
        { label: 'Outstanding', value: Number(data.total_outstanding || 0) },
        { label: 'Overdue', value: Number(data.overdue_amount || 0) },
        { label: 'PAR 30', value: Number(data.par_30_amount || 0) },
      ]
    }
    return Object.entries(data)
      .filter(([, value]) => typeof value === 'number' || (typeof value === 'string' && Number.isFinite(Number(value))))
      .map(([label, value]) => ({ label, value: Number(value) }))
  }
  return []
}

function formatValue(value, unit) {
  const numeric = Number(value || 0)
  if (unit === 'KES') return money(numeric)
  const formatted = new Intl.NumberFormat('en-KE', { maximumFractionDigits: 2 }).format(numeric)
  return unit === '%' ? `${formatted}%` : `${formatted} ${unit}`
}

function axisValue(value, unit) {
  const numeric = Number(value)
  if (unit === 'KES') return `${Math.round(numeric / 1000)}k`
  return unit === '%' ? `${numeric}%` : `${numeric} ${unit}`
}

function DataTooltip({ active, payload, label, unit }) {
  if (!active || !payload?.length) return null
  const item = payload[0]?.payload
  return (
    <div className="chart-tooltip">
      <strong>{item?.label || label}</strong>
      <span>{formatValue(item?.value ?? payload[0]?.value, unit)}</span>
      {item?.risk_band && <span className="tooltip-caption">{item.risk_band} risk · {item.days_past_due} days past due</span>}
    </div>
  )
}

export default function ChartCard({
  title = 'Verified data visualization',
  description = 'Charts are drawn from the returned analytics records.',
  data,
  tool = '',
  compact = false,
}) {
  const [mode, setMode] = useState(() => (
    tool === 'get_public_financial_context' || tool === 'get_repayment_trend' ? 'line' : 'area'
  ))
  const rows = useMemo(() => makeRows(data, tool).slice(0, 20), [data, tool])
  const unit = data?.unit || 'KES'
  const isRisk = tool === 'list_at_risk_loans' || rows.some((row) => row.risk_band)
  const isPublicContext = tool === 'get_public_financial_context'
  const isTrend = isPublicContext || rows.some((row) => row.month)
  const displayRows = mode === 'pie' && isRisk
    ? Object.entries(rows.reduce((groups, row) => {
      const band = row.risk_band || 'low'
      groups[band] = (groups[band] || 0) + row.value
      return groups
    }, {})).map(([label, value]) => ({ label: `${label} risk`, value, risk_band: label }))
    : rows

  const downloadCsv = () => {
    if (!rows.length) return
    const headings = [...new Set(rows.flatMap((row) => Object.keys(row).filter((key) => typeof row[key] !== 'object')))]
    const csv = [
      headings.join(','),
      ...rows.map((row) => headings.map((key) => JSON.stringify(row[key] ?? '')).join(',')),
    ].join('\n')
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = 'verified-analytics.csv'
    anchor.click()
    URL.revokeObjectURL(url)
  }

  return (
    <section className={`panel chart-panel ${compact ? 'chart-panel-compact' : ''}`}>
      <div className="panel-heading chart-heading">
        <div>
          <div className="eyebrow">{isPublicContext ? 'KENYA FINANCIAL CONTEXT' : isTrend ? 'COLLECTION PERFORMANCE' : isRisk ? 'PRIORITY PORTFOLIO' : 'PORTFOLIO MIX'}</div>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
        <button className="icon-button subtle-icon-button" type="button" onClick={downloadCsv} title="Export verified rows">
          <Download size={17} />
        </button>
      </div>
      {rows.length ? (
        <>
          <div className="chart-mode-switch" aria-label="Chart type">
            {chartModes.map(({ id, label, icon: Icon }) => (
              <button
                type="button"
                key={id}
                className={`chart-mode ${mode === id ? 'chart-mode-active' : ''}`}
                onClick={() => setMode(id)}
                title={`${label} chart`}
                aria-pressed={mode === id}
              >
                <Icon size={14} />
                <span>{label}</span>
              </button>
            ))}
          </div>
          {mode === 'table' ? (
            <div className="chart-table-wrap">
              <table className="data-table compact-table">
                <thead><tr><th>Label</th><th className="align-right">Value</th>{isRisk && <th>Risk</th>}</tr></thead>
                <tbody>
                  {rows.map((row, index) => (
                    <tr key={`${row.label}-${index}`}>
                      <td className="table-primary">{row.label}</td>
                      <td className="align-right">{formatValue(row.value, unit)}</td>
                      {isRisk && <td><span className={`risk-pill risk-${row.risk_band || 'low'}`}>{row.risk_band || '—'}</span></td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="chart-canvas">
              <ResponsiveContainer width="100%" height="100%">
                {mode === 'area' ? (
                  <AreaChart data={rows} margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
                    <defs><linearGradient id="repayment-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#176b5b" stopOpacity={0.2} /><stop offset="100%" stopColor="#176b5b" stopOpacity={0} /></linearGradient></defs>
                    <CartesianGrid stroke="#edf0eb" vertical={false} />
                    <XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: '#8b9691', fontSize: 11 }} />
                    <YAxis axisLine={false} tickLine={false} tickFormatter={(value) => axisValue(value, unit)} tick={{ fill: '#8b9691', fontSize: 11 }} width={42} />
                    <Tooltip content={<DataTooltip unit={unit} />} />
                    <Area type="monotone" dataKey="value" stroke="#176b5b" strokeWidth={2.5} fill="url(#repayment-fill)" activeDot={{ r: 5, fill: '#176b5b' }} />
                  </AreaChart>
                ) : mode === 'line' ? (
                  <LineChart data={rows} margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#edf0eb" vertical={false} />
                    <XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: '#8b9691', fontSize: 11 }} />
                    <YAxis axisLine={false} tickLine={false} tickFormatter={(value) => axisValue(value, unit)} tick={{ fill: '#8b9691', fontSize: 11 }} width={42} />
                    <Tooltip content={<DataTooltip unit={unit} />} />
                    <Line type="monotone" dataKey="value" stroke="#176b5b" strokeWidth={2.5} dot={{ r: 3, fill: '#fff', strokeWidth: 2, stroke: '#176b5b' }} activeDot={{ r: 5 }} />
                  </LineChart>
                ) : mode === 'bar' ? (
                  <BarChart data={rows} margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#edf0eb" vertical={false} />
                    <XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: '#8b9691', fontSize: 11 }} />
                    <YAxis axisLine={false} tickLine={false} tickFormatter={(value) => axisValue(value, unit)} tick={{ fill: '#8b9691', fontSize: 11 }} width={42} />
                    <Tooltip content={<DataTooltip unit={unit} />} />
                    <Bar dataKey="value" fill="#176b5b" radius={[5, 5, 0, 0]} maxBarSize={40} />
                  </BarChart>
                ) : mode === 'pie' ? (
                  <PieChart>
                    <Tooltip content={<DataTooltip unit={unit} />} />
                    <Pie data={displayRows} dataKey="value" nameKey="label" innerRadius="56%" outerRadius="82%" paddingAngle={3} stroke="none">
                      {displayRows.map((row, index) => <Cell key={row.label} fill={isRisk ? ({ high: '#d46b60', medium: '#e5ad68', low: '#7ab39a' }[row.risk_band] || palette[index % palette.length]) : palette[index % palette.length]} />)}
                    </Pie>
                  </PieChart>
                ) : (
                  <ScatterChart margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#edf0eb" />
                    <XAxis dataKey="index" name="Sequence" type="number" hide />
                    <YAxis dataKey="value" name={isTrend ? (isPublicContext ? 'Indicator' : 'Repayments') : 'Exposure'} tickFormatter={(value) => axisValue(value, unit)} tick={{ fill: '#8b9691', fontSize: 11 }} width={42} />
                    <Tooltip content={<DataTooltip unit={unit} />} />
                    <Scatter data={rows.map((row, index) => ({ ...row, index: index + 1 }))} fill="#176b5b" />
                  </ScatterChart>
                )}
              </ResponsiveContainer>
            </div>
          )}
          {isRisk && mode === 'pie' && (
            <div className="chart-legend">
              {['high', 'medium', 'low'].map((band) => (
                <span key={band}><i className={`legend-dot legend-${band}`} />{band[0].toUpperCase() + band.slice(1)} risk</span>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="empty-chart">
          <div className="empty-chart-icon"><BarChart3 size={22} /></div>
          <strong>No matching records yet</strong>
          <span>Once data is imported, real portfolio activity will appear here.</span>
        </div>
      )}
    </section>
  )
}
