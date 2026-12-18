import { selectedRegion } from "./api"

function clock(timeZone: string, label: string) {
  const offsetFormat = new Intl.DateTimeFormat("en-GB", { timeZone, timeZoneName: "longOffset" })
  const offset = (date: Date) => {
    const zone = offsetFormat.formatToParts(date).find(part => part.type === "timeZoneName")!.value
    return `(${zone.replace("GMT", "UTC")})`
  }
  const brief = new Intl.DateTimeFormat("en-GB", { timeZone, dateStyle: "medium", timeStyle: "short" })
  return {
    offset, brief,
    range(start: Date, end: Date) {
      if (offset(start) !== offset(end)) {
        return `${brief.format(start)} ${offset(start)} to ${brief.format(end)} ${offset(end)}`
      }
      return `${brief.formatRange(start, end)} ${offset(end)}`
    },
    timeZone, label,
    timestamp: new Intl.DateTimeFormat("en-GB", {
      timeZone, day: "2-digit", month: "2-digit", year: "numeric",
      hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
    }),
    day: new Intl.DateTimeFormat("sv-SE", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }),
  }
}

const bengaluru = clock("Asia/Kolkata", "IST")
const newYork = clock("America/New_York", "ET")

export function regionalTime() {
  return selectedRegion() === "NYC" ? newYork : bengaluru
}

export function localDay(value: string | null) {
  if (!value) return ""
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? "" : regionalTime().day.format(date)
}

export function withOffset(format: Intl.DateTimeFormat, value: string) {
  const date = new Date(value)
  return `${format.format(date)} ${regionalTime().offset(date)}`
}
