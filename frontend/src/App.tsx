import { useEffect, useRef, useState, type FormEvent } from "react"
import { createRoot } from "react-dom/client"
import { api, RequestError, type Account } from "./api"
import { Incidents } from "./Incidents"
import { Report } from "./Report"
import { Workbench } from "./Workbench"
import { Approvals, LicenceReviews } from "./Review"
import "./style.css"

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
  const [page, setPage] = useState("report")
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState("")
  const [caseId, setCaseId] = useState("TKT-101")

  const active = useRef<Account | null>(null)

  function enter(account: Account | null) {
    active.current = account
    setUser(account)
    const safety = account?.role === "Admin" && account.permissions.includes("safety_team")
    setPage(safety || account?.permissions.includes("support") ? "work"
      : account?.permissions.includes("compliance") ? "licences"
      : account?.permissions.some(grant => ["refund_approval", "trust_and_safety_lead"].includes(grant)) ? "approvals"
      : account ? "profile" : "report")
    setCaseId("TKT-101")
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

  const support = !!user?.permissions.includes("support")
  const safety = user?.role === "Admin" && user.permissions.includes("safety_team")
  const compliance = user?.role === "Admin" && user.permissions.includes("compliance")
  const approvals = support || safety || (user?.role === "Admin"
    && user.permissions.some(grant => ["refund_approval", "trust_and_safety_lead"].includes(grant)))
  // List implemented screens only, using the same grants as the content below.
  const destinations = [
    { id: "work", label: "Workbench", allowed: support || safety },
    { id: "incidents", label: "Incidents", allowed: support && user?.role === "Support Agent" },
    { id: "licences", label: "Licence reviews", allowed: compliance },
    { id: "approvals", label: "Approvals", allowed: approvals },
    { id: "report", label: "Rider report", allowed: !user || support },
  ].filter(destination => destination.allowed)
  const available = (id: string) => destinations.some(destination => destination.id === id)
  return <div className="app-shell">
    <header className="sidebar">
      <strong className="brand"><svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
        <rect width="34" height="34" rx="10" fill="#065f55"/>
        <path d="M9 24V14Q9 10 13 10H21Q26 10 25 15Q25 18 21 18H15L23 25" fill="none" stroke="white" strokeWidth="3" strokeLinecap="round"/>
        <circle cx="9" cy="24" r="3.5" fill="#aeef88"/>
      </svg>RideDesk</strong>
      {!loading && <nav aria-label="Main" className="sidebar-nav">
        {destinations.map(({ id, label }) =>
          <button key={id} aria-current={page === id} className="sidebar-tab"
            onClick={() => setPage(id)}>{label}</button>)}
        {/* Show account actions after the destinations available to this role. */}
        <div className="sidebar-account">
          {user && <button aria-current={page === "profile"} onClick={() => setPage("profile")}>{user.role} · {user.account_id}</button>}
          {user ? <button className="outline" onClick={logout}>Sign out</button> :
            <button className="outline" aria-current={page === "login"} onClick={() => setPage("login")}>Sign in</button>}
        </div>
      </nav>}
    </header>
    <main>
      {notice && <p role="alert">{notice}</p>}
      {loading && <p role="status">Checking session…</p>}
      <div hidden={loading} key={user?.account_id ?? "public"}>
        {!user && page === "login" && <Login onLogin={enter} />}
        {page === "report" && available("report") && <Report operator={!!support}
          onSubmitted={setCaseId} />}
        {page === "work" && available(page) &&
          <Workbench initialCase={caseId} support={support} safety={safety}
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
          {!destinations.some(item => item.id !== "report") && <p>Your operational views are not available in this prototype yet.</p>}
        </section>}
      </div>
    </main>
  </div>
}

createRoot(document.getElementById("root")!).render(<App />)
