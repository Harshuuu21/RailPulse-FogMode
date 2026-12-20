from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import sandbox_code
from ..models import ADMIN, OPERATOR, User
from ..security import require_roles
from ..seed import create_demo_runs

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/demo/reset")
def reset_demo(db: Session = Depends(get_db), _: User = Depends(require_roles(ADMIN, OPERATOR)),
               sandbox: str = Depends(sandbox_code)):
    """Start fresh demo journeys in this demo. Old runs are archived, never deleted."""
    return {"run_ids": create_demo_runs(db, sandbox=sandbox)}
