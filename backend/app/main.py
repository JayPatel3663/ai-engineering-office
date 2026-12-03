from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import errors
from app.api import auth, projects, tasks
from app.db import get_session

app = FastAPI(title="AI Engineering Office API", version="0.1.0")
errors.install(app)

api = APIRouter(prefix="/api/v1")
api.include_router(auth.router)
api.include_router(projects.router)
api.include_router(tasks.router)
app.include_router(api)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness: the process is up. Does not touch the database."""
    return {"status": "ok"}


@app.get("/readyz")
def readyz(session: Session = Depends(get_session)) -> dict[str, str]:  # noqa: B008
    """Readiness: the database answers."""
    session.execute(text("SELECT 1"))
    return {"status": "ready"}
