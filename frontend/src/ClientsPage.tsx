import { useEffect, useMemo, useState } from 'react'
import {
  Search,
  Users,
  UserCheck,
  Wallet,
  ShieldCheck,
  ChevronDown,
} from 'lucide-react'

type Client = {
  client_id: string
  tolerance: number
  initial_aum: number
  max_risk_class: number
  minimum_rating: string
  max_issuer_weight: number
  sector_cap: number
  max_equity_weight: number
  max_low_rating_weight: number
  minimum_liquid_weight: number
  max_duration: number
  max_drawdown_limit: number
  excluded_sectors: string[]
  annualized_return: number
  annualized_volatility: number
  sharpe_ratio: number
  max_drawdown: number
  within_drawdown_limit: boolean
  costs_bps_of_initial_aum: number
}

const currency = (value: number) =>
  new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(value)

const percentage = (value: number) =>
  `${(value * 100).toFixed(2)}%`

const toleranceLabel = (value: number) => `Tolerance ${value}`

export default function ClientsPage() {
  const [clients, setClients] = useState<Client[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [riskFilter, setRiskFilter] = useState('All')
  const [statusFilter, setStatusFilter] = useState('All')

  useEffect(() => {
    let cancelled = false

    const loadClients = async () => {
      try {
        setLoading(true)
        setError('')

        const response = await fetch('/api/clients')

        if (!response.ok) {
          throw new Error(`Client API returned HTTP ${response.status}`)
        }

        const result = await response.json()

        // Accept either a direct array or an object containing "clients".
        const rows: Client[] = Array.isArray(result)
          ? result
          : result.clients ?? []

        if (!cancelled) setClients(rows)
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : 'Unable to load client data.',
          )
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadClients()

    return () => {
      cancelled = true
    }
  }, [])

  const riskOptions = useMemo(
    () => [...new Set(clients.map((client) => client.tolerance))].sort(
      (a, b) => a - b,
    ),
    [clients],
  )

  const filteredClients = useMemo(() => {
    return clients.filter((client) => {
      const query = search.trim().toLowerCase()

      const matchesSearch = client.client_id.toLowerCase().includes(query)

      const matchesRisk =
        riskFilter === 'All' || String(client.tolerance) === riskFilter

      const status = client.within_drawdown_limit
        ? 'Within drawdown limit'
        : 'Drawdown limit exceeded'

      const matchesStatus = statusFilter === 'All' || status === statusFilter

      return matchesSearch && matchesRisk && matchesStatus
    })
  }, [clients, search, riskFilter, statusFilter])

  const totalInitialAum = clients.reduce(
    (sum, client) => sum + client.initial_aum,
    0,
  )

  const withinLimitCount = clients.filter(
    (client) => client.within_drawdown_limit,
  ).length

  const outsideLimitCount = clients.length - withinLimitCount

  return (
    <div className="clients-page-content">
      <div className="clients-heading">
        <div>
          <span className="clients-eyebrow">CLIENT PORTFOLIO MANAGEMENT</span>
          <h1>Clients</h1>
          <p>
            Review simulated client mandates, risk constraints and account
            performance.
          </p>
        </div>
        <div className="clients-period">504-day simulation</div>
      </div>

      <div className="clients-notice">
        <ShieldCheck size={19} />
        <div>
          <strong>Deterministic simulation data</strong>
          <p>
            Client IDs and metrics come from the local simulation. No real
            customer information or financial accounts are connected.
          </p>
        </div>
        <span>SANDBOX</span>
      </div>

      {loading && (
        <div className="clients-loading">
          Loading client data from the backend...
        </div>
      )}

      {error && (
        <div className="clients-error">
          <strong>Could not load client data.</strong>
          <p>{error}</p>
          <p>Check that the backend API is running at 127.0.0.1:8000.</p>
        </div>
      )}

      {!loading && !error && (
        <>
          <div className="clients-stats">
            <div className="clients-stat-card">
              <div className="clients-stat-label">
                <Users size={16} /> Total clients
              </div>
              <strong>{clients.length}</strong>
              <small>Simulated client accounts</small>
            </div>

            <div className="clients-stat-card">
              <div className="clients-stat-label">
                <UserCheck size={16} /> Within drawdown limit
              </div>
              <strong>{withinLimitCount}</strong>
              <small>Accounts within their mandate limit</small>
            </div>

            <div className="clients-stat-card">
              <div className="clients-stat-label">
                <Wallet size={16} /> Initial client AUM
              </div>
              <strong>{currency(totalInitialAum)}</strong>
              <small>Combined starting account value</small>
            </div>

            <div className="clients-stat-card">
              <div className="clients-stat-label">
                <ShieldCheck size={16} /> Outside drawdown limit
              </div>
              <strong>{outsideLimitCount}</strong>
              <small>Accounts outside their mandate limit</small>
            </div>
          </div>

          <section className="clients-table-panel">
            <div className="clients-table-heading">
              <div>
                <h2>Client directory</h2>
                <p>
                  Search anonymised client IDs and review actual risk and
                  performance metrics.
                </p>
              </div>
              <span>{filteredClients.length} clients shown</span>
            </div>

            <div className="clients-filters">
              <div className="clients-search">
                <Search size={17} />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search by client ID..."
                />
              </div>

              <label className="clients-select-wrap">
                <select
                  value={riskFilter}
                  onChange={(event) => setRiskFilter(event.target.value)}
                >
                  <option value="All">All tolerance levels</option>
                  {riskOptions.map((value) => (
                    <option value={String(value)} key={value}>
                      {toleranceLabel(value)}
                    </option>
                  ))}
                </select>
                <ChevronDown size={15} />
              </label>

              <label className="clients-select-wrap">
                <select
                  value={statusFilter}
                  onChange={(event) => setStatusFilter(event.target.value)}
                >
                  <option value="All">All drawdown statuses</option>
                  <option value="Within drawdown limit">
                    Within drawdown limit
                  </option>
                  <option value="Drawdown limit exceeded">
                    Drawdown limit exceeded
                  </option>
                </select>
                <ChevronDown size={15} />
              </label>
            </div>

            <div className="clients-table-scroll">
              <table className="clients-table">
                <thead>
                  <tr>
                    <th>CLIENT ID</th>
                    <th>TOLERANCE</th>
                    <th>INITIAL AUM</th>
                    <th>ANNUALISED RETURN</th>
                    <th>MAX DRAWDOWN</th>
                    <th>SHARPE RATIO</th>
                    <th>MANDATE STATUS</th>
                  </tr>
                </thead>

                <tbody>
                  {filteredClients.map((client) => (
                    <tr key={client.client_id}>
                      <td>
                        <div className="clients-name">{client.client_id}</div>
                        <div className="clients-email">
                          Synthetic simulation account
                        </div>
                      </td>

                      <td>
                        <span className="clients-risk moderate">
                          {toleranceLabel(client.tolerance)}
                        </span>
                      </td>

                      <td className="clients-value">
                        {currency(client.initial_aum)}
                      </td>

                      <td>
                        <span
                          className={
                            client.annualized_return >= 0
                              ? 'portfolio-green'
                              : ''
                          }
                        >
                          {percentage(client.annualized_return)}
                        </span>
                      </td>

                      <td>
                        {percentage(client.max_drawdown)}
                        <div className="clients-email">
                          Limit: {percentage(client.max_drawdown_limit)}
                        </div>
                      </td>

                      <td>{client.sharpe_ratio.toFixed(3)}</td>

                      <td>
                        <span
                          className={`clients-status ${
                            client.within_drawdown_limit
                              ? 'active'
                              : 'under-review'
                          }`}
                        >
                          <i />
                          {client.within_drawdown_limit
                            ? 'Within limit'
                            : 'Limit exceeded'}
                        </span>
                      </td>
                    </tr>
                  ))}

                  {filteredClients.length === 0 && (
                    <tr>
                      <td colSpan={7} className="clients-empty">
                        No clients match your search or selected filters.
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