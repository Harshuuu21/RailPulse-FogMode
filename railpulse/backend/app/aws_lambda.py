"""AWS Lambda entry points (see aws/template.yaml).

  api_handler      the whole FastAPI app behind Amazon API Gateway (HTTP API), through Mangum
  monitor_handler  run by Amazon EventBridge Scheduler every minute: re-evaluates every watched journey,
                   which creates alerts and sends the push ones by SMS / email through Amazon SNS

Schema: on Postgres run `python -m scripts.init_db` once (the same as for Vercel). The API never creates
tables at cold start.
"""
from __future__ import annotations

import json
import logging

log = logging.getLogger("railpulse.lambda")
_api = None


def api_handler(event, context):
    global _api
    if _api is None:
        from mangum import Mangum

        from .main import app

        _api = Mangum(app, lifespan="off")
    return _api(event, context)


def init_handler(event, context):
    """CloudFormation custom resource (aws/console-template.yaml): creates the tables and demo data
    once the database exists, the same as `python -m scripts.init_db`. Always answers CloudFormation,
    so a failure rolls the stack back instead of leaving it waiting."""
    import urllib.request

    status, reason = "SUCCESS", "ok"
    if event.get("RequestType") in ("Create", "Update"):
        try:
            from .db import SessionLocal, create_schema
            from .seed import seed_all

            create_schema()
            with SessionLocal() as db:
                seed_all(db)
        except Exception as exc:  # report, never hang the stack
            log.exception("database init failed")
            status, reason = "FAILED", f"{type(exc).__name__}: {exc}"[:500]
    body = json.dumps({
        "Status": status,
        "Reason": reason,
        "PhysicalResourceId": event.get("PhysicalResourceId") or "railpulse-db-init",
        "StackId": event["StackId"],
        "RequestId": event["RequestId"],
        "LogicalResourceId": event["LogicalResourceId"],
    }).encode()
    req = urllib.request.Request(event["ResponseURL"], data=body, method="PUT",
                                 headers={"Content-Type": "", "Content-Length": str(len(body))})
    urllib.request.urlopen(req, timeout=30)
    return status


def monitor_handler(event, context):
    from .db import SessionLocal
    from .fog_lab import monitor_once

    with SessionLocal() as db:
        result = monitor_once(db)
    log.info("monitor %s", json.dumps(result))
    return result
