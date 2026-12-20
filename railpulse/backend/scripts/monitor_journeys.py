"""Fog Mode worker: re-evaluate every protected journey and create the alerts that are due.

    python -m scripts.monitor_journeys --once           # one pass (e.g. from cron)
    python -m scripts.monitor_journeys --interval 60    # loop, one pass a minute

Safe to run as several copies: an alert's idempotency key is unique, so a change is notified once.
Without the worker the app still works: opening a journey or the notification centre evaluates it.
"""
import argparse
import time

from app.db import SessionLocal
from app.fog_lab import monitor_once


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--once", action="store_true", help="run one pass and exit")
    ap.add_argument("--interval", type=float, default=60.0, help="seconds between passes (default 60)")
    args = ap.parse_args()
    while True:
        with SessionLocal() as db:
            print(monitor_once(db), flush=True)
        if args.once:
            return
        time.sleep(max(5.0, args.interval))


if __name__ == "__main__":
    main()
