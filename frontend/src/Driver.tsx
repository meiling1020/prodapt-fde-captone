import { useEffect, useState } from "react"
import { api, RequestError } from "./api"
import { TicketTimestamp } from "./TicketTable"

type Trip = {
  trip_id: string
  pickup_zone: string | null
  dropoff_zone: string | null
  pickup_time: string
  dropoff_time: string
}

type Earning = { earning_id: string; trip_id: string; amount: string; currency: string }

export function DriverTrips({ canReadEarnings }: { canReadEarnings: boolean }) {
  const query = new URLSearchParams(window.location.search)
  const tripRef = query.get("trip")
  const earningRef = tripRef === null ? query.get("earning") : null
  const earnings = useDriverRecords<Earning>("earnings", earningRef, canReadEarnings)
  const linkedTrip = earningRef === null ? null : earnings.rows?.[0]?.trip_id
  const trips = useDriverRecords<Trip>("trips", tripRef ?? linkedTrip ?? null,
    earningRef === null || linkedTrip !== undefined)
  const earningDetailError = canReadEarnings ? earnings.error : "Record unavailable."
  const error = trips.error || (earningRef !== null ? earningDetailError : "")
  const title = canReadEarnings ? "My trips and earnings" : "My trips"

  // Use trip IDs to attach recorded earnings and keep trips with no matching entry.
  const byTrip = new Map<string, Earning[]>()
  for (const earning of earnings.rows ?? []) {
    const entries = byTrip.get(earning.trip_id) ?? []
    entries.push(earning)
    byTrip.set(earning.trip_id, entries)
  }

  return <section className="panel driver-records" aria-labelledby="driver-trips-title">
    <h1 id="driver-trips-title">{title}</h1>
    {(tripRef !== null || earningRef !== null) && <p><a href={window.location.pathname}>Back to all trips</a></p>}
    {!error && trips.rows && <DriverSummary trips={trips.rows} earningsByTrip={byTrip}
      showEarnings={canReadEarnings} earningsStatus={earnings.error ? "Unavailable" : earnings.rows === null ? "Loading…" : ""} />}
    {error ? <p role="alert">{error}</p> : !trips.rows ? <p role="status">Loading records…</p>
      : !trips.rows.length ? <p>No trips recorded.</p>
      : <div className="table-scroll"><table className="evidence-table" aria-label={title}>
        <thead><tr>{["Trip ID", "Pickup zone", "Drop-off zone", "Picked up", "Dropped off"]
          .map(column => <th key={column} scope="col">{column}</th>)}
          {canReadEarnings && <th scope="col">Earnings</th>}
        </tr></thead>
        <tbody>{trips.rows.map(trip => <tr key={trip.trip_id}>
          <td>{trip.trip_id}</td>
          <td>{trip.pickup_zone ?? "Unavailable"}</td><td>{trip.dropoff_zone ?? "Unavailable"}</td>
          <td><TicketTimestamp value={trip.pickup_time} /></td><td><TicketTimestamp value={trip.dropoff_time} /></td>
          {canReadEarnings && <td>{earnings.error ? "Unavailable" : earnings.rows === null ? "Loading…"
            : byTrip.get(trip.trip_id)?.map(earning => <div key={earning.earning_id}>
              <span>{earning.earning_id}</span> · <span>{earning.currency} {earning.amount}</span>
            </div>) ?? "No earnings recorded"}</td>}
        </tr>)}</tbody>
      </table></div>}
  </section>
}

const wholeAmount = new Intl.NumberFormat("en")

function DriverSummary({ trips, earningsByTrip, showEarnings, earningsStatus }: {
  trips: Trip[]; earningsByTrip: Map<string, Earning[]>; showEarnings: boolean; earningsStatus: string
}) {
  const totals = new Map<string, bigint>()
  const tripsWithEarnings = trips.filter(trip => earningsByTrip.has(trip.trip_id))
  for (const trip of tripsWithEarnings) {
    for (const earning of earningsByTrip.get(trip.trip_id) ?? []) {
      // The API returns two decimal places. Sum minor units exactly and keep currencies separate.
      const minor = BigInt(earning.amount.replace(".", ""))
      totals.set(earning.currency, (totals.get(earning.currency) ?? 0n) + minor)
    }
  }

  return <section aria-label="Driver summary">
    <dl className="driver-summary">
      <div><dt>Trips</dt><dd>{trips.length}</dd></div>
      {showEarnings && <>
        <div><dt>Trips with earnings</dt><dd>{earningsStatus || tripsWithEarnings.length}</dd></div>
        <div className="driver-summary-total">
          <dt>Recorded earnings</dt>
          <dd>{earningsStatus || (totals.size ? [...totals].sort(([a], [b]) => a.localeCompare(b))
            .map(([currency, minor]) => <span key={currency}>
              {currency} {wholeAmount.format(minor / 100n)}.{(minor % 100n).toString().padStart(2, "0")}
            </span>) : "No earnings recorded")}</dd>
        </div>
      </>}
    </dl>
  </section>
}

function useDriverRecords<T>(view: "trips" | "earnings", ref: string | null, enabled: boolean) {
  const [rows, setRows] = useState<T[] | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    if (!enabled) return
    let active = true
    // A reference can come from a saved or edited link. The API checks it against the session.
    async function load() {
      if (ref === "") {
        setError("Record unavailable.")
        return
      }
      const path = `/driver/${view}`
      try {
        const records = ref !== null
          ? [await api<T>(`${path}/${encodeURIComponent(ref)}`)]
          : (await api<Record<string, T[]>>(path))[view]
        if (active) setRows(records)
      } catch (err) {
        if (active) setError(err instanceof RequestError && err.status === 404
          ? "Record unavailable." : "Unable to load your records. Refresh to try again.")
      }
    }
    void load()
    return () => { active = false }
  }, [enabled, ref, view])

  return { rows, error }
}
