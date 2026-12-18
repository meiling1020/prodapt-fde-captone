"""Shared rolling windows for ticket creation and incident bucket starts."""

from datetime import datetime, timedelta
from typing import Literal, get_args
from zoneinfo import ZoneInfo

Window = Literal["all", "1h", "24h", "7d"]
WINDOWS = get_args(Window)


def display_zone(region: str | None) -> ZoneInfo:
    return ZoneInfo("America/New_York" if region == "NYC" else "Asia/Kolkata")


def window_start(window: Window, end: datetime) -> datetime | None:
    if window == "all":
        return None
    return end - timedelta(hours={"1h": 1, "24h": 24, "7d": 168}[window])
