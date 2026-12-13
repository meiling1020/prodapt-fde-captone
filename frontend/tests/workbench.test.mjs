import test from "node:test"
import assert from "node:assert/strict"
import { execFileSync, spawn } from "node:child_process"
import { randomBytes } from "node:crypto"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { setTimeout as wait } from "node:timers/promises"
import { chromium } from "playwright-core"
import { createServer } from "vite"

test("Rider receipts, Support assignment, session lifecycle and role navigation", async t => {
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
  execFileSync(python, ["-m", "app.seed"], { cwd: "../backend", env: { ...env, ...passwords } })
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
  }
  await page.goto(server.resolvedUrls.local[0])
  await button("Submit report").waitFor()
  assert.equal(await button("Workbench").count(), 0)
  assert.equal(await page.getByLabel("Custom").count(), 0)
  await button("Submit report").click()
  await text("C-101")
  assert.equal(await page.getByText(/T-101|DEMO-FARE|₹100|approval|safety queue/i).count(), 0)
  await button("Submit another report").click()
  await page.getByLabel("Safety concern").check()
  await button("Submit report").click()
  await text("C-202")
  assert.equal(await page.getByText(/S1|safety queue|deadline/i).count(), 0)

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
  await button("Analyse dispute").click()
  await text("₹100.00")
  await text("DEMO-FARE-v1 §2")
  await text("T-101")
  await text("Submit for independent refund approval")
  await text("Rules only")
  await text("Showing rules-based findings.")

  // Keep real authentication and fare evidence. Change only model fields in the test response.
  const analysis = "**/cases/C-101/analysis"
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
  await page.setViewportSize({ width: 375, height: 800 })
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.getByLabel("Case reference").fill("C-202")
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
  await button("Analyse dispute").click()
  await page.getByRole("alert").waitFor()
  await logout()
  for (const [id, heading] of [["ADM-01", "Admin account"], ["D-100", "Driver account"]]) {
    await login(id)
    await text(heading)
    assert.equal(await button("Workbench").count(), 0)
    assert.equal(await button("Rider report").count(), 0)
    await logout()
  }
  await login("OP-01")
  await page.context().clearCookies()
  await button("Analyse dispute").click()
  await button("Sign in").waitFor()
  assert.equal(await button("Workbench").count(), 0)
  assert.equal(errors.length, 0)
})
