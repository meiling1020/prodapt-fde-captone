// Both local servers must use the same certificate for HTTPS and Secure cookies.
import { execFileSync } from "node:child_process"
import { existsSync, mkdirSync, readFileSync } from "node:fs"
import { X509Certificate, createPrivateKey } from "node:crypto"
import { resolve } from "node:path"

const dir = resolve(process.env.COPILOT_TLS_DIR || "../.runtime")
const cert = resolve(dir, "local.crt")
const key = resolve(dir, "local.key")

if (!existsSync(cert) && !existsSync(key)) {
  mkdirSync(dir, { recursive: true, mode: 0o700 })
  // Only generate a new pair on first use. Never replace a user's existing key.
  process.umask(0o077)
  execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes",
    "-days", "30", "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
    "-keyout", key, "-out", cert], { stdio: "pipe" })
  console.log("Created a local HTTPS certificate for 127.0.0.1.")
}

if (!existsSync(cert) || !existsSync(key)) {
  throw new Error("Incomplete HTTPS pair. Restore the missing local.crt or local.key in " + dir)
}
const certificate = new X509Certificate(readFileSync(cert))
if (!certificate.checkIP("127.0.0.1") || Date.parse(certificate.validTo) <= Date.now()
    || !certificate.checkPrivateKey(createPrivateKey(readFileSync(key)))) {
  throw new Error("Check the local HTTPS pair in " + dir + ". See README.md for renewal.")
}
