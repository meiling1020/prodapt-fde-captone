# Local setup, API and regions

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Run locally

Follow the [README quick start](../../README.md#quick-start) for dependencies and first setup. For normal restarts, run `npm run api` and `npm run dev` in separate terminals from `frontend/`. See the [backend health check](#backend-only-health-check) to test the API on its own.

## Run the React console

Open [RideDesk](https://127.0.0.1:5173/). Vite forwards requests under `/api/`. Stop either server with Ctrl+C.

**HTTPS troubleshooting.** Both commands share the local certificate pair under `.runtime/`. If a browser shows a warning, compare its SHA-256 fingerprint to the fingerprint below. The health check should return `{"status":"ok"}`. Run these from `frontend/`.

```sh
openssl x509 -in ../.runtime/local.crt -outform der | openssl dgst -sha256 -binary | openssl base64
curl --cacert ../.runtime/local.crt --silent --show-error --fail --max-time 5 https://127.0.0.1:5173/api/health
```

If the certificate expired, stop both servers, move `local.crt` and `local.key` to a private location, and restart both servers to generate a fresh pair. Keep the private key local.

<a name="try-the-protected-case"></a>

## Try the protected ticket

Run `npm run seed` from `frontend/` with the API stopped. Set a distinct **8–256 character** password for each primary account in the table below. The same command provisions eight Admins, eight Support Agents, the Rider and Driver accounts, and the bundled demo records.

The seed reads its records from `data/samples/`. It generates unique passwords for the 14 additional reviewers on a fresh device and prints the path to a private `*.demo-team-logins-*.tsv` file beside the configured database. The four primary accounts accept passwords from the environment, the private `.env`, or the prompt. [Demo setup](../../data/samples/demo_setup.json) · [Licence manifest](../../data/samples/licences/manifest.json)

| Account | Demo access | Password variable for unattended setup |
| --- | --- | --- |
| OP-01 | Support, including the assigned TKT-101 fare dispute | `COPILOT_SUPPORT_PASSWORD` |
| ADM-01 | All Admin grants, including Safety, Compliance and approvals | `COPILOT_ADMIN_PASSWORD` |
| R-101 | Rider report submission | `COPILOT_RIDER_PASSWORD` |
| D-100 | [Own trips and earnings](DRIVER_AND_LICENCES.md#try-the-driver-views) | `COPILOT_DRIVER_PASSWORD` |

New Workbench samples go to a randomly selected reviewer among those eligible for that queue with the fewest open or in-review tickets. Linked Safety follow-ups stay together. TKT-101 and TKT-302 start with their walkthrough accounts. Rerunning the seed preserves active passwords, existing assignments and case evidence. It also refreshes supported legacy fixtures and retains the history of retired demo accounts.

**Verification passed.** Ran `npm run seed` twice against a temporary SQLite database. Checked both eight-person rosters, all 14 generated passwords, the login file permissions and assignment preservation on replay. Ran `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/security/test_access.py -q -W error` from `capstone/`. All 22 tests passed.

For unattended setup, set the password variables in your private capstone `.env`. If needed, copy [`.env.example`](../../.env.example) first. Exported variables take precedence. Blank values allow the interactive prompt for accounts that need setup.

SQLite defaults to `.runtime/copilot.sqlite3`. Set `COPILOT_DB_PATH` in the private `.env` to use a different file. Relative paths start at the capstone folder, and an exported value takes precedence. The seed and API use the same setting. For a fresh setup alongside an older database, choose a new path and run the seed to create the current schema and load the fixtures. See [API sign-in and session checks](#api-authentication).

## Backend-only health check

This loopback health check uses HTTP and needs no credentials. Use the HTTPS startup for authenticated workflows.

Use Python 3.11 or later and uv. The initial installation may need registry access. The locked environment lives in `backend/.venv/`.

```sh
uv sync --project backend --locked
backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765 --no-access-log
```

From another terminal, check the running service.

```sh
curl --fail --silent --show-error --max-time 5 http://127.0.0.1:8765/health
```

Expect `{"status":"ok"}`. Press Ctrl+C in the server terminal to stop it.

## API authentication

Ticket routes use `/tickets` and return `ticket_id` with the `TKT-` prefix. For example, use `GET /tickets/TKT-101`. Reports, Safety, chat and approvals use the same ticket reference. Put `follow_up_ticket_id` on a new Safety follow-up submission.

- Start the HTTPS API with `npm run api` from `frontend/`.
- Use a client that trusts the local certificate and retains cookies at `https://127.0.0.1:8765`.
- Send `X-Copilot-Request: 1` on browser-session POST requests. When an Origin header is present, it must match the API origin.

1. POST `/auth/login` with JSON fields `account_id` and `password`. The server sets a one-hour Secure, HttpOnly, SameSite=Strict cookie. The caller cannot supply roles or grants.
2. GET `/auth/me` to see the effective permissions, then GET `/tickets/TKT-101` to check assignment. The response contains the ticket ID, category, safe title, workflow status and server creation time.
3. POST `/auth/logout` to invalidate the session. Another protected read returns 401.

Passwords use Argon2id. The server stores session token digests and invalidates sessions when role, grants, active status or password hash changes.

## Regional views

On regional routes, send the optional `X-RideDesk-Region` header with `NYC`, `Bengaluru` or `Unknown`. Unsupported values return 422. Omitting it requests all records available under the existing grants and ownership rules. This is a view filter within one SQLite database. Anyone authorised for both cities can switch between them.

Ticket views use registered trip provenance. Region-scoped audit results exclude events without ticket links. Use the combined view for system events. Incident requests intersect the selected region with city grants. Out-of-region ticket, proposal and incident lookups return 404. See [regional checks](../../tests/operations/test_regions.py).
