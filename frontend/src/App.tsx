import { useEffect, useRef, useState, type FormEvent } from "react"
import { createRoot } from "react-dom/client"
import { api, RequestError, type Account } from "./api"
import { DriverTrips } from "./Driver"
import { Incidents } from "./Incidents"
import { Report } from "./Report"
import { Workbench } from "./Workbench"
import { Approvals, LicenceReviews } from "./Review"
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
  return <form className="panel narrow" onSubmit={submit}>
    <Brand />
    <h1>Sign in</h1>
    <p>Use your assigned account to open your workspace.</p>
    <label>Account ID<input name="account_id" autoComplete="username" required maxLength={64} /></label>
    <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={256} /></label>
    {error && <p role="alert">{error}</p>}
    <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
  </form>
}

function App() {
  const [user, setUser] = useState<Account | null>(null)
  const [page, setPage] = useState("login")
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState("")

  const active = useRef<Account | null>(null)

  function enter(account: Account | null) {
    active.current = account
    setUser(account)
    const adminWorkbench = account?.role === "Admin" && account.permissions.some(grant =>
      grant === "safety_team" || grant === "support")
    setPage(account?.permissions.includes("report_issue") ? "report"
      : account?.role === "Driver" ? "driver"
      : adminWorkbench || (account?.role === "Support Agent" && account.permissions.includes("support")) ? "work"
      : account?.permissions.includes("compliance") ? "licences"
      : account?.permissions.some(grant => ["refund_approval", "trust_and_safety_lead"].includes(grant)) ? "approvals"
      : account ? "profile" : "login")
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

  const support = user.role === "Support Agent" && user.permissions.includes("support")
  const safety = user?.role === "Admin" && user.permissions.includes("safety_team")
  const compliance = user?.role === "Admin" && user.permissions.includes("compliance")
  const approvals = user.permissions.includes("support") || safety || (user?.role === "Admin"
    && user.permissions.some(grant => ["refund_approval", "trust_and_safety_lead"].includes(grant)))
  const driver = user.role === "Driver"
  const ownTrips = user.permissions.includes("own_trips")
  const ownEarnings = user.permissions.includes("own_earnings")
  // List implemented screens only, using the same grants as the content below.
  const destinations = [
    { id: "work", label: "Workbench", allowed: support || safety || (user.role === "Admin" && user.permissions.includes("support")) },
    { id: "incidents", label: "Incidents", allowed: support && user?.role === "Support Agent" },
    { id: "licences", label: "Licence reviews", allowed: compliance },
    { id: "approvals", label: "Approvals", allowed: approvals },
    { id: "report", label: "Rider report", allowed: user.permissions.includes("report_issue") },
  ].filter(destination => destination.allowed)
  const available = (id: string) => destinations.some(destination => destination.id === id)
  return <div className="app-shell">
    <header className="sidebar">
      <Brand />
      {!loading && <nav aria-label="Main" className="sidebar-nav">
        {destinations.map(({ id, label }) =>
          <button key={id} aria-current={page === id} className="sidebar-tab"
            onClick={() => setPage(id)}>{label}</button>)}
        {/* Show account actions after the destinations available to this role. */}
        <div className="sidebar-account">
          {driver ? <span className="sidebar-identity">{user.role} · {user.account_id}</span>
            : <button aria-current={page === "profile"} onClick={() => setPage("profile")}>{user.role} · {user.account_id}</button>}
          <button className="outline" onClick={logout}>Sign out</button>
        </div>
      </nav>}
    </header>
    <main className={page === "work" || page === "driver" ? "workbench-main" : undefined}>
      {notice && <p role="alert">{notice}</p>}
      {loading && <p role="status">Checking session…</p>}
      <div hidden={loading} key={user.account_id}>
        {page === "report" && available("report") && <Report />}
        {page === "driver" && ownTrips && <DriverTrips canReadEarnings={ownEarnings} />}
        {page === "work" && available(page) &&
          <Workbench admin={user.role === "Admin"}
            canRevealPhone={!!user?.permissions.includes("phone_unmask")} />}
        {page === "licences" && available(page) &&
          <LicenceReviews canReveal={!!user?.permissions.includes("licence_unmask")} />}
        {page === "approvals" && available(page) && user && <Approvals account={user} />}
        {page === "incidents" && available("incidents") && <Incidents />}
        {page === "profile" && user && <section className="panel narrow">
          <h1>{user.role} account</h1>
          <p>Signed in as {user.account_id}</p>
          <h2>Assigned permissions</h2>
          <ul>{user.permissions.map(grant => <li key={grant}>{grant.replaceAll("_", " ")}</li>)}</ul>
          {!destinations.length && <p>Your operational views are not available in this prototype yet.</p>}
        </section>}
      </div>
    </main>
  </div>
}

createRoot(document.getElementById("root")!).render(<App />)
