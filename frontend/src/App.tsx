import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react"
import { createRoot } from "react-dom/client"
import { api, selectRegion, RequestError, type Account } from "./api"
import { Audit } from "./Audit"
import { DriverTrips } from "./Driver"
import { Incidents, incidentCities } from "./Incidents"
import { Report } from "./Report"
import { ChatAccess, PageChat } from "./workbench/PageChat"
import { Workbench } from "./workbench/Workbench"
import { Approvals } from "./Approvals"
import { LicenceReviews } from "./LicenceReviews"
import "./style.css"

function Brand() {
  return <strong className="brand"><svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
    <rect width="34" height="34" rx="10" fill="#065f55"/>
    <path d="M9 24V14Q9 10 13 10H21Q26 10 25 15Q25 18 21 18H15L23 25" fill="none" stroke="white" strokeWidth="3" strokeLinecap="round"/>
    <circle cx="9" cy="24" r="3.5" fill="#aeef88"/>
  </svg>RideDesk</strong>
}

function Login({ onLogin }: { onLogin: (user: Account) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setBusy(true)
    setError("")
    try {
      await api("/auth/login", Object.fromEntries(data))
      // Read grants from the server instead of inferring a role from an account ID.
      onLogin(await api<Account>("/auth/me"))
    } catch (err) {
      setError(err instanceof RequestError && err.status === 401
        ? "Check your account ID and password." : "Sign-in unavailable. Check the local service.")
    } finally {
      setBusy(false)
    }
  }
  return <div className="panel login-card">
    <div className="login-map">
      <img src="/login-route.webp" alt="" width="1161" height="1354" />
      <Brand />
    </div>
    <form onSubmit={submit}>
      <h1>Sign in</h1>
      <p>Use your assigned account.</p>
      <label>Account ID<input name="account_id" autoComplete="username" required maxLength={64} /></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={256} /></label>
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
    </form>
  </div>
}

function availablePages(user: Account) {
  const admin = user.role === "Admin"
  const support = user.permissions.includes("support")
  const safety = admin && user.permissions.includes("safety_team")
  // The same ordered list drives the landing page and top navigation. The API still checks every request.
  return [
    { id: "report", label: "Rider report", allowed: user.permissions.includes("report_issue") },
    { id: "work", label: "Workbench", allowed: support || safety },
    { id: "incidents", label: "Incidents", allowed: incidentCities(user).length > 0 },
    { id: "licences", label: "Licence reviews", allowed: admin && user.permissions.includes("compliance") },
    { id: "approvals", label: "Approvals", allowed: support || safety || (admin && user.permissions.some(
      grant => grant === "refund_approval" || grant === "trust_and_safety_lead")) },
    { id: "audit", label: "Audit", allowed: admin && user.permissions.includes("audit") },
  ].filter(page => page.allowed)
}

function App() {
  const [darkMode, setDarkMode] = useState(() => {
    try { return localStorage.getItem("ridedesk-theme") !== "light" }
    catch { return true }
  })

  useLayoutEffect(() => {
    const theme = darkMode ? "dark" : "light"
    document.documentElement.style.colorScheme = theme
    document.documentElement.dataset.theme = theme
    try { localStorage.setItem("ridedesk-theme", theme) }
    catch { /* Keep the current theme when browser storage is disabled. */ }
  }, [darkMode])

  const [user, setUser] = useState<Account | null>(null)
  const [incidentTicket, setIncidentTicket] = useState("")
  const [page, setPage] = useState("login")
  const [loading, setLoading] = useState(true)
  const [region, setRegion] = useState("")
  function changeRegion(value: string) {
    setIncidentTicket("")
    selectRegion(value)
    setRegion(value)
  }
  const [notice, setNotice] = useState("")

  const active = useRef<Account | null>(null)

  function enter(account: Account | null) {
    changeRegion("")
    active.current = account
    setUser(account)
    setPage(account ? (account.role === "Driver" ? "driver" : availablePages(account)[0]?.id ?? "profile") : "login")
    setNotice("")
  }

  useEffect(() => {
    // Revalidate on reload and when returning from another tab or browser history.
    let check = 0
    async function refresh() {
      const id = ++check
      try {
        const account = await api<Account>("/auth/me")
        if (id === check && JSON.stringify(active.current) !== JSON.stringify(account)) enter(account)
      } catch (err) {
        if (id !== check) return
        if (active.current) enter(null)
        if (!(err instanceof RequestError && err.status === 401)) setNotice("Unable to verify your session.")
      } finally {
        if (id === check) setLoading(false)
      }
    }
    function expired() {
      enter(null)
      setNotice("Your session ended. Sign in again to access your workspace.")
    }
    function visible() {
      if (document.hidden) { check++; setLoading(true) }
      else void refresh()
    }
    void refresh()
    window.addEventListener("session-ended", expired)
    document.addEventListener("visibilitychange", visible)
    return () => {
      check++
      window.removeEventListener("session-ended", expired)
      document.removeEventListener("visibilitychange", visible)
    }
  }, [])

  async function logout() {
    setLoading(true)
    try {
      await api("/auth/logout", {})
      enter(null)
    } catch (err) {
      if (err instanceof RequestError && err.status === 401) enter(null)
      else setNotice("Sign-out failed. Please retry before leaving this device.")
    } finally {
      setLoading(false)
    }
  }

  if (!user) return <main className="login-page">
    {notice && <p className="narrow" role="alert">{notice}</p>}
    {loading ? <p role="status">Checking session…</p> : <Login onLogin={enter} />}
  </main>

  const driver = user.role === "Driver"
  const ownTrips = user.permissions.includes("own_trips")
  const ownEarnings = user.permissions.includes("own_earnings")
  const destinations = availablePages(user)
  const available = (id: string) => destinations.some(destination => destination.id === id)
  return <div className="app-shell">
    <header className="topbar">
      <Brand />
      {!loading && ["work", "incidents", "licences", "approvals", "audit"].includes(page) &&
        <label className="region-picker">
          <select title={region === "NYC" ? "New York time (ET)" : "Bengaluru time (IST)"} aria-label="Region" value={region} onChange={event => changeRegion(event.target.value)}>
            <option value="">All accessible regions</option>
            {["Bengaluru", "NYC"].map(city => {
              const allowed = page !== "incidents" || incidentCities(user).some(item => item === city)
              return allowed || region === city ? <option key={city} disabled={!allowed}>{city}</option> : null
            })}
            {(page !== "incidents" || region === "Unknown") && <option value="Unknown">Unassigned / local</option>}
          </select>
        </label>}
      {!loading && <nav aria-label="Main" className="topbar-nav">
        {destinations.map(({ id, label }) =>
          <button key={id} aria-current={page === id} className="topbar-tab"
            onClick={() => { setIncidentTicket(""); setPage(id) }}>{label}</button>)}
        {available("audit") && import.meta.env.VITE_GRAFANA !== "0" &&
          <button className="topbar-tab" title="Open Grafana in a new tab" onClick={() => window.open(
            "http://127.0.0.1:3300/d/ridedesk-operations/operations" + (region ? "?var-region=" + region : ""), "_blank", "noopener,noreferrer"
          )}>Metrics</button>}
        {/* Show account actions after the destinations available to this role. */}
        <div className="topbar-account">
          {driver ? <span className="topbar-identity">{user.role} · {user.account_id}</span>
            : <button aria-current={page === "profile"} onClick={() => setPage("profile")}>{user.role} · {user.account_id}</button>}
          <button className="theme-toggle" role="switch" aria-checked={darkMode}
            onClick={() => setDarkMode(current => !current)}>Dark mode</button>
          <button className="outline" onClick={logout}>Sign out</button>
        </div>
      </nav>}
    </header>
    <main className={["work", "incidents", "driver", "audit", "licences"].includes(page) ? "workbench-main" : undefined}>
      {notice && <p role="alert">{notice}</p>}
      {loading && <p role="status">Checking session…</p>}
      <div hidden={loading} key={user.account_id + ":" + region}>
        <ChatAccess.Provider value={!loading && (available("work") || ((page === "licences" || page === "incidents") && available(page))) ? (user.role === "Admin" ? "admin" : "support") : null}>
        {page === "report" && available("report") && <Report />}
        {page === "driver" && ownTrips && <DriverTrips canReadEarnings={ownEarnings} />}
        {page === "work" && available(page) &&
          <Workbench canReclassify={user.permissions.includes("safety_team")} initialTicket={incidentTicket} adminId={user.role === "Admin" ? user.account_id : undefined}
            canRevealPhone={!!user?.permissions.includes("phone_unmask")} />}
        {page === "licences" && available(page) &&
          <LicenceReviews region={region} canReveal={!!user?.permissions.includes("licence_unmask")} />}
        {page === "approvals" && available(page) && user && <Approvals account={user} />}
        {page === "incidents" && available("incidents") && <Incidents canAssign={user.role === "Admin" && user.permissions.includes("support")} openTicket={id => {
          setIncidentTicket(id)
          setPage("work")
        }} />}
        {page === "audit" && available("audit") && <Audit />}
        {page === "profile" && user && <section className="panel narrow">
          {user.role !== "Admin" && <PageChat title="Account" summary={`Your ${user.role} account has ${user.permissions.length} assigned permissions.`}
            next="Check Assigned permissions here to see which tools you can use." />}
          <h1>{user.role} account</h1>
          <p>Signed in as {user.account_id}</p>
          <h2>Assigned permissions</h2>
          <ul>{user.permissions.map(grant => <li key={grant}>{grant.replaceAll("_", " ")}</li>)}</ul>
          {!destinations.length && <p>Your operational views are not available in this prototype yet.</p>}
        </section>}
        </ChatAccess.Provider>
      </div>
    </main>
  </div>
}

createRoot(document.getElementById("root")!).render(<App />)
