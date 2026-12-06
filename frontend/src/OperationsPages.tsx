import { useEffect, useMemo, useState } from 'react'
import {
  Search,
  CheckCircle2,
  Zap,
  TrendingUp,
  Activity,
  ShieldCheck,
  Bot,
  ScrollText,
  Settings,
} from 'lucide-react'

type PageName =
  | 'Performance'
  | 'Risk & Compliance'
  | 'AI Agents'
  | 'Audit Trail'
  | 'Settings'

interface OverviewData {
  scenario: string
  simulation_days: number
  account_count: number
  runtime_seconds: number
  aum_start: number
  nav_end: number
  performance: {
    median_ann_return: number
    median_sharpe: number
    accounts_within_dd_limit: number
    median_costs_bps: number
    worst_max_dd: number
  }
  compliance: {
    account_days_audited: number
    eod_hard_breaches: number
    unsuitable_trades_executed: number
    cash_never_negative: boolean
    no_negative_units: boolean
  }
  gate: {
    baskets: number
    approved: number
    rejected: number
    forced_sells: number
    escalated_to_human: number
    withdrawal_shortfalls: number
    executed_by_tag: Record<string, number>
  }
  audit: {
    entries: number
    head: string
  }
}

const crores = (n: number) => `₹${(n / 10000000).toFixed(2)} Cr`

const percent = (n: number) => `${(n * 100).toFixed(2)}%`

const auditRecords = [
  { id: 'AUD-1250', time: 'Sample event', actor: 'Portfolio Orchestrator', action: 'Rebalance initiated', result: 'Completed' },
  { id: 'AUD-1249', time: 'Sample event', actor: 'Risk Management Agent', action: 'Risk validation', result: 'Passed' },
  { id: 'AUD-1248', time: 'Sample event', actor: 'Compliance Agent', action: 'Policy validation', result: 'Passed' },
  { id: 'AUD-1247', time: 'Sample event', actor: 'Execution Agent', action: 'Order batch processed', result: 'Completed' },
  { id: 'AUD-1246', time: 'Sample event', actor: 'Client Profiling Agent', action: 'Profile assessment', result: 'Completed' },
  { id: 'AUD-1245', time: 'Sample event', actor: 'Market Intelligence Agent', action: 'Market snapshot generated', result: 'Completed' },
]

const agentRecords = [
  { name: 'Client Profiling Agent', role: 'Client risk and suitability assessment', status: 'Operational', tasks: '50 profiles', icon: 'CP' },
  { name: 'Market Intelligence Agent', role: 'Market data and signal analysis', status: 'Operational', tasks: '24 snapshots', icon: 'MI' },
  { name: 'Portfolio Optimization Agent', role: 'Target allocation generation', status: 'Operational', tasks: '50 optimizations', icon: 'PO' },
  { name: 'Risk Management Agent', role: 'Portfolio risk and limit validation', status: 'Operational', tasks: 'Risk checks', icon: 'RM' },
  { name: 'Execution Agent', role: 'Order validation and simulated execution', status: 'Operational', tasks: 'Simulated orders', icon: 'EX' },
  { name: 'Compliance Agent', role: 'Policy and transaction compliance checks', status: 'Operational', tasks: 'Compliance checks', icon: 'CO' },
]

export default function OperationsPages({ page }: { page: PageName }) {
  const [search, setSearch] = useState('')
  const [notifications, setNotifications] = useState(true)
  const [riskAlerts, setRiskAlerts] = useState(true)
  const [autoReports, setAutoReports] = useState(false)
  const [overview, setOverview] = useState<OverviewData | null>(null)
  const [loading, setLoading] = useState(
    page === 'Performance' || page === 'Risk & Compliance',
  )
  const [error, setError] = useState('')

  useEffect(() => {
    if (page !== 'Performance' && page !== 'Risk & Compliance') return

    let cancelled = false

    async function loadOverview() {
      try {
        setLoading(true)
        setError('')

        const response = await fetch('/api/overview')

        if (!response.ok) {
          throw new Error(`Backend returned HTTP ${response.status}`)
        }

        const data: OverviewData = await response.json()

        if (!cancelled) {
          setOverview(data)
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : 'Unable to load backend data',
          )
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    loadOverview()

    return () => {
      cancelled = true
    }
  }, [page])

  const filteredAudit = useMemo(
    () =>
      auditRecords.filter((record) =>
        `${record.id} ${record.actor} ${record.action} ${record.result}`
          .toLowerCase()
          .includes(search.toLowerCase()),
      ),
    [search],
  )

  const config = {
    'AI Agents': {
      eyebrow: 'MULTI-AGENT CONTROL CENTER',
      title: 'AI Agents',
      subtitle: 'Monitor the specialized agents participating in the portfolio workflow.',
      icon: Bot,
    },
    'Audit Trail': {
      eyebrow: 'SYSTEM GOVERNANCE',
      title: 'Audit Trail',
      subtitle: 'Explore sample workflow events and validation records.',
      icon: ScrollText,
    },
    'Settings': {
      eyebrow: 'WORKSPACE CONFIGURATION',
      title: 'Settings',
      subtitle: 'Manage local demo preferences and workspace display options.',
      icon: Settings,
    },
  } as const

  const isDataPage =
    page === 'Performance' || page === 'Risk & Compliance'

  const PageIcon = isDataPage
    ? page === 'Performance'
      ? Activity
      : ShieldCheck
    : config[page].icon

  const heading = isDataPage
    ? {
        eyebrow:
          page === 'Performance'
            ? 'PORTFOLIO ANALYTICS'
            : 'RISK GOVERNANCE',
        title: page,
        subtitle:
          page === 'Performance'
            ? 'Actual performance metrics reported by the portfolio simulation backend.'
            : 'Risk indicators and compliance results reported by the simulation backend.',
      }
    : config[page]

  return (
    <div className="ops-page">
      <div className="ops-heading">
        <div>
          <span className="ops-eyebrow">{heading.eyebrow}</span>
          <h1>{heading.title}</h1>
          <p>{heading.subtitle}</p>
        </div>
        <div className="ops-page-icon">
          <PageIcon size={21} />
        </div>
      </div>

      <div className="ops-notice">
        <ShieldCheck size={19} />
        <div>
          <strong>Yubi Autopilot — Demo Environment</strong>
          <p>
            Metrics are derived from deterministic synthetic portfolio
            simulation data. No real financial accounts are connected.
          </p>
        </div>
        <span>SANDBOX</span>
      </div>

      {isDataPage && (
        <>
          {loading && (
            <section className="ops-panel">
              Loading verified simulation metrics from backend...
            </section>
          )}

          {error && (
            <section className="ops-panel">
              <h2>Unable to load simulation data</h2>
              <p className="ops-muted">{error}</p>
              <button
                className="date-button"
                onClick={() => window.location.reload()}
              >
                Retry
              </button>
            </section>
          )}

          {overview && page === 'Performance' && (
            <>
              <div className="ops-metrics">
                <div className="ops-metric">
                  <span>Starting AUM</span>
                  <strong>{crores(overview.aum_start)}</strong>
                  <small>Initial simulated portfolio value</small>
                </div>
                <div className="ops-metric">
                  <span>Ending NAV</span>
                  <strong>{crores(overview.nav_end)}</strong>
                  <small>Final reported portfolio value</small>
                </div>
                <div className="ops-metric">
                  <span>Median annualized return</span>
                  <strong>{percent(overview.performance.median_ann_return)}</strong>
                  <small>Across simulated accounts</small>
                </div>
                <div className="ops-metric">
                  <span>Median Sharpe ratio</span>
                  <strong>{overview.performance.median_sharpe.toFixed(3)}</strong>
                  <small>Risk-adjusted performance</small>
                </div>
              </div>

              <section className="ops-panel">
                <div className="ops-panel-heading">
                  <div>
                    <h2>Portfolio value comparison</h2>
                    <p>Backend-reported starting AUM and ending NAV</p>
                  </div>
                  <span className="ops-positive">
                    <TrendingUp size={14} />
                    {percent(
                      overview.nav_end / overview.aum_start - 1,
                    )}
                  </span>
                </div>

                <div className="ops-detail-row">
                  <span>Starting AUM</span>
                  <strong>{crores(overview.aum_start)}</strong>
                </div>
                <div className="ops-detail-row">
                  <span>Ending NAV</span>
                  <strong>{crores(overview.nav_end)}</strong>
                </div>
                <div className="ops-detail-row">
                  <span>Absolute NAV change</span>
                  <strong>
                    {crores(overview.nav_end - overview.aum_start)}
                  </strong>
                </div>
                <div className="ops-detail-row">
                  <span>Total portfolio change</span>
                  <strong className="ops-positive-text">
                    {percent(overview.nav_end / overview.aum_start - 1)}
                  </strong>
                </div>
                <div className="ops-detail-row">
                  <span>Simulation duration</span>
                  <strong>{overview.simulation_days} days</strong>
                </div>
                <div className="ops-detail-row">
                  <span>Simulated accounts</span>
                  <strong>{overview.account_count}</strong>
                </div>
              </section>

              <div className="ops-two-col">
                <section className="ops-panel">
                  <h2>Risk-adjusted performance</h2>
                  <div className="ops-detail-row">
                    <span>Median annualized return</span>
                    <strong>
                      {percent(overview.performance.median_ann_return)}
                    </strong>
                  </div>
                  <div className="ops-detail-row">
                    <span>Median Sharpe ratio</span>
                    <strong>
                      {overview.performance.median_sharpe.toFixed(3)}
                    </strong>
                  </div>
                  <div className="ops-detail-row">
                    <span>Median transaction costs</span>
                    <strong>
                      {overview.performance.median_costs_bps.toFixed(1)} bps
                    </strong>
                  </div>
                </section>

                <section className="ops-panel">
                  <h2>Simulation integrity</h2>
                  <div className="ops-detail-row">
                    <span>Backend scenario</span>
                    <strong>{overview.scenario}</strong>
                  </div>
                  <div className="ops-detail-row">
                    <span>Simulation runtime</span>
                    <strong>{overview.runtime_seconds.toFixed(2)}s</strong>
                  </div>
                  <div className="ops-detail-row">
                    <span>Accounts within drawdown limit</span>
                    <strong>
                      {overview.performance.accounts_within_dd_limit} / {overview.account_count}
                    </strong>
                  </div>
                </section>
              </div>
            </>
          )}

          {overview && page === 'Risk & Compliance' && (
            <>
              <div className="ops-metrics">
                <div className="ops-metric">
                  <span>Worst maximum drawdown</span>
                  <strong>
                    {percent(overview.performance.worst_max_dd)}
                  </strong>
                  <small>Across simulated accounts</small>
                </div>
                <div className="ops-metric">
                  <span>Hard compliance breaches</span>
                  <strong>
                    {overview.compliance.eod_hard_breaches}
                  </strong>
                  <small>End-of-day checks</small>
                </div>
                <div className="ops-metric">
                  <span>Unsuitable trades executed</span>
                  <strong>
                    {overview.compliance.unsuitable_trades_executed}
                  </strong>
                  <small>Execution control outcome</small>
                </div>
                <div className="ops-metric">
                  <span>Account-days audited</span>
                  <strong>
                    {overview.compliance.account_days_audited.toLocaleString('en-IN')}
                  </strong>
                  <small>Recorded audit coverage</small>
                </div>
              </div>

              <section className="ops-panel">
                <div className="ops-panel-heading">
                  <div>
                    <h2>Risk monitoring</h2>
                    <p>Observed risk indicators from the backend</p>
                  </div>
                  <ShieldCheck size={20} />
                </div>

                <div className="ops-control-row">
                  <div>
                    <strong>Worst portfolio drawdown</strong>
                    <small>Maximum observed drawdown across accounts</small>
                  </div>
                  <b>{percent(overview.performance.worst_max_dd)}</b>
                  <span className="ops-control-status good">
                    <CheckCircle2 size={14} /> Reported
                  </span>
                </div>

                <div className="ops-control-row">
                  <div>
                    <strong>Accounts within drawdown limit</strong>
                    <small>Accounts passing the configured drawdown limit</small>
                  </div>
                  <b>
                    {overview.performance.accounts_within_dd_limit} / {overview.account_count}
                  </b>
                  <span className="ops-control-status good">
                    <CheckCircle2 size={14} /> Reported
                  </span>
                </div>

                <div className="ops-control-row">
                  <div>
                    <strong>Execution gate rejections</strong>
                    <small>Baskets rejected by the deterministic gate</small>
                  </div>
                  <b>{overview.gate.rejected}</b>
                  <span className="ops-control-status good">
                    <CheckCircle2 size={14} /> Reported
                  </span>
                </div>

                <div className="ops-control-row">
                  <div>
                    <strong>Forced sells</strong>
                    <small>Risk and liquidity control actions</small>
                  </div>
                  <b>{overview.gate.forced_sells}</b>
                  <span className="ops-control-status good">
                    <CheckCircle2 size={14} /> Reported
                  </span>
                </div>
              </section>

              <div className="ops-two-col">
                <section className="ops-panel">
                  <h2>Compliance controls</h2>
                  <p className="ops-muted">
                    Backend-reported simulation invariants
                  </p>

                  <div className="ops-check-row">
                    <CheckCircle2 size={15} />
                    Hard compliance breaches: {overview.compliance.eod_hard_breaches}
                  </div>
                  <div className="ops-check-row">
                    <CheckCircle2 size={15} />
                    Unsuitable trades executed: {overview.compliance.unsuitable_trades_executed}
                  </div>
                  <div className="ops-check-row">
                    <CheckCircle2 size={15} />
                    Cash never negative: {overview.compliance.cash_never_negative ? 'Yes' : 'No'}
                  </div>
                  <div className="ops-check-row">
                    <CheckCircle2 size={15} />
                    No negative asset units: {overview.compliance.no_negative_units ? 'Yes' : 'No'}
                  </div>
                </section>

                <section className="ops-panel">
                  <h2>Execution governance</h2>
                  <div className="ops-detail-row">
                    <span>Total execution baskets</span>
                    <strong>{overview.gate.baskets}</strong>
                  </div>
                  <div className="ops-detail-row">
                    <span>Approved baskets</span>
                    <strong>{overview.gate.approved}</strong>
                  </div>
                  <div className="ops-detail-row">
                    <span>Rejected baskets</span>
                    <strong>{overview.gate.rejected}</strong>
                  </div>
                  <div className="ops-detail-row">
                    <span>Human escalations</span>
                    <strong>{overview.gate.escalated_to_human}</strong>
                  </div>
                  <div className="ops-detail-row">
                    <span>Withdrawal shortfalls</span>
                    <strong>{overview.gate.withdrawal_shortfalls}</strong>
                  </div>
                </section>
              </div>

              <section className="ops-panel">
                <h2>Governance note</h2>
                <p className="ops-muted">
                  These indicators describe the results of a deterministic
                  synthetic simulation. They do not establish regulatory
                  compliance, guarantee risk containment, or replace
                  independent validation. Historical VaR is not displayed
                  because it is not included in the current overview API
                  response.
                </p>
              </section>
            </>
          )}
        </>
      )}

      {page === 'AI Agents' && (
        <section className="ops-panel">
          <div className="ops-panel-heading">
            <div>
              <h2>Agent registry</h2>
              <p>Specialized components in the portfolio workflow</p>
            </div>
            <span className="ops-positive">
              <Zap size={14} /> Demo registry
            </span>
          </div>
          <div className="ops-agent-grid">
            {agentRecords.map((agent) => (
              <div className="ops-agent-card" key={agent.name}>
                <div className="ops-agent-top">
                  <span className="ops-agent-avatar">{agent.icon}</span>
                  <span className="ops-agent-status">
                    <i />{agent.status}
                  </span>
                </div>
                <strong>{agent.name}</strong>
                <p>{agent.role}</p>
                <div className="ops-agent-bottom">
                  <span>Workflow role</span>
                  <b>{agent.tasks}</b>
                </div>
              </div>
            ))}
          </div>
          <p className="ops-muted ops-footnote">
            Agent status labels are presentation information, not live agent
            telemetry.
          </p>
        </section>
      )}

      {page === 'Audit Trail' && (
        <section className="ops-panel">
          <div className="ops-panel-heading">
            <div>
              <h2>Sample system events</h2>
              <p>Illustrative workflow events, not live audit records</p>
            </div>
            <span>{filteredAudit.length} events</span>
          </div>
          <div className="ops-search">
            <Search size={16} />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search event ID, actor, action, or result..."
            />
          </div>
          <div className="ops-table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th>EVENT ID</th>
                  <th>TIMESTAMP</th>
                  <th>ACTOR</th>
                  <th>EVENT</th>
                  <th>RESULT</th>
                </tr>
              </thead>
              <tbody>
                {filteredAudit.map((row) => (
                  <tr key={row.id}>
                    <td>{row.id}</td>
                    <td>{row.time}</td>
                    <td>{row.actor}</td>
                    <td>{row.action}</td>
                    <td>
                      <span className="ops-result">
                        <CheckCircle2 size={13} />{row.result}
                      </span>
                    </td>
                  </tr>
                ))}
                {filteredAudit.length === 0 && (
                  <tr>
                    <td colSpan={5} className="ops-empty">
                      No matching events found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {page === 'Settings' && (
        <div className="ops-two-col">
          <section className="ops-panel">
            <h2>Workspace preferences</h2>
            <p className="ops-muted">
              These settings affect this local interface only.
            </p>
            {[
              {
                label: 'System notifications',
                desc: 'Show workspace notification indicators',
                value: notifications,
                change: setNotifications,
              },
              {
                label: 'Risk alert indicators',
                desc: 'Display risk alert status in the workspace',
                value: riskAlerts,
                change: setRiskAlerts,
              },
              {
                label: 'Automatic demo reports',
                desc: 'Enable the local demo report preference',
                value: autoReports,
                change: setAutoReports,
              },
            ].map((item) => (
              <div className="ops-setting-row" key={item.label}>
                <div>
                  <strong>{item.label}</strong>
                  <small>{item.desc}</small>
                </div>
                <button
                  className={`ops-toggle ${item.value ? 'enabled' : ''}`}
                  onClick={() => item.change(!item.value)}
                  aria-pressed={item.value}
                >
                  <i />
                </button>
              </div>
            ))}
          </section>

          <section className="ops-panel">
            <h2>Simulation configuration</h2>
            <div className="ops-detail-row">
              <span>Environment</span>
              <strong>Sandbox</strong>
            </div>
            <div className="ops-detail-row">
              <span>Number of clients</span>
              <strong>50</strong>
            </div>
            <div className="ops-detail-row">
              <span>Simulation duration</span>
              <strong>24 months</strong>
            </div>
            <div className="ops-detail-row">
              <span>Random seed</span>
              <strong>2027</strong>
            </div>
            <p className="ops-muted ops-footnote">
              Configuration shown for reference; controls do not modify the
              Python simulation.
            </p>
          </section>
        </div>
      )}
    </div>
  )
}
