import { useEffect, useState } from 'react'
import PortfolioPage from './PortfolioPage'
import ClientsPage from './ClientsPage'
import OperationsPages from './OperationsPages'
import {
  Activity,
  ArrowUpRight,
  Bell,
  BriefcaseBusiness,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  CircleDollarSign,
  Clock3,
  LayoutDashboard,
  Menu,
  MoreHorizontal,
  Search,
  Settings,
  ShieldCheck,
  TrendingUp,
  Users,
  Wallet,
  X,
  Zap,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import './App.css'

interface OverviewData {
  scenario: string
  simulation_days: number
  account_count: number
  runtime_seconds: number
  aum_start: number
  nav_end: number
  calculated_nav: number
  performance: {
    aum_start: number
    nav_end: number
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
    repaired_after_reject: number
    escalated_to_human: number
    forced_sells: number
    withdrawal_shortfalls: number
    executed_by_tag: Record<string, number>
  }
  allocation: {
    asset_class: string
    value: number
    weight: number
  }[]
  audit: {
    entries: number
    head: string
  }
  state_digest: string
  data_scope: string
}

const navItems = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Portfolios', icon: BriefcaseBusiness },
  { label: 'Clients', icon: Users },
  { label: 'Performance', icon: TrendingUp },
  { label: 'Risk & Compliance', icon: ShieldCheck },
  { label: 'AI Agents', icon: Zap },
  { label: 'Audit Trail', icon: Clock3 },
]

const allocationColors: Record<string, string> = {
  GOVT: '#6C8FF5',
  CORP: '#35B8A5',
  EQUITY: '#B18AF5',
  LIQUID: '#E7B85C',
  GOLD: '#D99A58',
  CASH: '#718096',
}

const allocationNames: Record<string, string> = {
  GOVT: 'Government bonds',
  CORP: 'Corporate bonds',
  EQUITY: 'Equity',
  LIQUID: 'Liquid assets',
  GOLD: 'Gold',
  CASH: 'Cash',
}

function formatCrores(value: number) {
  return `₹${(value / 10000000).toFixed(2)} Cr`
}

function formatPercent(value: number) {
  return `${(value * 100).toFixed(2)}%`
}

function App() {
  const [activePage, setActivePage] = useState('Overview')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [overview, setOverview] = useState<OverviewData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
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
              : 'Unable to load dashboard data',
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
  }, [])

  const allocationData = (overview?.allocation ?? []).map((item) => ({
    name: allocationNames[item.asset_class] ?? item.asset_class,
    value: item.weight,
    color: allocationColors[item.asset_class] ?? '#718096',
  }))

  const performanceData = overview
    ? [
        { period: 'Starting NAV', value: overview.aum_start / 10000000 },
        { period: 'Ending NAV', value: overview.nav_end / 10000000 },
      ]
    : []

  const executionEntries = overview
    ? Object.entries(overview.gate.executed_by_tag)
    : []

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
        <div className="brand">
          <div className="brand-mark">Y</div>
          <div>
            <div className="brand-name">YUBI</div>
            <div className="brand-caption">AUTOPILOT</div>
          </div>
          <button
            className="mobile-close"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close menu"
          >
            <X size={19} />
          </button>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <div className="workspace-switch">
          <div className="workspace-icon">
            <BriefcaseBusiness size={17} />
          </div>
          <div className="workspace-copy">
            <strong>Portfolio Desk</strong>
            <span>Simulation environment</span>
          </div>
          <ChevronDown size={16} />
        </div>

        <div className="nav-label">PLATFORM</div>
        <nav className="main-nav">
          {navItems.map((item) => {
            const Icon = item.icon
            return (
              <button
                key={item.label}
                className={`nav-item ${activePage === item.label ? 'active' : ''}`}
                onClick={() => {
                  setActivePage(item.label)
                  setSidebarOpen(false)
                }}
              >
                <Icon size={18} />
                <span>{item.label}</span>
                {item.label === 'Risk & Compliance' && (
                  <span className="nav-dot" />
                )}
              </button>
            )
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="system-status">
            <span className="status-pulse" />
            <div>
              <strong>{overview ? 'Backend connected' : 'Checking backend'}</strong>
              <span>
                {overview ? 'Simulation data available' : 'Waiting for API response'}
              </span>
            </div>
          </div>

          <button
            className="nav-item settings-link"
            onClick={() => setActivePage('Settings')}
          >
            <Settings size={18} />
            <span>Settings</span>
          </button>

          <div className="profile-row">
            <div className="avatar">RA</div>
            <div className="profile-copy">
              <strong>Research Admin</strong>
              <span>Administrator</span>
            </div>
            <MoreHorizontal size={19} />
          </div>
        </div>
      </aside>

      {sidebarOpen && (
        <button
          className="sidebar-overlay"
          onClick={() => setSidebarOpen(false)}
          aria-label="Close sidebar"
        />
      )}

      <main className="main-content">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="mobile-menu"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={21} />
            </button>
            <div className="breadcrumb">
              Workspace <span>/</span> <strong>{activePage}</strong>
            </div>
          </div>

          <div className="topbar-right">
            <div className="demo-pill"><span /> DEMO ENVIRONMENT</div>
            <button className="icon-button" aria-label="Search">
              <Search size={18} />
            </button>
            <button
              className="icon-button notification-button"
              aria-label="Notifications"
            >
              <Bell size={18} />
              <i />
            </button>
            <div className="top-avatar">RA</div>
          </div>
        </header>

        <div
          className={`page-content ${
            activePage !== 'Overview' ? 'subpage' : ''
          } ${
            activePage === 'Portfolios'
              ? 'portfolios-page'
              : activePage === 'Clients'
                ? 'clients-page'
                : ''
          }`}
        >
          {(activePage === 'Overview' || activePage === 'Portfolios') && (
            <div className="page-heading">
              <div>
                <div className="eyebrow">PORTFOLIO MANAGEMENT SYSTEM</div>
                <h1>
                  {activePage === 'Overview'
                    ? 'Portfolio overview'
                    : 'Portfolios'}
                </h1>
                <p>
                  Monitor simulated portfolios, performance, risk and execution.
                </p>
              </div>
              <button className="date-button">
                <CalendarDays size={16} />
                {overview
                  ? `${overview.simulation_days} simulation days`
                  : 'Simulation period'}
                <ChevronDown size={15} />
              </button>
            </div>
          )}

          {activePage === 'Portfolios' && <PortfolioPage />}
          {activePage === 'Clients' && <ClientsPage />}
          {activePage === 'Performance' && (
            <OperationsPages page="Performance" />
          )}
          {activePage === 'Risk & Compliance' && (
            <OperationsPages page="Risk & Compliance" />
          )}
          {activePage === 'AI Agents' && (
            <OperationsPages page="AI Agents" />
          )}
          {activePage === 'Audit Trail' && (
            <OperationsPages page="Audit Trail" />
          )}
          {activePage === 'Settings' && (
            <OperationsPages page="Settings" />
          )}

          {activePage === 'Overview' && (
            <>
              <div className="demo-banner">
                <div className="banner-icon">
                  <CircleDollarSign size={19} />
                </div>
                <div>
                  <strong>Simulation environment</strong>
                  <span>
                    All figures are from deterministic synthetic simulation
                    data. No real bank accounts or investments are connected.
                  </span>
                </div>
                <span className="banner-tag">SANDBOX</span>
              </div>

              {loading && (
                <div className="panel" style={{ padding: 24 }}>
                  Loading dashboard data from backend...
                </div>
              )}

              {error && (
                <div className="panel" style={{ padding: 24 }}>
                  <strong>Could not load dashboard data</strong>
                  <p>{error}</p>
                  <button
                    className="date-button"
                    onClick={() => window.location.reload()}
                  >
                    Retry
                  </button>
                </div>
              )}

              {overview && (
                <>
                  <section className="stats-grid">
                    <div className="stat-card">
                      <div className="stat-top">
                        <span>Ending portfolio NAV</span>
                        <div className="stat-icon blue">
                          <Wallet size={18} />
                        </div>
                      </div>
                      <div className="stat-value">
                        {formatCrores(overview.nav_end)}
                      </div>
                      <div className="stat-foot">
                        <span className="positive">
                          <ArrowUpRight size={14} />
                          {formatPercent(
                            overview.nav_end / overview.aum_start - 1,
                          )}
                        </span>
                        <span>change from starting NAV</span>
                      </div>
                    </div>

                    <div className="stat-card">
                      <div className="stat-top">
                        <span>Simulated client accounts</span>
                        <div className="stat-icon teal">
                          <Users size={18} />
                        </div>
                      </div>
                      <div className="stat-value">
                        {overview.account_count.toLocaleString('en-IN')}
                      </div>
                      <div className="stat-foot">
                        <span className="neutral">Simulation</span>
                        <span>managed accounts</span>
                      </div>
                    </div>

                    <div className="stat-card">
                      <div className="stat-top">
                        <span>Median annualized return</span>
                        <div className="stat-icon purple">
                          <TrendingUp size={18} />
                        </div>
                      </div>
                      <div className="stat-value">
                        {formatPercent(
                          overview.performance.median_ann_return,
                        )}
                      </div>
                      <div className="stat-foot">
                        <span className="neutral">
                          {overview.performance.median_sharpe.toFixed(3)} Sharpe
                        </span>
                        <span>median risk-adjusted metric</span>
                      </div>
                    </div>

                    <div className="stat-card">
                      <div className="stat-top">
                        <span>Execution baskets</span>
                        <div className="stat-icon amber">
                          <Activity size={18} />
                        </div>
                      </div>
                      <div className="stat-value">
                        {overview.gate.baskets.toLocaleString('en-IN')}
                      </div>
                      <div className="stat-foot">
                        <span className="neutral">
                          {overview.gate.approved} approved
                        </span>
                        <span>{overview.gate.rejected} rejected</span>
                      </div>
                    </div>
                  </section>

                  <section className="dashboard-grid">
                    <div className="panel performance-panel">
                      <div className="panel-heading">
                        <div>
                          <h2>Portfolio performance</h2>
                          <p>Starting NAV compared with ending NAV</p>
                        </div>
                        <span className="healthy-badge">
                          <CheckCircle2 size={13} /> Backend data
                        </span>
                      </div>

                      <div className="chart-summary">
                        <strong>{formatCrores(overview.nav_end)}</strong>
                        <span className="positive">
                          <ArrowUpRight size={14} />
                          {formatPercent(
                            overview.nav_end / overview.aum_start - 1,
                          )}
                        </span>
                        <span className="chart-period">
                          over {overview.simulation_days} simulation days
                        </span>
                      </div>

                      <div className="performance-chart">
                        <ResponsiveContainer width="100%" height="100%">
                          <AreaChart
                            data={performanceData}
                            margin={{
                              top: 12,
                              right: 8,
                              left: -16,
                              bottom: 0,
                            }}
                          >
                            <defs>
                              <linearGradient
                                id="performanceFill"
                                x1="0"
                                y1="0"
                                x2="0"
                                y2="1"
                              >
                                <stop
                                  offset="0%"
                                  stopColor="#6C8FF5"
                                  stopOpacity={0.27}
                                />
                                <stop
                                  offset="100%"
                                  stopColor="#6C8FF5"
                                  stopOpacity={0}
                                />
                              </linearGradient>
                            </defs>
                            <CartesianGrid
                              stroke="#202B3D"
                              strokeDasharray="3 5"
                              vertical={false}
                            />
                            <XAxis
                              dataKey="period"
                              axisLine={false}
                              tickLine={false}
                              tick={{
                                fill: '#7D8BA1',
                                fontSize: 11,
                              }}
                            />
                            <YAxis
                              axisLine={false}
                              tickLine={false}
                              tick={{
                                fill: '#7D8BA1',
                                fontSize: 11,
                              }}
                              tickFormatter={(value: number) =>
                                `₹${value.toFixed(0)}Cr`
                              }
                            />
                            <Tooltip
                              contentStyle={{
                                background: '#111C2D',
                                border: '1px solid #29364A',
                                borderRadius: 10,
                                color: '#E7EDF7',
                              }}
                              formatter={(value) => [
                                `₹${Number(value).toFixed(2)} Cr`,
                                'NAV',
                              ]}
                            />
                            <Area
                              type="monotone"
                              dataKey="value"
                              stroke="#7898FA"
                              strokeWidth={2.5}
                              fill="url(#performanceFill)"
                            />
                          </AreaChart>
                        </ResponsiveContainer>
                      </div>

                      <div className="chart-legend">
                        <span className="legend-line" />
                        Verified starting and ending NAV
                        <span className="chart-note">
                          Two reported data points
                        </span>
                      </div>
                    </div>

                    <div className="panel allocation-panel">
                      <div className="panel-heading">
                        <div>
                          <h2>Asset allocation</h2>
                          <p>Current simulated distribution</p>
                        </div>
                        <button
                          className="more-button"
                          aria-label="More options"
                        >
                          <MoreHorizontal size={19} />
                        </button>
                      </div>

                      <div className="allocation-chart">
                        <div className="allocation-donut">
                          <div className="donut-center">
                            <strong>100%</strong>
                            <span>Allocated</span>
                          </div>
                          <svg
                            viewBox="0 0 160 160"
                            className="donut-svg"
                          >
                            <circle
                              cx="80"
                              cy="80"
                              r="59"
                              fill="none"
                              stroke="#202B3D"
                              strokeWidth="17"
                            />
                            {(() => {
                              let offset = 0
                              const circumference = 2 * Math.PI * 59

                              return allocationData.map((item) => {
                                const length =
                                  (item.value / 100) * circumference

                                const circle = (
                                  <circle
                                    key={item.name}
                                    cx="80"
                                    cy="80"
                                    r="59"
                                    fill="none"
                                    stroke={item.color}
                                    strokeWidth="17"
                                    strokeDasharray={`${length} ${
                                      circumference - length
                                    }`}
                                    strokeDashoffset={-offset}
                                    transform="rotate(-90 80 80)"
                                  />
                                )

                                offset += length
                                return circle
                              })
                            })()}
                          </svg>
                        </div>
                      </div>

                      <div className="allocation-legend">
                        {allocationData.map((item) => (
                          <div
                            className="allocation-row"
                            key={item.name}
                          >
                            <span className="allocation-name">
                              <i style={{ background: item.color }} />
                              {item.name}
                            </span>
                            <strong>{item.value.toFixed(2)}%</strong>
                          </div>
                        ))}
                      </div>
                    </div>
                  </section>

                  <section className="lower-grid">
                    <div className="panel risk-panel">
                      <div className="panel-heading">
                        <div>
                          <h2>Risk &amp; compliance</h2>
                          <p>Verified simulation risk indicators</p>
                        </div>
                        <span className="healthy-badge">
                          <CheckCircle2 size={13} /> Compliance status
                        </span>
                      </div>

                      <div className="risk-metrics">
                        <div>
                          <span>Worst maximum drawdown</span>
                          <strong>
                            {formatPercent(
                              overview.performance.worst_max_dd,
                            )}
                          </strong>
                          <small>Across simulated accounts</small>
                        </div>
                        <div>
                          <span>Hard compliance breaches</span>
                          <strong>
                            {overview.compliance.eod_hard_breaches}
                          </strong>
                          <small>End-of-day checks</small>
                        </div>
                        <div>
                          <span>Unsuitable trades executed</span>
                          <strong>
                            {overview.compliance.unsuitable_trades_executed}
                          </strong>
                          <small>Execution control</small>
                        </div>
                      </div>

                      <div className="risk-footer">
                        <ShieldCheck size={16} />
                        <span>
                          {overview.compliance.account_days_audited.toLocaleString(
                            'en-IN',
                          )}{' '}
                          account-days audited. Cash never negative:{' '}
                          {overview.compliance.cash_never_negative
                            ? 'Yes'
                            : 'No'}
                          .
                        </span>
                      </div>
                    </div>

                    <div className="panel agents-panel">
                      <div className="panel-heading">
                        <div>
                          <h2>Execution gate summary</h2>
                          <p>Deterministic compliance and execution results</p>
                        </div>
                        <span className="live-indicator">
                          <i /> VERIFIED
                        </span>
                      </div>

                      <div className="agent-list">
                        <div className="agent-row">
                          <div className="agent-icon">
                            <CheckCircle2 size={16} />
                          </div>
                          <div className="agent-copy">
                            <strong>Approved baskets</strong>
                            <span>Passed execution gate</span>
                          </div>
                          <span className="agent-status">
                            {overview.gate.approved}
                          </span>
                        </div>

                        <div className="agent-row">
                          <div className="agent-icon">
                            <ShieldCheck size={16} />
                          </div>
                          <div className="agent-copy">
                            <strong>Rejected baskets</strong>
                            <span>Blocked by gate</span>
                          </div>
                          <span className="agent-status">
                            {overview.gate.rejected}
                          </span>
                        </div>

                        <div className="agent-row">
                          <div className="agent-icon">
                            <Activity size={16} />
                          </div>
                          <div className="agent-copy">
                            <strong>Forced sells</strong>
                            <span>Risk and liquidity controls</span>
                          </div>
                          <span className="agent-status">
                            {overview.gate.forced_sells}
                          </span>
                        </div>

                        <div className="agent-row">
                          <div className="agent-icon">
                            <Users size={16} />
                          </div>
                          <div className="agent-copy">
                            <strong>Human escalations</strong>
                            <span>Escalated cases</span>
                          </div>
                          <span className="agent-status">
                            {overview.gate.escalated_to_human}
                          </span>
                        </div>
                      </div>
                    </div>
                  </section>

                  <section className="panel activity-panel">
                    <div className="panel-heading">
                      <div>
                        <h2>Execution breakdown</h2>
                        <p>Executed baskets grouped by operation type</p>
                      </div>
                      <button
                        className="view-all-button"
                        onClick={() => setActivePage('Audit Trail')}
                      >
                        View audit trail <ArrowUpRight size={15} />
                      </button>
                    </div>

                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>OPERATION TYPE</th>
                            <th>EXECUTED BASKETS</th>
                            <th>STATUS</th>
                          </tr>
                        </thead>
                        <tbody>
                          {executionEntries.map(([tag, count]) => (
                            <tr key={tag}>
                              <td className="reference-cell">{tag}</td>
                              <td>{count.toLocaleString('en-IN')}</td>
                              <td>
                                <span className="table-status">
                                  <i />
                                  Reported by backend
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>

                  <section className="panel activity-panel">
                    <div className="panel-heading">
                      <div>
                        <h2>Audit integrity</h2>
                        <p>Simulation audit-chain summary</p>
                      </div>
                    </div>
                    <div className="risk-metrics">
                      <div>
                        <span>Audit entries</span>
                        <strong>
                          {overview.audit.entries.toLocaleString('en-IN')}
                        </strong>
                      </div>
                      <div>
                        <span>Simulation runtime</span>
                        <strong>
                          {overview.runtime_seconds.toFixed(2)}s
                        </strong>
                      </div>
                      <div>
                        <span>Withdrawal shortfalls</span>
                        <strong>{overview.gate.withdrawal_shortfalls}</strong>
                      </div>
                    </div>
                    <div className="risk-footer">
                      <ShieldCheck size={16} />
                      <span>
                        Audit chain head: {overview.audit.head.slice(0, 24)}...
                      </span>
                    </div>
                  </section>
                </>
              )}
            </>
          )}

          <footer className="footer">
            <span>
              YUBI AUTOPILOT <span className="footer-separator">·</span>{' '}
              PORTFOLIO SIMULATION
            </span>
            <span>
              Demo dashboard · Not connected to live financial accounts
            </span>
          </footer>
        </div>
      </main>
    </div>
  )
}

export default App
