"""Pull a bounded platform alert snapshot into the durable event ledger."""

import argparse
import json

import httpx
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.orm import Session

from ...database import open_database
from ...settings import CAPSTONE_DIR
from ..evidence.geography import CATALOGUE
from .incidents import RULES, correlate
from .ingest import Alert, Importer, drain

class FeedSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=CAPSTONE_DIR / ".env", extra="ignore", hide_input_in_errors=True)

    platform_url: str = Field("", alias="COPILOT_PLATFORM_ALERTS_URL", repr=False)
    platform_token: SecretStr = Field(SecretStr(""), alias="COPILOT_PLATFORM_ALERTS_TOKEN", repr=False)


def _snapshot(client, endpoint, headers):
    url = httpx.URL(endpoint)
    if (not url.host or url.userinfo or
            (url.scheme != "https" and (url.scheme != "http" or url.host not in {"127.0.0.1", "::1", "localhost"}))):
        raise ValueError("Invalid feed endpoint")
    with client.stream("GET", url, headers=headers, follow_redirects=False) as response:
        response.raise_for_status()
        body = bytearray()
        for part in response.iter_bytes(chunk_size=65536):
            body.extend(part)
            if len(body) > 2_000_000:
                raise ValueError("Feed response too large")
    data = json.loads(body)
    if (not isinstance(data, dict) or data.get("status", "ok") != "ok" or
            not isinstance(data.get("alerts"), list) or len(data["alerts"]) > 1000):
        raise ValueError("Invalid feed snapshot")
    return data["alerts"]


def _platform_records(rows):
    for raw in rows:
        try:
            alert = Alert.model_validate(raw)
            if (len(alert.event_id) > 128 or alert.zone not in CATALOGUE["zones"].get(alert.city, ()) or
                    not any(alert.service == service and alert.error_family in signals
                            for service, signals in RULES.values())):
                raise ValueError("Unknown alert dimensions")
            # Keep the same event representation as the existing v4 demo feed for replay.
            yield dict(raw, **alert.model_dump(exclude={"occurred_at"}))
        except ValueError:
            yield None  # The importer counts invalid records without disclosing provider content.


def sync(engine, client, config):
    """Fetch platform alerts and publish them alongside existing incident evidence."""
    importer = Importer(engine)
    result = {"platform": {"status": "disabled"}}
    if config.platform_url:
        token = config.platform_token.get_secret_value()
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            alerts = _snapshot(client, config.platform_url, headers)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            result["platform"] = {"status": "unavailable"}
        else:
            counts = importer.ingest("alerts", _platform_records(alerts))
            result["platform"] = {"status": "partial" if counts["rejected"] else "ok", **counts}

    # A repeat also publishes rows committed before an interrupted run.
    drain(engine)
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        correlate(db)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    config = FeedSettings()
    if not config.platform_url:
        parser.error("Configure COPILOT_PLATFORM_ALERTS_URL before running sync.")
    engine = open_database()
    try:
        with httpx.Client(timeout=5, trust_env=False) as client:
            result = sync(engine, client, config)
        print(json.dumps(result, sort_keys=True))
        return int(any(feed["status"] in {"unavailable", "partial"} for feed in result.values()))
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
