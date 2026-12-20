"""Request-level helpers shared by the routers: which private demo (sandbox) a request belongs to."""
from fastapi import Header, HTTPException

from .models import TrainRun
from .seed import normal_code


def sandbox_code(x_sandbox: str | None = Header(default=None)) -> str:
    """The reviewer's private demo, sent by the app as the X-Sandbox header (none = the shared demo)."""
    return normal_code(x_sandbox)


def ensure_same_sandbox(run: TrainRun, code: str) -> None:
    """Changes are only allowed inside your own demo, so two reviewers never disturb each other."""
    if run.sandbox_code is not None and run.sandbox_code != code:
        raise HTTPException(403, "This journey belongs to another demo, so it can't be changed from here. "
                                 "You can still read it.")
