# RHC-006 · CI smoke check and evidence index

12 December 2026 · EV-01, EV-03 and SEC-08 · Local, offline, no model or dataset

The [workflow](../../../../../.github/workflows/capstone-smoke.yml) uses read-only repository permissions and invokes [the smoke runner](../../../../ci/smoke.py) directly. A failed test returns a nonzero job step status. The [local verifier](../../../../ci/verify_smoke.py) exercises the failure separately with a temporary copy of the backend and tests. Only the copy’s health response changes.

## Replay

From the capstone directory, use the [project setup](../../../../README.md) first. The recorded environment already had the locked project dependencies installed. Python 3.14.7, uv 0.12.5 and pytest 9.2.0 were used.

```sh
uv sync --project backend --locked --offline --no-cache
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

| Check | Outcome |
| --- | --- |
| Installed lock and direct tests | Passed. 22 packages checked and two tests passed with warnings treated as errors. |
| Current working copy | Passed. Exit 0, version 0.1.0. Digest matches the corrected copy. |
| Intentional failure | Failed as expected. The copied health response violates the test contract. Pytest exit 1 propagated through the smoke runner. |
| Correction | Passed. Restoring the original response produced exit 0. The verifier confirmed distinct input digests and no synthetic marker in either output stream. |
| Workflow configuration | Passed local YAML parsing, working directory, read-only permission and final command checks. |
| Hosted CI | Untested. No push, dispatch or deployment. Runner availability and access to actions and package registries remain unverified. |

[Captured local output](local-runs.txt) contains the application version and SHA-256 of the manifest, lockfile, smoke runner and Python source and test inputs. The digest identifies tested inputs even before a commit. It is separate from the staged artefact checksum planned for RHC-030.

Files changed for this task include the workflow, both scripts, project README, task checkpoint, [evidence index](../../index.md) and this evidence directory. The job uses the existing dependencies. No application files were changed.
