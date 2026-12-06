import { useEffect, useMemo, useState } from 'react'
import {
  BriefcaseBusiness,
  Search,
  SlidersHorizontal,
  Wallet,
  RefreshCw,
  ChevronDown,
  ShieldCheck,
} from 'lucide-react'

type Holding = {
  instrument_id: string
  instrument_name: string
  asset_class: string
  units: number
  price: number
  market_value: number
  weight: number
  rating?: string
  duration?: number
}

type Portfolio = {
  client_id: string
  nav: number
  cash: number
  holdings_count: number
  holdings: Holding[]
  version: number
  costs: number
  turnover_events: number
  derisk_active: boolean
  derisk_pending: boolean
}

type Allocation = {
  asset_class: string
  value: number
  weight: number
}

type PortfolioResponse = {
  portfolios: Portfolio[]
  allocation: Allocation[]
  total_nav: number
  count: number
}

const currency = (value: number) =>
  new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(value)

const number = (value: number) =>
  new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 2,
  }).format(value)

const assetColors: Record<string, string> = {
  EQUITY: '#7898fa',
  GOVT: '#35b8a5',
  CORP: '#63a6cf',
  GOLD: '#e7b85c',
  LIQUID: '#8795a9',
  CASH: '#a5adba',
}

const assetLabel = (assetClass: string) => {
  const labels: Record<string, string> = {
    GOVT: 'Government bonds',
    CORP: 'Corporate bonds',
    EQUITY: 'Equity',
    GOLD: 'Gold',
    LIQUID: 'Liquid assets',
    CASH: 'Cash',
  }

  return labels[assetClass] ?? assetClass
}

const getPortfolioStatus = (portfolio: Portfolio) => {
  if (portfolio.derisk_active) return 'De-risk active'
  if (portfolio.derisk_pending) return 'De-risk pending'
  return 'No de-risk flag'
}

function PortfolioPage() {
  const [data, setData] = useState<PortfolioResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [riskFilter, setRiskFilter] = useState('All')
  const [statusFilter, setStatusFilter] = useState('All')

  useEffect(() => {
    let cancelled = false

    const loadPortfolios = async () => {
      try {
        setLoading(true)
        setError('')

        const response = await fetch('/api/portfolios')

        if (!response.ok) {
          throw new Error(`Portfolio API returned HTTP ${response.status}`)
        }

        const result = await response.json()

        // Accept either a direct array or the documented API response object.
        const portfolios = Array.isArray(result)
          ? result
          : result.portfolios ?? []

        const normalized: PortfolioResponse = {
          portfolios,
          allocation: Array.isArray(result.allocation)
            ? result.allocation
            : [],
          total_nav: Number(result.total_nav ?? 0),
          count: Number(result.count ?? portfolios.length),
        }

        if (!cancelled) setData(normalized)
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : 'Unable to load portfolios.',
          )
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadPortfolios()

    return () => {
      cancelled = true
    }
  }, [])

  const portfolios = data?.portfolios ?? []

  const toleranceOptions = useMemo(() => {
    return [...new Set(portfolios.map((portfolio) => String(
      (portfolio as Portfolio & { tolerance?: number }).tolerance ?? '',
    )).filter(Boolean))].sort()
  }, [portfolios])

  const filteredPortfolios = useMemo(() => {
    return portfolios.filter((portfolio) => {
      const query = search.trim().toLowerCase()

      const matchesSearch =
        portfolio.client_id.toLowerCase().includes(query) ||
        portfolio.holdings.some((holding) =>
          holding.instrument_name.toLowerCase().includes(query) ||
          holding.instrument_id.toLowerCase().includes(query),
        )

      const status = getPortfolioStatus(portfolio)
      const matchesStatus = statusFilter === 'All' || status === statusFilter

      // Risk tolerance is not part of the portfolio response. The filter
      // is therefore intentionally not used to invent a risk classification.
      const matchesRisk = riskFilter === 'All'

      return matchesSearch && matchesStatus && matchesRisk
    })
  }, [portfolios, search, riskFilter, statusFilter])

  const totalNav = data?.total_nav ??
    portfolios.reduce((sum, portfolio) => sum + portfolio.nav, 0)

  const totalCash = portfolios.reduce(
    (sum, portfolio) => sum + portfolio.cash,
    0,
  )

  const totalHoldingsValue = portfolios.reduce(
    (sum, portfolio) =>
      sum + portfolio.holdings.reduce(
        (holdingSum, holding) => holdingSum + holding.market_value,
        0,
      ),
    0,
  )

  const activeDeriskCount = portfolios.filter(
    (portfolio) => portfolio.derisk_active,
  ).length

  const allocation = data?.allocation ?? []

  return (
    <div className="portfolio-page">
      <div className="portfolio-notice">
        <ShieldCheck size={18} />
        <div>
          <strong>Deterministic portfolio simulation</strong>
          <span>
            Values are retrieved from the local Yubi simulation API. No real
            investment accounts are connected.
          </span>
        </div>
        <span className="portfolio-demo-tag">SANDBOX</span>
      </div>

      {loading && (
        <div className="portfolio-loading">Loading portfolio data from the backend...</div>
      )}

      {error && (
        <div className="portfolio-error">
          <strong>Could not load portfolio data.</strong>
          <span>{error}</span>
          <span>Check that the backend API is running at 127.0.0.1:8000.</span>
        </div>
      )}

      {!loading && !error && data && (
        <>
          <section className="portfolio-summary">
            <div className="portfolio-stat">
              <div className="portfolio-stat-label">
                <Wallet size={16} /> Total portfolio NAV
              </div>
              <strong>{currency(totalNav)}</strong>
              <span>Across {portfolios.length} simulated accounts</span>
            </div>

            <div className="portfolio-stat">
              <div className="portfolio-stat-label">
                <BriefcaseBusiness size={16} /> Invested holdings
              </div>
              <strong>{currency(totalHoldingsValue)}</strong>
              <span>Market value of current holdings</span>
            </div>

            <div className="portfolio-stat">
              <div className="portfolio-stat-label">
                <Wallet size={16} /> Cash balance
              </div>
              <strong>{currency(totalCash)}</strong>
              <span>Cash held across simulated accounts</span>
            </div>

            <div className="portfolio-stat">
              <div className="portfolio-stat-label">
                <RefreshCw size={16} /> Active de-risking
              </div>
              <strong>{activeDeriskCount}</strong>
              <span>Accounts with de-risking active</span>
            </div>
          </section>

          <section className="portfolio-allocation panel">
            <div className="panel-heading">
              <div>
                <h2>Portfolio allocation overview</h2>
                <p>Actual aggregate allocation from the simulation</p>
              </div>
            </div>

            <div className="allocation-bars">
              {allocation.map((item) => (
                <div className="allocation-bar-row" key={item.asset_class}>
                  <span>{assetLabel(item.asset_class)}</span>
                  <div className="allocation-track">
                    <i
                      style={{
                        width: `${Math.max(0, Math.min(100, item.weight))}%`,
                        background: assetColors[item.asset_class] ?? '#8795a9',
                      }}
                    />
                  </div>
                  <strong>{number(item.weight)}%</strong>
                </div>
              ))}

              {allocation.length === 0 && (
                <p>No allocation data was returned by the API.</p>
              )}
            </div>
          </section>

          <section className="panel portfolio-table-panel">
            <div className="portfolio-table-heading">
              <div>
                <h2>Client portfolios</h2>
                <p>
                  Actual account NAV, holdings, cash and de-risking state
                </p>
              </div>
              <span className="portfolio-count">
                {filteredPortfolios.length} portfolios shown
              </span>
            </div>

            <div className="portfolio-filters">
              <div className="portfolio-search">
                <Search size={16} />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search client ID or holding..."
                />
              </div>

              <label className="portfolio-filter">
                <SlidersHorizontal size={15} />
                <select
                  value={riskFilter}
                  onChange={(event) => setRiskFilter(event.target.value)}
                >
                  <option value="All">Risk profile: not supplied</option>
                  {toleranceOptions.map((value) => (
                    <option value={value} key={value}>
                      Tolerance {value}
                    </option>
                  ))}
                </select>
                <ChevronDown size={14} />
              </label>

              <label className="portfolio-filter">
                <select
                  value={statusFilter}
                  onChange={(event) => setStatusFilter(event.target.value)}
                >
                  <option value="All">All de-risking states</option>
                  <option value="De-risk active">De-risk active</option>
                  <option value="De-risk pending">De-risk pending</option>
                  <option value="No de-risk flag">No de-risk flag</option>
                </select>
                <ChevronDown size={14} />
              </label>
            </div>

            <div className="table-wrap">
              <table className="portfolio-table">
                <thead>
                  <tr>
                    <th>CLIENT ID</th>
                    <th>PORTFOLIO NAV</th>
                    <th>CASH</th>
                    <th>HOLDINGS</th>
                    <th>ASSET MIX</th>
                    <th>DE-RISKING STATE</th>
                  </tr>
                </thead>

                <tbody>
                  {filteredPortfolios.map((portfolio) => {
                    const status = getPortfolioStatus(portfolio)
                    const invested = portfolio.holdings.reduce(
                      (sum, holding) => sum + holding.market_value,
                      0,
                    )

                    const mix = Object.values(
                      portfolio.holdings.reduce<Record<string, number>>(
                        (acc, holding) => {
                          acc[holding.asset_class] =
                            (acc[holding.asset_class] ?? 0) +
                            holding.market_value
                          return acc
                        },
                        {},
                      ),
                    )

                    const mixTotal = mix.reduce((sum, value) => sum + value, 0)

                    return (
                      <tr key={portfolio.client_id}>
                        <td>
                          <div className="portfolio-client-cell">
                            <strong>{portfolio.client_id}</strong>
                            <span>Simulation account</span>
                          </div>
                        </td>

                        <td className="portfolio-value-cell">
                          {currency(portfolio.nav)}
                        </td>

                        <td>{currency(portfolio.cash)}</td>

                        <td>
                          <strong>{portfolio.holdings_count}</strong>
                          <span className="asset-mix-label">
                            {number(invested)} invested
                          </span>
                        </td>

                        <td>
                          <div className="mini-allocation">
                            {portfolio.holdings.reduce<Record<string, number>>(
                              (acc, holding) => {
                                acc[holding.asset_class] =
                                  (acc[holding.asset_class] ?? 0) +
                                  holding.market_value
                                return acc
                              },
                              {},
                            ) &&
                              Object.entries(
                                portfolio.holdings.reduce<Record<string, number>>(
                                  (acc, holding) => {
                                    acc[holding.asset_class] =
                                      (acc[holding.asset_class] ?? 0) +
                                      holding.market_value
                                    return acc
                                  },
                                  {},
                                ),
                              ).map(([assetClass, value]) => (
                                <i
                                  key={assetClass}
                                  title={`${assetLabel(assetClass)}: ${number(
                                    mixTotal > 0 ? (value / mixTotal) * 100 : 0,
                                  )}%`}
                                  style={{
                                    width: `${
                                      mixTotal > 0 ? (value / mixTotal) * 100 : 0
                                    }%`,
                                    background:
                                      assetColors[assetClass] ?? '#8795a9',
                                  }}
                                />
                              ))}
                          </div>
                          <span className="asset-mix-label">
                            {portfolio.holdings.length} instruments
                          </span>
                        </td>

                        <td>
                          <span
                            className={`portfolio-status ${
                              portfolio.derisk_active
                                ? 'rebalance'
                                : portfolio.derisk_pending
                                  ? 'rebalance'
                                  : 'balanced'
                            }`}
                          >
                            <i />
                            {status}
                          </span>
                        </td>
                      </tr>
                    )
                  })}

                  {filteredPortfolios.length === 0 && (
                    <tr>
                      <td colSpan={6} className="portfolio-empty">
                        No portfolios match your search or filters.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  )
}

export default PortfolioPage
