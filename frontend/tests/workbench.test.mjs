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

test("Protected Support workbench, incident board and role navigation", async t => {
  // Keep generated passwords, the temporary certificate and database out of the project.
  const dir = mkdtempSync(join(tmpdir(), "ride-ui-"))
  const python = ".venv/bin/python"
  const keys = {
    "OP-01": "COPILOT_SUPPORT_PASSWORD", "OP-02": "COPILOT_SECOND_SUPPORT_PASSWORD",
    "ADM-01": "COPILOT_ADMIN_PASSWORD", "D-100": "COPILOT_DRIVER_PASSWORD",
  }
  const passwords = {}
  for (const key of Object.values(keys)) passwords[key] = randomBytes(24).toString("hex")
  const env = {
    ...process.env, COPILOT_DB_PATH: join(dir, "test.sqlite3"),
    // Real test requests stay offline even if the developer configured model names.
    RHC_OPENAI_MODEL: "", RHC_LOCAL_SLM_MODEL: "",
    COPILOT_PAYMENT_TOKEN_KEY: randomBytes(32).toString("hex"),
  }
  let backend, server, browser
  t.after(async () => {
    await browser?.close()
    await server?.close()
    if (backend && backend.exitCode === null) {
      const exited = new Promise(resolve => backend.once("exit", resolve))
      backend.kill()
      await exited
    }
    rmSync(dir, { recursive: true, force: true })
  })
  // Start from an empty directory, just like a fresh checkout.
  process.env.COPILOT_TLS_DIR = dir
  execFileSync(process.execPath, ["scripts/local-tls.mjs"])
  // Publish the incident and GPS jump through the normal importer in this database only.
  execFileSync("backend/.venv/bin/python", ["frontend/tests/seed_workbench.py"], {
    cwd: "..", env: { ...env, ...passwords, PYTHONPATH: ["backend", "."].join(delimiter) },
  })
  // Let the OS pick an unused port. Only connect to our own test server.
  backend = spawn(python, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "0",
    "--ssl-keyfile", join(dir, "local.key"), "--ssl-certfile", join(dir, "local.crt"),
    "--no-access-log"], { cwd: "../backend", env })
  let startup = ""
  backend.stderr.on("data", chunk => { startup += chunk })
  for (let i = 0; i < 100 && !startup.includes("Uvicorn running") && backend.exitCode === null; i++) {
    await wait(100)
  }
  const port = startup.match(/Uvicorn running on https:\/\/127\.0\.0\.1:(\d+)/)?.[1]
  assert.ok(port, "Temporary HTTPS backend did not start")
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
  const errors = []
  page.on("pageerror", () => errors.push("Page error"))
  const button = name => page.getByRole("button", { name, exact: true })
  const text = value => page.getByText(value, { exact: true }).waitFor()
  async function login(id) {
    await button("Sign in").click()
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
  await button("Submit report").waitFor()
  assert.equal(await button("Workbench").count(), 0)
  assert.equal(await page.getByLabel("Custom").count(), 0)
  await button("Submit report").click()
  await text("TKT-101")
  assert.equal(await page.getByRole("main").getByText(/\bT-101\b|DEMO-FARE|₹100|approval|safety queue/i).count(), 0)
  await button("Submit another report").click()
  await page.getByLabel("Safety concern").check()
  await button("Submit report").click()
  await text("TKT-202")
  assert.equal(await page.getByRole("main").getByText(/S1|safety queue|deadline/i).count(), 0)

  // A failed sign-in must not expose the workbench.
  await button("Sign in").click()
  await page.getByLabel("Account ID").fill("OP-01")
  await page.getByLabel("Password").fill(randomBytes(16).toString("hex"))
  await page.locator("form").getByRole("button", { name: "Sign in" }).click()
  await text("Check your account ID and password.")
  assert.equal(await button("Workbench").count(), 0)
  await button("Rider report").click()
  await login("OP-01")
  await page.reload()
  const nav = page.getByRole("navigation", { name: "Main" })
  await nav.getByRole("button", { name: "Workbench", exact: true }).waitFor()
  assert.equal(await button("Workbench").getAttribute("aria-current"), "true")
  const sidebarLabels = () => nav.locator(".sidebar-tab").allTextContents()
  assert.deepEqual(await sidebarLabels(), ["Workbench", "Incidents", "Rider report"])
  await button("Support tickets").waitFor()
  await page.getByRole("table", { name: "Assigned Support tickets" })
    .getByRole("columnheader", { name: "Ticket ID", exact: true }).waitFor()
  assert.equal(await button("Safety queue").count(), 0)
  assert.ok(await button("Incidents").isEnabled())
  // Desktop navigation sits beside the work area, with a visible current page.
  const sidebar = await page.locator(".sidebar").boundingBox()
  const content = await page.getByRole("main").boundingBox()
  assert.ok(sidebar && content && sidebar.x + sidebar.width <= content.x)
  await button("Analyse dispute").click()
  await text("₹100.00")
  await text("DEMO-FARE-v1 §2")
  await text("T-101")
  await text("Submit for independent refund approval")
  await text("Rules only")
  await text("Showing rules-based findings.")
  await text("Verified fare")
  await text("₹500.00")
  await text("Prior correction")
  await text("₹40.00")
  await text("Coarse trip map")
  await text("DEMO-A")
  await text("DEMO-B")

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
  await text("Copilot chat")
  const question = page.getByLabel("Ticket question")
  assert.equal(await page.getByLabel("Ticket ID").inputValue(), "TKT-101")
  await question.fill("Analyse dispute")
  await button("Ask about this ticket").click()
  await text("₹100.00")
  await question.fill("Why was the fare higher?")
  await button("Ask about this ticket").click()
  await page.getByText(/settled fare of ₹640.00 was ₹260.00 higher/).waitFor()
  await text("DEMO-FARE-v1 §2")
  // The UI must show a restricted response and clear the typed question.
  await question.fill("What is the rider's home address?")
  await button("Ask about this ticket").click()
  await text("This question is restricted. Try asking why the fare was higher, how much can be refunded, or which fare policy applies.")
  assert.equal(await question.inputValue(), "")
  assert.equal(await page.getByText("DEMO-A", { exact: true }).count(), 0)

  await button("TKT-102").click()
  assert.equal(await question.count(), 0)
  assert.equal(await button("TKT-203").count(), 0)
  await button("TKT-301").click()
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
  await button("Analyse dispute").click()
  await text("₹100.00")
  await page.setViewportSize({ width: 375, height: 800 })
  const compactSidebar = await page.locator(".sidebar").boundingBox()
  const compactContent = await page.getByRole("main").boundingBox()
  assert.ok(compactSidebar && compactContent && compactSidebar.y + compactSidebar.height <= compactContent.y)
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.getByLabel("Ticket ID").fill("TKT-202")
  assert.equal(await page.getByText("Model status", { exact: true }).count(), 0)
  assert.equal(await page.getByText("₹100.00", { exact: true }).count(), 0)
  await button("Analyse dispute").click()
  await page.getByRole("alert").waitFor()
  await button("Rider report").click()
  await page.getByLabel("Custom").check()
  await page.getByLabel("Rider ID").fill("R-123")
  await page.getByLabel("Description").fill("Please check the fare")
  await button("Submit report").click()
  await text("Report received")
  await button("Workbench").click()
  await button("Analyse dispute").click()
  await text("Manual review needed")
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
  assert.deepEqual(await sidebarLabels(), ["Workbench", "Rider report"])
  await page.getByRole("table", { name: "Safety reports" })
    .getByRole("columnheader", { name: "Safety report", exact: true }).waitFor()
  await button("TKT-202").click()
  await text("TKT-202 · Immediate danger")
  await page.locator("dt").getByText("Queue receipt", { exact: true }).waitFor()
  await text("Routing deadline")
  await text("Human acknowledgement")
  await page.locator("dd").getByText("Pending", { exact: true }).waitFor()
  await text("Next 15 minutes")
  // A click would auto-scroll and hide a regression in the sidebar layout.
  for (const edge of ["top", "bottom"]) {
    await page.evaluate(edge => window.scrollTo(0, edge === "top" ? 0 : document.body.scrollHeight), edge)
    for (const label of ["Admin · ADM-01", "Sign out"]) {
      const box = await button(label).boundingBox()
      assert.ok(box && box.y >= 0 && box.y + box.height <= page.viewportSize().height,
        `${label} should be visible at the ${edge} of the workbench`)
    }
  }
  await button("Verify Safety Agent guidance").click()
  await text("Safety Agent guidance checked for this case.")
  await page.locator("dd").getByText("Pending", { exact: true }).waitFor()
  assert.equal(await page.getByText("I cannot get out of the vehicle safely right now.").count(), 0)
  assert.equal(await button("Acknowledge").count(), 0)
  await button("S2").click()
  await button("TKT-302").waitFor()
  await button("S4").click()
  await button("TKT-205").waitFor()
  await button("S1").click()
  await button("TKT-202").click()
  await text("TKT-202 · Immediate danger")
  await button("Refresh queue").click()
  await page.locator("dd").getByText("Pending", { exact: true }).waitFor()
  await button("Support tickets").click()
  await text("No Support tickets assigned.")
  assert.equal(await page.getByRole("table", { name: "Safety reports" }).count(), 0)
  await button("Admin · ADM-01").click()
  await text("Admin account")
  await logout()

  await login("D-100")
  await text("Driver account")
  assert.deepEqual(await sidebarLabels(), [])
  assert.equal(await button("Safety queue").count(), 0)
  assert.equal(await button("My trips").count(), 0)
  await logout()
  await login("OP-01")
  await page.context().clearCookies()
  await button("Analyse dispute").click()
  await button("Sign in").waitFor()
  assert.equal(await button("Workbench").count(), 0)
  assert.equal(errors.length, 0)
})
