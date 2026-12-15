import { Fragment } from "react"
import { reportCategories, safetyIncidentLabels, safetyIndicatorLabels } from "./Report"
import { TicketTimestamp } from "./TicketTable"

export type RiderReportMetadata = {
  submitted_type: string
  reported_at: string
  indicators: Partial<Record<keyof typeof safetyIndicatorLabels, boolean | null>> & {
    incident_kind?: keyof typeof safetyIncidentLabels
  }
}

export function RiderReportFields({ report, ticketCategory, tripId }: {
  report: RiderReportMetadata
  ticketCategory?: string
  tripId?: string | null
}) {
  return <dl className="facts">
    <dt>Reported at</dt><dd><TicketTimestamp value={report.reported_at} /></dd>
    {ticketCategory && <><dt>Ticket category</dt><dd>{ticketCategory}</dd></>}
    <dt>Submitted category</dt><dd>{reportCategories[report.submitted_type] ?? "Unavailable"}</dd>
    {tripId !== undefined && <><dt>Trip reference</dt><dd>{tripId ?? "No trip linked"}</dd></>}
    {(Object.keys(safetyIndicatorLabels) as (keyof typeof safetyIndicatorLabels)[]).map(key => {
      const answer = report.indicators?.[key]
      if ((key === "safe_now" || key === "new_safety_concern") && typeof answer !== "boolean") return null
      return <Fragment key={key}>
        <dt>{safetyIndicatorLabels[key]}</dt><dd>{answer === true ? "Yes" : answer === false ? "No" : "Unknown"}</dd>
      </Fragment>
    })}
    {report.indicators?.incident_kind && <><dt>Incident type</dt>
      <dd>{safetyIncidentLabels[report.indicators.incident_kind]}</dd></>}
  </dl>
}
