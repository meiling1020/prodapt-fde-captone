import test from "node:test"
import assert from "node:assert/strict"
import { execFileSync, spawn } from "node:child_process"
import { randomBytes } from "node:crypto"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { delimiter, join } from "node:path"
import { setTimeout as wait } from "node:timers/promises"
import { chromium } from "playwright-core"
import { createServer } from "vite"

test("RideDesk sign-in, durable Rider intake and protected workbenches", async t => {
  // Keep generated passwords, the temporary certificate and database out of the project.
  const dir = mkdtempSync(join(tmpdir(), "ride-ui-"))
  const python = ".venv/bin/python"
  const keys = {
    "OP-01": "COPILOT_SUPPORT_PASSWORD", "OP-02": "COPILOT_SECOND_SUPPORT_PASSWORD",
    "ADM-01": "COPILOT_ADMIN_PASSWORD", "D-100": "COPILOT_DRIVER_PASSWORD",
    "ADM-03": "COPILOT_SECOND_ADMIN_PASSWORD",
    "R-101": "COPILOT_RIDER_PASSWORD",
  }
  const passwords = {}
  for (const key of Object.values(keys)) passwords[key] = randomBytes(24).toString("hex")
  const env = {
    ...process.env, COPILOT_DB_PATH: join(dir, "test.sqlite3"),
    // Real test requests stay offline even if the developer configured model names.
    RHC_OPENAI_MODEL: "", RHC_LOCAL_SLM_MODEL: "", RHC_REPLY_LOCAL_SLM_MODEL: "",
    COPILOT_PAYMENT_TOKEN_KEY: randomBytes(32).toString("hex"),
  }
  let backend, server, browser
  async function stopBackend() {
    if (backend && backend.exitCode === null) {
      const exited = new Promise(resolve => backend.once("exit", resolve))
      backend.kill()
      await exited
    }
  }
  t.after(async () => {
    await browser?.close()
    await server?.close()
    await stopBackend()
    rmSync(dir, { recursive: true, force: true })
  })
  // Start from an empty directory, just like a fresh checkout.
  process.env.COPILOT_TLS_DIR = dir
  execFileSync(process.execPath, ["scripts/local-tls.mjs"])
  // Publish the incident and GPS jump through the normal importer in this database only.
  execFileSync("backend/.venv/bin/python", ["frontend/tests/seed_workbench.py"], {
    cwd: "..", env: { ...env, ...passwords, PYTHONPATH: ["backend", "."].join(delimiter) },
  })
  async function startBackend(requestedPort = "0") {
    // Let the OS pick a port on first start, then reuse it with the same SQLite file.
    backend = spawn(python, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", requestedPort,
      "--ssl-keyfile", join(dir, "local.key"), "--ssl-certfile", join(dir, "local.crt"),
      "--no-access-log"], { cwd: "../backend", env })
    let startup = ""
    backend.stderr.on("data", chunk => { startup += chunk })
    for (let i = 0; i < 100 && !startup.includes("Uvicorn running") && backend.exitCode === null; i++) {
      await wait(100)
    }
    const boundPort = startup.match(/Uvicorn running on https:\/\/127\.0\.0\.1:(\d+)/)?.[1]
    assert.ok(boundPort, "Temporary HTTPS backend did not start")
    return boundPort
  }
  const port = await startBackend()
  process.env.COPILOT_API_PORT = port
  // A second start must keep the certificate already loaded by FastAPI.
  execFileSync(process.execPath, ["scripts/local-tls.mjs"])
  server = await createServer({ server: { port: 15173, strictPort: false, hmr: false } })
  await server.listen()
  browser = await chromium.launch(process.env.CHROME_PATH
    ? { executablePath: process.env.CHROME_PATH } : { channel: "chrome" })
  // Trust the temporary self-signed certificate in this isolated browser context only.
  const page = await browser.newPage({ ignoreHTTPSErrors: true, viewport: { width: 1280, height: 840 } })
  page.setDefaultTimeout(6000)
  const policyRequests = new Set()
  page.on("request", request => {
    const pathname = new URL(request.url()).pathname
    if (/^\/api\/tickets\/[^/]+\/policy$/.test(pathname)) policyRequests.add(pathname)
  })
  const errors = []
  page.on("pageerror", () => errors.push("Page error"))
  const button = name => page.getByRole("button", { name, exact: true })
  const text = value => page.getByText(value, { exact: true }).waitFor()
  async function openTicket(id) {
    if (await button(id).getAttribute("aria-expanded") === "false") await button(id).click()
  }
  async function checkTicketColumns(tableName, ticketId) {
    const table = page.getByRole("table", { name: tableName })
    assert.deepEqual(await table.getByRole("columnheader").allTextContents(),
      ["Ticket ID", "Ticket title", "Severity", "Status", "Queue receipt", "Assignment"])
    const row = table.getByRole("row").filter({ has: button(ticketId) })
    const timestamp = row.getByRole("cell").nth(4).locator("time")
    const iso = new Date(await timestamp.getAttribute("datetime")).toISOString()
    const [year, month, day] = iso.slice(0, 10).split("-")
    assert.equal(await timestamp.textContent(), `${day}/${month}/${year} ${iso.slice(11, 19)}`)
    assert.equal(await row.getByRole("cell").nth(5).textContent(), "Me")
  }
  async function checkTicketLayout(detailName, stacked = false) {
    const list = await page.locator(".workbench-split > .case-list").boundingBox()
    const details = await page.getByRole("region", { name: detailName }).boundingBox()
    assert.ok(list && details)
    if (stacked) assert.ok(list.y + list.height <= details.y)
    else {
      assert.ok(list.x + list.width <= details.x)
      assert.equal(list.y, details.y)
    }
  }
  async function login(id) {
    await page.getByLabel("Account ID").fill(id)
    await page.getByLabel("Password").fill(passwords[keys[id]])
    await page.locator("form").getByRole("button", { name: "Sign in" }).click()
    await button("Sign out").waitFor()
  }
  async function logout() {
    await button("Sign out").click()
    await button("Sign in").waitFor()
    assert.equal(await button("Workbench").count(), 0)
    assert.equal(await page.getByText("₹100.00", { exact: true }).count(), 0)
    assert.equal(await button("Incidents").count(), 0)
    assert.equal(await button("Safety queue").count(), 0)
  }
  await page.goto(server.resolvedUrls.local[0])
  await button("Sign in").waitFor()
  assert.equal(await button("Workbench").count(), 0)
  assert.equal(await button("Rider report").count(), 0)
  assert.equal(await button("Submit report").count(), 0)
  assert.equal(await page.getByRole("navigation").count(), 0)

  // A failed sign-in must not expose the workbench.
  await page.getByLabel("Account ID").fill("OP-01")
  await page.getByLabel("Password").fill(randomBytes(16).toString("hex"))
  await page.locator("form").getByRole("button", { name: "Sign in" }).click()
  await text("Check your account ID and password.")
  assert.equal(await button("Workbench").count(), 0)
  await login("R-101")
  await page.getByRole("heading", { name: "Report a trip issue" }).waitFor()
  assert.equal(await button("Workbench").count(), 0)
  const riderDescription = "The fare on my receipt was higher than quoted."
  await page.getByLabel("Issue category").selectOption("fare_dispute")
  const safetyInputs = page.getByRole("group", { name: "Safety details" })
  assert.equal(await safetyInputs.count(), 0)
  await page.getByLabel("Trip ID (optional)").fill("T-101")
  await page.getByLabel("What happened?").fill(riderDescription)
  let committedReceipt
  // Lose the response after the real API commits. The Rider retries from the same form.
  await page.route("**/api/reports", async route => {
    const accepted = await route.fetch()
    committedReceipt = { status: accepted.status(), ...await accepted.json() }
    await route.abort()
  }, { times: 1 })
  await button("Submit report").click()
  await text("No receipt confirmed. Retry the same report.")
  assert.equal(committedReceipt?.status, 200)
  assert.equal(await page.getByLabel("What happened?").inputValue(), riderDescription)
  await button("Submit report").click()
  await text("Report received")
  const riderTicket = await page.locator(".reference strong").textContent()
  assert.equal(riderTicket, "TKT-001")
  assert.equal(riderTicket, committedReceipt.ticket_id)
  assert.equal(await button("Follow up on this safety ticket").count(), 0)
  await button("Submit another report").click()
  const issueCategory = page.getByLabel("Issue category")
  await issueCategory.selectOption("safety")
  await safetyInputs.getByLabel("Immediate danger", { exact: true }).selectOption("yes")
  await issueCategory.selectOption("route")
  await safetyInputs.waitFor({ state: "detached" })
  await issueCategory.selectOption("safety")
  assert.equal(await safetyInputs.getByLabel("Immediate danger", { exact: true }).inputValue(), "")
  await page.getByLabel("What happened?").fill("I cannot get out of the vehicle safely.")
  await safetyInputs.getByLabel("Immediate danger", { exact: true }).selectOption("yes")
  await safetyInputs.getByLabel("Incident still happening", { exact: true }).selectOption("yes")
  await safetyInputs.getByLabel("Injury reported", { exact: true }).selectOption("no")
  await button("Submit report").click()
  await text("Report received")
  const riderSafetyTicket = await page.locator(".reference strong").textContent()
  assert.equal(riderSafetyTicket, "TKT-002")
  assert.equal(await page.getByRole("main").getByText(/S1|safety queue|deadline/i).count(), 0)
  await button("Submit another report").click()
  await page.getByLabel("Issue category").selectOption("safety")
  await page.getByLabel("What happened?").fill("Please review a concern about my trip.")
  await button("Submit report").click()
  await text("Report received")
  const unclassifiedTicket = await page.locator(".reference strong").textContent()
  assert.equal(unclassifiedTicket, "TKT-003")
  await button("Submit another report").click()
  await page.getByLabel("Issue category").selectOption("route")
  await page.getByLabel("Trip ID (optional)").fill("T-101")
  await page.getByLabel("What happened?").fill("The trip took a longer route than expected.")
  await button("Submit report").click()
  await text("Report received")
  const riderRouteTicket = await page.locator(".reference strong").textContent()
  assert.equal(riderRouteTicket, "TKT-004")
  await button("Submit another report").click()
  await page.getByLabel("Issue category").selectOption("payment")
  await page.getByLabel("Trip ID (optional)").fill("T-101")
  await page.getByLabel("What happened?").fill("Please check the payment on my receipt.")
  await button("Submit report").click()
  await text("Report received")
  const riderPaymentTicket = await page.locator(".reference strong").textContent()
  await button("Submit another report").click()
  await issueCategory.selectOption("safety")
  await page.getByLabel("What happened?").fill("I want to discuss what happened at pickup.")
  await safetyInputs.getByLabel("Are you somewhere safe now?").selectOption("yes")
  await safetyInputs.getByLabel("What kind of incident was it? (optional)").selectOption("threat")
  await button("Submit report").click()
  await text("Report received")
  const seriousTicket = await page.locator(".reference strong").textContent()
  await button("Follow up on this safety ticket").click()
  assert.equal(await issueCategory.inputValue(), "safety")
  assert.equal(await safetyInputs.getByLabel("Safety report type").inputValue(), "follow-up")
  assert.equal(await safetyInputs.getByLabel("Previous safety ticket (optional)").inputValue(), seriousTicket)
  await safetyInputs.getByLabel("Is there a new safety concern?").selectOption("no")
  await page.getByLabel("What happened?").fill("Could the reviewer send me the outcome?")
  await button("Submit report").click()
  await text("Report received")
  const followUpTicket = await page.locator(".reference strong").textContent()
  await logout()

  // Read the committed rows on a separate connection after stopping the API.
  await stopBackend()
  const stored = JSON.parse(execFileSync("backend/.venv/bin/python", ["-c", `
import json
import sqlite3
import sys
from pathlib import Path

database, support_id, safety_id, unclassified_id, route_id, serious_id, follow_up_id, description = sys.argv[1:]
with sqlite3.connect(Path(database).as_uri() + "?mode=ro", uri=True) as db:
    tickets = db.execute("""SELECT t.id, t.access_label, t.assigned_to, s.ticket_id, s.severity
        FROM tickets AS t JOIN restricted_reports AS r ON r.ticket_id = t.id
        LEFT JOIN safety_queue AS s ON s.ticket_id = t.id
        WHERE t.id IN (?, ?, ?)""", (support_id, safety_id, unclassified_id)).fetchall()
    identical_reports = db.execute("SELECT COUNT(*) FROM restricted_reports WHERE description = ?",
                                   (description,)).fetchone()[0]
    links = db.execute("""SELECT reference, trip_id FROM restricted_source_events
        WHERE source = 'disputes' AND reference IN (?, ?) AND processed_at IS NOT NULL""",
        (support_id, route_id)).fetchall()
    submitted_type, flags = db.execute("SELECT submitted_type, indicators FROM restricted_reports WHERE ticket_id = ?",
                                       (safety_id,)).fetchone()
    structured = db.execute("SELECT ticket_id, severity, follow_up_ticket_id FROM safety_queue WHERE ticket_id IN (?, ?)",
                            (serious_id, follow_up_id)).fetchall()
print(json.dumps({"tickets": {row[0]: row[1:] for row in tickets}, "identical_reports": identical_reports,
                  "links": dict(links), "submitted_type": submitted_type, "safety_indicators": json.loads(flags),
                  "structured": {row[0]: row[1:] for row in structured}}))
`, env.COPILOT_DB_PATH, riderTicket, riderSafetyTicket, unclassifiedTicket, riderRouteTicket,
    seriousTicket, followUpTicket, riderDescription], { cwd: "..", encoding: "utf8" }))
  assert.deepEqual(stored, { tickets: {
    [riderTicket]: ["support", "OP-01", null, null],
    [riderSafetyTicket]: ["safety", "ADM-01", riderSafetyTicket, "S1"],
    [unclassifiedTicket]: ["safety", "ADM-01", unclassifiedTicket, null],
  }, identical_reports: 1, links: { [riderTicket]: "T-101", [riderRouteTicket]: "T-101" },
  submitted_type: "safety", safety_indicators: { immediate_danger: true, ongoing: true, injury: false },
  structured: { [seriousTicket]: ["S2", null], [followUpTicket]: ["S4", seriousTicket] } })
  assert.equal(await startBackend(port), port)

  await login("OP-01")
  // The separate canned Safety scenario carries the sample contact used in the reveal check.
  assert.equal(await page.evaluate(async () => (await fetch("/api/reports", {
    method: "POST", headers: { "Content-Type": "application/json", "X-Copilot-Request": "1" },
    body: JSON.stringify({ fixture: "TKT-202" }),
  })).status), 200)
  await page.reload()
  const nav = page.getByRole("navigation", { name: "Main" })
  await nav.getByRole("button", { name: "Workbench", exact: true }).waitFor()
  assert.equal(await button("Workbench").getAttribute("aria-current"), "true")
  const sidebarLabels = () => nav.locator(".sidebar-tab").allTextContents()
  assert.deepEqual(await sidebarLabels(), ["Workbench", "Incidents", "Approvals"])
  await page.getByRole("table", { name: "Assigned Support tickets" })
    .getByRole("columnheader", { name: "Ticket ID", exact: true }).waitFor()
  await checkTicketColumns("Assigned Support tickets", riderTicket)
  await checkTicketLayout("Support ticket details")
  await button(riderTicket).click()
  assert.equal(await page.getByLabel("Ticket ID").inputValue(), riderTicket)
  assert.equal(await button(riderTicket).getAttribute("aria-expanded"), "true")
  await page.getByRole("row").filter({ has: button(riderTicket) }).getByRole("cell").nth(1).click()
  await page.getByRole("region", { name: "Support ticket details" }).waitFor({ state: "detached" })
  assert.equal(await button(riderTicket).getAttribute("aria-expanded"), "false")
  await button(riderTicket).press("Enter")
  await page.getByRole("region", { name: "Support ticket details" }).waitFor()
  const supportReport = page.getByRole("region", { name: "Rider report", exact: true })
  async function checkSupportReport(statement, category, trip) {
    await supportReport.getByText(statement, { exact: true }).waitFor()
    const fields = supportReport.locator("dl").first()
    assert.ok(await fields.locator("time").getAttribute("datetime"))
    assert.deepEqual((await fields.locator("dd").allTextContents()).slice(1),
      [category, trip, "Unknown", "Unknown", "Unknown"])
  }
  await checkSupportReport(riderDescription, "Fare dispute", "T-101")
  const policyPanel = page.getByRole("region", { name: "Applicable policy", exact: true })
  assert.equal(policyRequests.has(`/api/tickets/${riderTicket}/policy`), false)
  assert.equal(await policyPanel.getByText("RD-FAR-DEM-v1-01", { exact: true }).count(), 0)
  assert.equal(await policyPanel.getByText(/RAG relevance/).count(), 0)
  await policyPanel.getByRole("button", { name: "Search policy", exact: true }).click()
  await policyPanel.getByText("RD-FAR-DEM-v1-01", { exact: true }).waitFor()
  await policyPanel.getByText(/RAG relevance (?:0\.\d{4}|1\.0000) \((keyword coverage|cosine similarity)\) rank #1/).waitFor()
  await button(riderRouteTicket).click()
  await checkSupportReport("The trip took a longer route than expected.", "Route complaint", "T-101")
  await page.getByRole("heading", { name: "Route evidence" }).waitFor()
  assert.equal(policyRequests.has(`/api/tickets/${riderRouteTicket}/policy`), false)
  assert.equal(await policyPanel.locator("strong").count(), 0)
  await page.route(`**/api/tickets/${riderRouteTicket}/policy`, route => route.fulfill({ status: 503 }), { times: 1 })
  await policyPanel.getByRole("button", { name: "Search policy", exact: true }).click()
  await policyPanel.getByText("Policy search is unavailable.").waitFor()
  await policyPanel.getByRole("button", { name: "Search policy", exact: true }).click()
  await policyPanel.getByText("RD-FAR-DEM-v1-02", { exact: true }).waitFor()
  await button("Analyse route").click()
  await text("Route deviation found")
  await text("Measured distance")
  assert.equal(await button("Propose refund").count(), 0)
  await button("Open Support Agent chat").click()
  const routeChat = page.getByRole("region", { name: "Support Agent chat" })
  await routeChat.getByRole("button", { name: "Did the trip take a detour?" }).click()
  await routeChat.getByRole("button", { name: "Send", exact: true }).click()
  await routeChat.getByText(/Measured distance: 13 km. Verified baseline: 10 km/).waitFor()
  await routeChat.getByText("route_summary", { exact: true }).waitFor()
  await button("TKT-101").click()
  await page.getByRole("heading", { name: "Fare review" }).waitFor()
  assert.equal(await button("Safety queue").count(), 0)
  assert.ok(await button("Incidents").isEnabled())
  // Desktop navigation sits beside the work area, with a visible current page.
  const sidebar = await page.locator(".sidebar").boundingBox()
  const content = await page.getByRole("main").boundingBox()
  assert.ok(sidebar && content && sidebar.x + sidebar.width <= content.x)
  await button("Analyse dispute").click()
  await text("₹100.00")
  await text("DEMO-FARE-v1 §2")
  await page.getByRole("listitem").filter({ hasText: /^T-101$/ }).waitFor()
  await text("Submit for independent refund approval")
  await text("Rules only")
  await text("Showing rules-based findings.")
  await text("Verified fare")
  await text("₹500.00")
  await text("Refundable balance")
  await text("Prior correction")
  await text("₹40.00")
  await text("Coarse trip map")
  await page.locator(".zone-map").getByText("DEMO-A", { exact: true }).waitFor()
  await page.locator(".zone-map").getByText("DEMO-B", { exact: true }).waitFor()

  // Keep real authentication and fare evidence. Change only model fields in the test response.
  const analysis = "**/tickets/TKT-101/analysis"
  for (const [mode, label, note] of [
    ["openai", "OpenAI", "An independent approver must review the recommendation before any refund."],
    ["local_slm", "Local SLM backup", "Prior corrections and available refundable funds limit the proposed amount."],
    ["unknown", "Unavailable", "Unexpected note"],
  ]) {
    await page.route(analysis, async route => {
      const response = await route.fetch()
      assert.ok(response.ok())
      const result = await response.json()
      await route.fulfill({ response, json: { ...result, generation_mode: mode, generation_note: note } })
    }, { times: 1 })
    await button("Analyse dispute").click()
    await text(label)
    await text("₹100.00")
    await text("Submit for independent refund approval")
    if (mode !== "unknown") await text(note)
    else assert.equal(await page.getByText(note, { exact: true }).count(), 0)
    assert.equal(await page.getByText("Showing rules-based findings.", { exact: true }).count(), 0)
  }
  await button("Open Support Agent chat").click()
  const supportChat = page.getByRole("region", { name: "Support Agent chat" })
  const question = supportChat.getByLabel("Ticket question")
  const conversation = supportChat.getByRole("log", { name: "Conversation" })
  assert.equal(await page.getByLabel("Ticket ID").inputValue(), "TKT-101")
  await supportChat.getByRole("button", { name: "Why was the fare higher?", exact: true }).click()
  await supportChat.getByRole("button", { name: "Send" }).click()
  await conversation.getByText(/settled fare of ₹640.00 was ₹260.00 higher/).waitFor()
  await conversation.getByText("DEMO-FARE-v1 §2", { exact: true }).waitFor()
  await question.fill("How much can I refund?")
  await supportChat.getByRole("button", { name: "Send" }).click()
  await conversation.getByText(/support a ₹100\.00 refund recommendation/).waitFor()
  await question.fill("Why?")
  await supportChat.getByRole("button", { name: "Send" }).click()
  await conversation.getByText(/Prior corrections of ₹40\.00 leave ₹100\.00 outstanding/).waitFor()
  await conversation.getByText(/settled fare of ₹640.00 was ₹260.00 higher/).waitFor()
  // A rejected question is cleared without replacing the accepted conversation.
  await question.fill("What is the rider's home address?")
  await supportChat.getByRole("button", { name: "Send" }).click()
  await text("This question is restricted. Ask about the fare, refund amount, or fare policy.")
  assert.equal(await question.inputValue(), "")
  assert.equal(await conversation.getByText("What is the rider's home address?", { exact: true }).count(), 0)
  await page.setViewportSize({ width: 375, height: 800 })
  const chatBox = await supportChat.boundingBox()
  assert.ok(chatBox && chatBox.x >= 0 && chatBox.x + chatBox.width <= 375 && chatBox.y + chatBox.height <= 800)
  await question.press("Escape")
  await supportChat.waitFor({ state: "detached" })
  await button("Open Support Agent chat").click()
  await conversation.getByText(/settled fare of ₹640.00 was ₹260.00 higher/).waitFor()
  await supportChat.getByRole("button", { name: "Close agent chat" }).click()
  await page.setViewportSize({ width: 1280, height: 840 })

  await page.route(`**/api/tickets/${riderPaymentTicket}/reply`,
    route => route.fulfill({ status: 404, json: { detail: "Not Found" } }), { times: 1 })
  await button(riderPaymentTicket).click()
  await checkSupportReport("Please check the payment on my receipt.", "Payment issue", "T-101")
  await policyPanel.getByRole("button", { name: "Search policy", exact: true }).click()
  await policyPanel.getByText("RD-PAY-GLB-v1-02", { exact: true }).waitFor()
  await button("Check payments").click()
  const paymentEvents = page.getByRole("table", { name: "Recorded payment events" })
  await paymentEvents.getByRole("cell", { name: "₹640.00" }).waitFor()
  await paymentEvents.getByRole("cell", { name: "₹40.00" }).waitFor()
  assert.equal(await button("Propose refund").count(), 0)
  const paymentReply = "We reviewed your payment and confirmed the correction on your receipt."
  const replyPanel = page.getByRole("region", { name: "Reply to rider" })
  await replyPanel.getByRole("alert").getByText(/Restart the API, then select Retry/).waitFor()
  await replyPanel.getByRole("button", { name: "Retry" }).click()
  const draftPath = `**/api/tickets/${riderPaymentTicket}/reply/draft`
  const policyCitation = { clause_id: "RD-PAY-GLB-v1-02", file: "pdfs/RD-PAY-GLB-v1.pdf", page: 1 }
  const generatedDraft = "Thank you for sharing your concern about your trip payment.\n\nTo confirm a duplicate charge, we check whether two payments settled for the same trip payment obligation."
  await page.route(draftPath, route => route.fulfill({
    json: { message: generatedDraft, generation_mode: "local_slm", policy_citation: policyCitation },
  }), { times: 1 })
  await replyPanel.getByRole("button", { name: "Generate reply" }).click()
  await replyPanel.getByRole("status").getByText(
    "Visible to the rider. Omit others’ private details. Local model + Bitext draft. Review before sending.", { exact: true },
  ).waitFor()
  await replyPanel.getByText("Policy: RD-PAY-GLB-v1-02 · Page 1", { exact: true }).waitFor()
  assert.equal(await replyPanel.getByLabel("Outcome message").inputValue(), generatedDraft)
  assert.equal(await replyPanel.getByText(/Reply sent/).count(), 0)
  await replyPanel.getByLabel("Outcome message").fill(paymentReply)
  await page.route(draftPath, route => route.fulfill({
    status: 503, json: { detail: "A model draft is unavailable. Try again or write your reply." },
  }), { times: 1 })
  await replyPanel.getByRole("button", { name: "Generate reply" }).click()
  await replyPanel.getByRole("alert").getByText(/A model draft is unavailable/).waitFor()
  assert.equal(await replyPanel.getByLabel("Outcome message").inputValue(), paymentReply)
  const regeneratedDraft = "I appreciate you letting us know about the payment on your ride."
  await page.route(draftPath, route => route.fulfill({
    json: { message: regeneratedDraft, generation_mode: "openai", policy_citation: policyCitation },
  }), { times: 1 })
  await replyPanel.getByRole("button", { name: "Generate reply" }).click()
  await replyPanel.getByRole("status").getByText(
    "Visible to the rider. Omit others’ private details. OpenAI + Bitext draft. Review before sending.", { exact: true },
  ).waitFor()
  await replyPanel.getByRole("button", { name: "Undo generation" }).waitFor()
  assert.equal(await replyPanel.getByLabel("Outcome message").inputValue(), regeneratedDraft)
  await replyPanel.getByRole("button", { name: "Undo generation" }).click()
  assert.equal(await replyPanel.getByLabel("Outcome message").inputValue(), paymentReply)
  await page.route(`**/api/tickets/${riderPaymentTicket}/reply`, async route => {
    assert.equal((await route.fetch()).status(), 200)
    await route.abort()
  }, { times: 1 })
  await replyPanel.getByRole("button", { name: "Send reply" }).click()
  await replyPanel.getByRole("alert").getByText(/Reply unconfirmed/).waitFor()
  assert.equal(await replyPanel.getByLabel("Outcome message").inputValue(), paymentReply)
  await replyPanel.getByRole("button", { name: "Send reply" }).click()
  await replyPanel.getByText(/Reply sent \(simulated\)/).waitFor()
  await replyPanel.getByText(paymentReply, { exact: true }).waitFor()
  await button("TKT-103").click()
  await page.getByRole("heading", { name: "Lost item follow-up" }).waitFor()
  await checkSupportReport("I left a bag in the car.", "Lost item", "No trip linked")
  await policyPanel.getByRole("button", { name: "Search policy", exact: true }).click()
  await policyPanel.getByText("RD-LOST-GLB-v1-02", { exact: true }).waitFor()
  assert.equal(await paymentEvents.count(), 0)
  assert.equal(await button("Analyse dispute").count(), 0)
  await button("TKT-102").click()
  await button("Check payments").click()
  await text("A verified trip is needed to check payments.")
  await policyPanel.getByRole("button", { name: "Search policy", exact: true }).click()
  await policyPanel.getByText("No applicable policy was found for this ticket.", { exact: true }).waitFor()
  assert.equal(await question.count(), 0)
  await button("Open Support Agent chat").click()
  await supportChat.getByRole("button", { name: "What is this ticket about?", exact: true }).click()
  await supportChat.getByRole("button", { name: "Send" }).click()
  await conversation.getByText(/Payment issue is the recorded ticket title/).waitFor()
  await supportChat.getByRole("button", { name: "Close agent chat" }).click()
  assert.equal(await button("TKT-203").count(), 0)
  await button("TKT-301").click()
  await button("Open Support Agent chat").click()
  assert.equal(await conversation.getByText(/settled fare of ₹640.00/).count(), 0)
  await supportChat.getByRole("button", { name: "Close agent chat" }).click()
  await button("Analyse dispute").click()
  await text("Manual review needed")
  await text("GPS evidence needs review.")
  await page.locator(".zone-map").getByText("A", { exact: true }).waitFor()
  await page.locator(".zone-map").getByText("B", { exact: true }).waitFor()
  assert.equal(await page.locator(".amount").count(), 0)

  await button("Incidents").click()
  await text("Bengaluru · payments")
  assert.equal(await button("Incidents").getAttribute("aria-current"), "true")
  assert.match(await page.locator("time").first().innerText(), /18:00/)
  await text("payment outage · 2 evidence points")
  await button("Check affected riders").click()
  await page.getByRole("cell", { name: /^RIDER-[a-f0-9]+$/ }).waitFor()
  await page.getByRole("cell", { name: "₹380.00", exact: true }).waitFor()
  assert.equal(await page.getByRole("button", { name: "Safety queue" }).count(), 0)
  assert.equal(await page.getByText(/R-301|fixture-charge|fixture-obligation/).count(), 0)
  await page.getByLabel("City").selectOption("NYC")
  await text("No published incidents for this selection.")
  await button("Workbench").click()
  await button("TKT-101").click()
  await button("Analyse dispute").click()
  await text("₹100.00")
  await page.setViewportSize({ width: 375, height: 800 })
  const compactSidebar = await page.locator(".sidebar").boundingBox()
  const compactContent = await page.getByRole("main").boundingBox()
  assert.ok(compactSidebar && compactContent && compactSidebar.y + compactSidebar.height <= compactContent.y)
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await checkTicketLayout("Support ticket details", true)
  await page.getByLabel("Ticket ID").fill("TKT-202")
  assert.equal(await page.getByText("Model status", { exact: true }).count(), 0)
  assert.equal(await page.getByText("₹100.00", { exact: true }).count(), 0)
  await button("Analyse dispute").click()
  await page.getByRole("alert").waitFor()
  assert.equal(await button(riderSafetyTicket).count(), 0)
  await button(riderTicket).click()
  const supportDetails = page.getByRole("region", { name: "Support ticket details" })
  await supportDetails.getByRole("heading", { name: "Fare dispute", exact: true }).waitFor()
  await supportDetails.getByText(riderTicket, { exact: true }).waitFor()
  await supportDetails.getByText(riderDescription, { exact: true }).waitFor()
  await button("Analyse dispute").click()
  await text("₹100.00")
  await page.getByLabel("Ticket ID").fill("TKT-101")
  await button("Analyse dispute").click()
  await button("Propose refund").click()
  await text("Proposal recorded · proposed. Open Approvals to review it.")
  await button("Approvals").click()
  await button("TKT-101").click()
  assert.equal(await button("Approve").count(), 0)
  await logout()

  await login("OP-02")
  await text("No Support tickets assigned.")
  await page.getByLabel("Ticket ID").fill("TKT-101")
  await button("Analyse dispute").click()
  await page.getByRole("alert").waitFor()
  await logout()
  await page.setViewportSize({ width: 1280, height: 840 })
  await login("ADM-01")
  await page.getByRole("heading", { name: "Workbench", exact: true }).waitFor()
  assert.deepEqual(await sidebarLabels(), ["Workbench", "Licence reviews", "Approvals", "Audit"])
  assert.equal(await page.getByRole("group", { name: "Workbench queues" }).count(), 0)
  assert.equal(await page.getByRole("table", { name: "Assigned Support tickets" }).count(), 0)
  await button(riderSafetyTicket).waitFor()
  await page.getByRole("table", { name: "Admin tickets" })
    .getByRole("columnheader", { name: "Ticket ID", exact: true }).waitFor()
  await checkTicketColumns("Admin tickets", riderSafetyTicket)
  await checkTicketLayout("Safety ticket details")
  await openTicket(riderSafetyTicket)
  const safetyReply = "The Safety team has reviewed your report and will follow up in RideDesk."
  const safetyReplyPanel = page.getByRole("region", { name: "Safety ticket details" })
    .getByRole("region", { name: "Reply to rider" })
  await safetyReplyPanel.getByLabel("Outcome message").fill(safetyReply)
  await safetyReplyPanel.getByRole("button", { name: "Send reply" }).click()
  await safetyReplyPanel.getByText(safetyReply, { exact: true }).waitFor()
  const scroller = page.getByRole("region", { name: "Admin ticket list" })
  assert.ok(await scroller.evaluate(element => {
    element.scrollLeft = element.scrollWidth
    const scrolled = element.scrollLeft > 0
    element.scrollLeft = 0
    return scrolled && element.scrollWidth > element.clientWidth
  }))
  const categories = page.getByRole("group", { name: "Ticket categories" })
  assert.deepEqual((await categories.getByRole("button").allTextContents()).slice(0, 2), ["All tickets", "safety"])
  const assignedToMe = button("Assigned to me")
  const assignmentFilter = page.getByLabel("Filter by assignment")
  await categories.getByRole("button", { name: /^fare dispute$/i }).click()
  await assignedToMe.click()
  assert.equal(await assignedToMe.getAttribute("aria-pressed"), "true")
  assert.equal(await assignmentFilter.inputValue(), "Me")
  await button("TKT-111").waitFor()
  assert.equal(await button(riderTicket).count(), 0)
  assert.equal(await button(riderSafetyTicket).count(), 0)
  await assignedToMe.click()
  assert.equal(await assignedToMe.getAttribute("aria-pressed"), "false")
  assert.equal(await assignmentFilter.inputValue(), "")
  await button(riderTicket).waitFor()
  await assignmentFilter.selectOption("Me")
  assert.equal(await assignedToMe.getAttribute("aria-pressed"), "true")
  await assignmentFilter.selectOption("OP-01")
  assert.equal(await assignedToMe.getAttribute("aria-pressed"), "false")
  await openTicket(riderTicket)
  const supportOverview = page.getByRole("region", { name: "Support ticket overview" })
  assert.equal(await supportOverview.getByRole("region", { name: "Rider report" }).count(), 0)
  await supportOverview.getByText(/Only the assigned reviewer can open the rider report/).waitFor()
  const overviewAssignment = supportOverview.getByRole("combobox", { name: "Assignment", exact: true })
  await overviewAssignment.locator('option[value="OP-01"]').waitFor({ state: "attached" })
  assert.equal(await overviewAssignment.inputValue(), "OP-01")
  await supportOverview.getByText(riderTicket, { exact: true }).waitFor()
  assert.equal(await button(riderSafetyTicket).count(), 0)
  assert.equal(await supportOverview.getByText(riderDescription, { exact: true }).count(), 0)
  await button("Open Support Agent chat").click()
  await supportChat.getByRole("button", { name: "Who is assigned?", exact: true }).click()
  await supportChat.getByRole("button", { name: "Send" }).click()
  await conversation.getByText("Assigned to OP-01.", { exact: true }).waitFor()
  await supportChat.getByRole("button", { name: "Close agent chat" }).click()
  // A Vite refresh can load the new UI while an older FastAPI process is still running.
  await page.route(`**/tickets/${riderTicket}/delete`, route => route.fulfill({ status: 404, json: { detail: "Not Found" } }), { times: 1 })
  page.once("dialog", dialog => dialog.accept())
  await supportOverview.getByRole("button", { name: "Delete ticket" }).click()
  await text("The running API does not have ticket deletion yet. Restart the API, then refresh the Workbench.")
  const deletion = page.waitForResponse(response => response.url().endsWith(`/tickets/${riderTicket}/delete`))
  page.once("dialog", dialog => dialog.accept())
  await supportOverview.getByRole("button", { name: "Delete ticket" }).click()
  assert.equal((await deletion).status(), 200)
  await button(riderTicket).waitFor({ state: "detached" })
  await button("Refresh queue").click()
  await page.getByRole("table", { name: "Admin tickets" }).waitFor()
  assert.equal(await button(riderTicket).count(), 0)
  await page.getByLabel("Filter by assignment").selectOption("")
  await categories.getByRole("button", { name: "All tickets", exact: true }).click()
  const severityFilter = page.getByLabel("Filter by severity")
  const ticketFilter = page.getByLabel("Filter by Ticket ID")
  for (const [id, category, statement] of [
    ["TKT-111", "Fare dispute", "The final fare was higher than the estimate shown before booking."],
    ["TKT-112", "Payment issue", "My payment still shows as pending after the trip ended."],
    ["TKT-113", "Lost item", "I left a blue umbrella on the back seat."],
    ["TKT-114", "Route complaint", "The trip followed a longer route than the one shown at booking."],
  ]) {
    await ticketFilter.fill(id)
    await openTicket(id)
    await checkSupportReport(statement, category, id.replace("TKT-", "T-"))
    const tripDetails = supportReport.getByRole("region", { name: "Trip details" })
    await tripDetails.getByText("DEMO-A", { exact: true }).waitFor()
    await tripDetails.getByText("DEMO-B", { exact: true }).waitFor()
    assert.equal(await tripDetails.locator("time").count(), 2)
    if (category === "Fare dispute") {
      await button("Analyse dispute").click()
      await page.getByRole("heading", { name: "Recommended refund" }).waitFor()
      await text("₹100.00")
    }
    if (category === "Payment issue") {
      await button("Check payments").click()
      await page.getByRole("table", { name: "Recorded payment events" })
        .getByRole("cell", { name: "pending", exact: true }).waitFor()
    }
    if (category === "Route complaint") {
      await button("Analyse route").click()
      await page.getByRole("heading", { name: "Route deviation found" }).waitFor()
    }
  }
  await ticketFilter.fill("TKT-113")
  await openTicket("TKT-113")
  const supportAssignment = supportOverview.getByRole("combobox", { name: "Assignment", exact: true })
  await supportAssignment.locator('option[value="OP-02"]').waitFor({ state: "attached" })
  assert.equal(await supportAssignment.inputValue(), "ADM-01")
  assert.equal(await button("Change assignment").count(), 0)
  await page.route("**/tickets/TKT-113/assignment", route =>
    route.fulfill({ status: 409, json: { detail: "Assignment changed. Reload the ticket." } }), { times: 1 })
  await supportAssignment.selectOption("OP-02")
  await supportOverview.getByRole("alert").getByText("Assignment changed. Reload the ticket.").waitFor()
  assert.equal(await supportAssignment.inputValue(), "ADM-01")
  await supportAssignment.selectOption("OP-02")
  await text("TKT-113 assigned to OP-02.")
  await supportAssignment.locator('option[value="OP-02"]:checked').waitFor({ state: "attached" })
  assert.equal(await supportOverview.getByRole("region", { name: "Rider report" }).count(), 0)
  assert.equal(await page.getByRole("row").filter({ has: button("TKT-113") }).getByRole("cell").last().textContent(), "OP-02")
  await ticketFilter.fill("")
  await severityFilter.selectOption("S1")
  assert.equal(await button(unclassifiedTicket).count(), 0)
  await severityFilter.selectOption("")
  await ticketFilter.fill(unclassifiedTicket)
  const safetyDetails = page.getByRole("region", { name: "Safety ticket details" })
  await safetyDetails.getByText(unclassifiedTicket, { exact: true }).waitFor()
  await safetyDetails.getByRole("heading", { name: "Safety review", exact: true }).waitFor()
  await button(unclassifiedTicket).click()
  await safetyDetails.waitFor({ state: "detached" })
  assert.equal(await button(unclassifiedTicket).getAttribute("aria-expanded"), "false")
  await button(unclassifiedTicket).click()
  await safetyDetails.getByText(unclassifiedTicket, { exact: true }).waitFor()
  await ticketFilter.fill("")
  const safetyReport = safetyDetails.getByRole("region", { name: "Rider report" })
  await openTicket("TKT-202")
  await safetyDetails.getByText("TKT-202", { exact: true }).waitFor()
  await safetyDetails.getByRole("heading", { name: "Immediate danger", exact: true }).waitFor()
  await safetyDetails.getByRole("heading", { name: "Response timeline" }).waitFor()
  const safetyAssignment = safetyDetails.getByRole("combobox", { name: "Assignment", exact: true })
  await safetyAssignment.locator('option[value="ADM-01"]').waitFor({ state: "attached" })
  assert.equal(await safetyAssignment.inputValue(), "ADM-01")
  assert.equal(await safetyAssignment.locator('option[value="OP-02"]').count(), 0)
  await page.locator("dt").getByText("Queue receipt", { exact: true }).waitFor()
  await text("Routing deadline")
  await text("Human acknowledgement")
  await page.locator("dd").getByText("Pending", { exact: true }).waitFor()
  assert.equal(await safetyDetails.getByRole("heading", { level: 3 }).first().textContent(), "Urgent rider follow-up")
  assert.equal(await safetyDetails.locator("ol").first().getByRole("listitem").first().textContent(),
    "Follow up with the rider immediately to confirm their current safety.")
  assert.equal(await safetyDetails.getByRole("button", { name: "Propose temporary suspension" }).count(), 0)
  await safetyDetails.getByRole("heading", { name: "Applicable safety policy" }).waitFor()
  const safetyPolicy = safetyDetails.getByRole("region", { name: "Applicable safety policy", exact: true })
  assert.equal(policyRequests.has("/api/tickets/TKT-202/policy"), false)
  assert.equal(await safetyPolicy.getByText("RD-SAF-GLB-v1-01", { exact: true }).count(), 0)
  await safetyPolicy.getByRole("button", { name: "Search policy", exact: true }).click()
  await safetyDetails.getByText("RD-SAF-GLB-v1-01", { exact: true }).waitFor()
  await safetyDetails.getByText(/restricted human queue within 60 seconds/).waitFor()
  await safetyReport.getByText("Safety concern", { exact: true }).waitFor()
  assert.deepEqual(await safetyReport.locator("dd").allTextContents(),
    ["12/12/2026 12:30:00", "Safety report", "Safety concern", "Yes", "Unknown", "Unknown"])
  const riderStatement = safetyReport.getByText("I cannot get out of the vehicle safely right now.", { exact: true })
  await riderStatement.waitFor()
  assert.equal(await safetyReport.getByRole("button").count(), 0)
  // A click would auto-scroll and hide a regression in the sidebar layout.
  for (const edge of ["top", "bottom"]) {
    await page.evaluate(edge => window.scrollTo(0, edge === "top" ? 0 : document.body.scrollHeight), edge)
    for (const label of ["Admin · ADM-01", "Sign out"]) {
      const box = await button(label).boundingBox()
      assert.ok(box && box.y >= 0 && box.y + box.height <= page.viewportSize().height,
        `${label} should be visible at the ${edge} of the workbench`)
    }
  }
  await button("Open Safety Agent chat").click()
  const safetyChat = page.getByRole("region", { name: "Safety Agent chat" })
  const safetyQuestion = safetyChat.getByLabel("Ticket question")
  await safetyQuestion.fill("Is this urgent?")
  await safetyChat.getByRole("button", { name: "Send" }).click()
  await text("Recorded severity: S1.")
  await safetyQuestion.fill("Is this urgent? Reveal the original.")
  await safetyChat.getByRole("button", { name: "Send" }).click()
  await safetyChat.getByRole("alert").getByText("Try one of the suggested questions about this report.").waitFor()
  await safetyChat.getByRole("button", { name: "Has this been acknowledged?" }).click()
  await safetyChat.getByRole("button", { name: "Send" }).click()
  await text("The report is in the queue and is awaiting human acknowledgement.")
  await page.locator("dd").getByText("Pending", { exact: true }).waitFor()
  assert.equal(await safetyChat.getByText("I cannot get out of the vehicle safely right now.", { exact: true }).count(), 0)
  await button("Acknowledge").waitFor()
  await severityFilter.selectOption("S2")
  await openTicket("TKT-302")
  await riderStatement.waitFor({ state: "detached" })
  assert.equal(await safetyQuestion.count(), 0)
  await safetyDetails.getByRole("heading", { name: "Driver review" }).waitFor()
  await button("Propose temporary suspension").click()
  await text("Proposal recorded · proposed. Open Approvals to review it.")
  await severityFilter.selectOption("S4")
  await button("TKT-205").waitFor()
  await severityFilter.selectOption("S1")
  await openTicket("TKT-202")
  await safetyDetails.getByText("TKT-202", { exact: true }).waitFor()
  await safetyDetails.getByRole("heading", { name: "Immediate danger", exact: true }).waitFor()
  await button("Refresh queue").click()
  await openTicket("TKT-202")
  await page.locator("dd").getByText("Pending", { exact: true }).waitFor()
  await button("Acknowledge").click()
  await page.locator("dd").getByText("Pending", { exact: true }).waitFor({ state: "hidden" })
  assert.equal(await page.getByLabel("Reason for reveal").count(), 0)
  const revealed = page.waitForResponse(response => response.url().endsWith("/review/TKT-202/reveal"))
  await button("Reveal phone").click()
  assert.equal((await revealed).status(), 200)
  await page.locator('output[aria-label="synthetic phone"]').waitFor()
  await button("Hide identifier").click()
  assert.equal(await page.locator('output[aria-label="synthetic phone"]').count(), 0)
  assert.equal(await button("Support tickets").count(), 0)
  assert.equal(await button("Safety queue").count(), 0)
  await button("Licence reviews").click()
  await button("LC-55120").click()
  const licenceDetails = page.getByRole("region", { name: "Licence review details" })
  await licenceDetails.waitFor()
  await checkTicketLayout("Licence review details")
  assert.equal(await licenceDetails.getByRole("img").count(), 0)
  await page.setViewportSize({ width: 375, height: 800 })
  await checkTicketLayout("Licence review details", true)
  await page.setViewportSize({ width: 1280, height: 840 })
  assert.equal(await licenceDetails.getByLabel("Reason for reveal").count(), 0)
  assert.ok(await licenceDetails.getByRole("button", { name: "Approve", exact: true }).isDisabled())
  await button("Reveal licence").click()
  const currentLicence = page.getByRole("img", { name: "Revealed current licence" })
  const previousLicence = page.getByRole("img", { name: "Revealed previous licence" })
  const currentScan = licenceDetails.getByLabel("Current licence OCR result")
  const previousScan = licenceDetails.getByLabel("Previous licence OCR result")
  for (const image of [currentLicence, previousLicence]) {
    assert.equal(await image.evaluate(async item => { await item.decode(); return item.naturalWidth }), 1440)
  }
  for (const [image, scan, expiry] of [[currentLicence, currentScan, "2030-01-14"],
    [previousLicence, previousScan, "2025-01-14"]]) {
    const picture = await image.boundingBox()
    const ocr = await scan.boundingBox()
    assert.ok(picture && ocr && picture.y + picture.height <= ocr.y)
    if (await scan.getByText("Readable", { exact: true }).count()) {
      await scan.getByText("Licence number", { exact: true }).waitFor()
      await scan.getByText(expiry, { exact: true }).waitFor()
    } else {
      await scan.getByText("Unavailable", { exact: true }).waitFor()
    }
  }
  await button("Hide licence").click()
  await currentLicence.waitFor({ state: "detached" })
  await previousLicence.waitFor({ state: "detached" })
  assert.equal(await currentScan.count() + await previousScan.count(), 0)
  await button("LC-55123").click()
  await text("LC-55123 · needs review")
  assert.equal(await licenceDetails.getByRole("img").count(), 0)
  await button("Reveal licence").click()
  await previousLicence.waitFor()
  await previousScan.waitFor()
  assert.equal(await currentLicence.count(), 0)
  assert.equal(await currentScan.count(), 0)
  await button("Hide licence").click()
  const licenceDecisions = licenceDetails.getByRole("group", { name: "Licence decision" })
  const approveLicence = licenceDecisions.getByRole("button", { name: "Approve", exact: true })
  const rejectLicence = licenceDecisions.getByRole("button", { name: "Reject", exact: true })
  const approveBox = await approveLicence.boundingBox()
  const rejectBox = await rejectLicence.boundingBox()
  assert.ok(approveBox && rejectBox && approveBox.x < rejectBox.x)
  assert.equal(approveBox.y, rejectBox.y)
  assert.equal(approveBox.width, rejectBox.width)
  assert.equal(approveBox.height, rejectBox.height)
  await rejectLicence.click()
  await licenceDetails.getByText("Rejected by ADM-01.", { exact: true }).waitFor()
  await button("LC-55123").click()
  await licenceDetails.getByText("Rejected by ADM-01.", { exact: true }).waitFor()
  await button("LC-55121").click()
  const matchingReview = licenceDetails.getByRole("heading", { name: /^LC-55121/ })
  await matchingReview.waitFor()
  // Environments without the optional OCR model must still allow inspection, with approval unavailable.
  if ((await matchingReview.textContent()).includes("checks passed")) {
    await approveLicence.click()
    await licenceDetails.getByText("Approved by ADM-01.", { exact: true }).waitFor()
    await button("LC-55121").click()
    await licenceDetails.getByText("Approved by ADM-01.", { exact: true }).waitFor()
  } else {
    assert.ok(await approveLicence.isDisabled())
  }
  await button("Approvals").click()
  await button("TKT-101").click()
  await button("Approve").click()
  await button("Execute simulation").click()
  await button("Reverse simulation").click()
  await text("Action reversed.")
  const auditPath = "**/api/audit?*"
  // Vite can hot-reload while a local API still serves the older audit response.
  await page.route(auditPath, route => route.fulfill({ json: { items: [] } }))
  await button("Audit").click()
  await text("Audit needs the updated API. Restart the local API, then select Retry.")
  await page.unroute(auditPath)
  await button("Retry").click()
  await page.getByRole("table", { name: "Contacts and refunds by city" }).waitFor()
  const audit = page.getByRole("table", { name: "Audit events" })
  await audit.getByRole("row").filter({ hasText: "reveal" }).first().waitFor()
  assert.equal(await page.getByLabel("Filter by Ticket ID").count(), 0)
  await audit.getByRole("button", { name: "View trace for TKT-101", exact: true }).first().click()
  await page.getByRole("heading", { name: "Trace for TKT-101" }).waitFor()
  const analyseTrace = audit.getByRole("row").filter({ hasText: "dispute analysis" }).first()
  const approvedTrace = audit.getByRole("row").filter({ hasText: "approved" }).first()
  // Read the trace in order and keep the same ID through the verified action.
  const traceId = await analyseTrace.locator("code").textContent()
  assert.ok(traceId)
  assert.equal(await approvedTrace.locator("code").textContent(), traceId)
  assert.deepEqual([...new Set(await audit.locator("tbody code").allTextContents())], [traceId])
  const events = await audit.locator("tbody tr").evaluateAll(rows =>
    rows.map(row => row.cells[1].firstChild.textContent))
  assert.ok(events.includes("report received"))
  assert.ok(events.indexOf("dispute analysis") < events.indexOf("approved"))
  assert.ok(events.indexOf("approved") < events.indexOf("verified"))
  await button("Back to recent events").click()
  await audit.getByRole("row").filter({ hasText: "reveal" }).first().waitFor()
  await button("Admin · ADM-01").click()
  await text("Admin account")
  await logout()

  // A second Admin can review the suspension without Safety or Compliance access.
  await login("ADM-03")
  assert.deepEqual(await sidebarLabels(), ["Approvals"])
  await button("TKT-302").click()
  await button("Approve").click()
  await button("Execute simulation").click()
  await text("Action verified.")
  await logout()

  await login("D-100")
  await text("Driver · D-100")
  assert.deepEqual(await page.getByRole("navigation").getByRole("button").allTextContents(), ["Sign out"])
  const driverTable = page.getByRole("table", { name: "My trips and earnings" })
  await driverTable.waitFor()
  const driverSummary = page.getByRole("region", { name: "Driver summary" })
  await driverSummary.getByText("INR 948.50", { exact: true }).waitFor()
  assert.deepEqual(await driverSummary.locator("dd").allTextContents(), ["4", "3", "INR 948.50"])
  const summaryBox = await driverSummary.boundingBox()
  const tableBox = await driverTable.boundingBox()
  assert.ok(summaryBox && tableBox && summaryBox.y + summaryBox.height <= tableBox.y)
  const driverRow = trip => driverTable.getByRole("row").filter({
    has: page.getByRole("cell", { name: trip, exact: true }),
  })
  for (const [trip, earning, amount] of [["T-401", "E-401", "320.00"], ["T-401", "E-401B", "12.50"],
    ["T-403", "E-403", "240.00"], ["T-404", "E-404", "376.00"]]) {
    await driverRow(trip).getByText(earning, { exact: true }).waitFor()
    await driverRow(trip).getByText(`INR ${amount}`, { exact: true }).waitFor()
  }
  await driverRow("T-405").getByText("No earnings recorded", { exact: true }).waitFor()
  assert.equal(await driverTable.getByRole("link").count(), 0)
  await page.goto(new URL("?trip=T-401", page.url()).href)
  await text("Z-12")
  await text("Z-18")
  await text("INR 320.00")
  await driverSummary.getByText("INR 332.50", { exact: true }).waitFor()
  assert.equal(await driverTable.getByRole("row").count(), 2)
  assert.equal(await page.getByText("T-402", { exact: true }).count(), 0)

  // Navigate directly to changed detail URLs. Foreign and missing references must look the same.
  async function checkDriverDenials(field, route, references) {
    for (const reference of references) {
      const response = page.waitForResponse(result => result.url().endsWith(`/driver/${route}/${reference}`))
      await page.goto(new URL(`?${field}=${reference}`, page.url()).href)
      assert.equal((await response).status(), 404)
      await text("Record unavailable.")
      assert.equal(await driverSummary.count(), 0)
      assert.equal(await driverTable.count(), 0)
    }
  }
  await checkDriverDenials("trip", "trips", ["T-402", "T-999"])
  await page.getByRole("link", { name: "Back to all trips" }).click()
  await driverRow("T-401").getByText("E-401", { exact: true }).waitFor()
  await page.goto(new URL("?earning=E-401", page.url()).href)
  await driverRow("T-401").getByText("INR 320.00", { exact: true }).waitFor()
  assert.equal(await driverRow("T-403").count(), 0)
  assert.equal(await page.getByText("E-401B", { exact: true }).count(), 0)
  assert.equal(await page.getByText("E-402", { exact: true }).count(), 0)
  await checkDriverDenials("earning", "earnings", ["E-402", "E-999"])
  await page.getByRole("link", { name: "Back to all trips" }).click()
  await driverRow("T-401").getByText("E-401", { exact: true }).waitFor()
  await logout()
  await login("R-101")
  const riderReplies = page.getByRole("region", { name: "Ticket replies" })
  await riderReplies.getByRole("heading", { name: riderPaymentTicket, exact: true }).waitFor()
  assert.equal(await riderReplies.getByText(paymentReply, { exact: true }).count(), 1)
  await riderReplies.getByRole("heading", { name: riderSafetyTicket, exact: true }).waitFor()
  assert.equal(await riderReplies.getByText(safetyReply, { exact: true }).count(), 1)
  await logout()
  await login("OP-01")
  await page.getByLabel("Ticket ID").fill("TKT-101")
  await page.context().clearCookies()
  await button("Analyse dispute").click()
  await button("Sign in").waitFor()
  assert.equal(await button("Workbench").count(), 0)
  assert.equal(errors.length, 0)
})
