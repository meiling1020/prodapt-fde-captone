export type Account = {
  account_id: string
  role: "Support Agent" | "Admin" | "Driver" | "Rider"
  permissions: string[]
}

export class RequestError extends Error {
  constructor(public status: number, public detail?: string) {
    super("Request failed")
  }
}

// The browser keeps the HttpOnly cookie. Nothing private goes into local storage.
// Tab-local selection. The server applies it in addition to normal role checks.
let currentRegion = ""
export function selectedRegion() {
  return currentRegion
}

export function selectRegion(value: string) {
  currentRegion = value
}

export async function api<T>(path: string, body?: object, retryKey?: string): Promise<T> {
  const response = await fetch("/api" + path, {
    method: body ? "POST" : "GET",
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      "X-Copilot-Request": "1",
      ...(currentRegion ? { "X-RideDesk-Region": currentRegion } : {}),
      ...(body && { "Content-Type": "application/json" }),
      ...(retryKey && { "Idempotency-Key": retryKey }),
    },
    body: body && JSON.stringify(body),
  })
  if (!response.ok) {
    // A revoked session must remove any protected result from the screen.
    if (response.status === 401 && !path.startsWith("/auth/")) {
      window.dispatchEvent(new Event("session-ended"))
    }
    const failure: unknown = await response.json().catch(() => null)
    const detail = failure && typeof failure === "object" && "detail" in failure && typeof failure.detail === "string"
      ? failure.detail : undefined
    throw new RequestError(response.status, detail)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}
