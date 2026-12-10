"""`/demo/*` — the scripted demo's state and its Start / Reset buttons (DEMO ONLY, local).

Mounted only when `DEMO_MODE` is true.
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.auth.deps import require_role
from app.demo import scripted
from app.models.user import User, UserRole

router = APIRouter(prefix="/demo", tags=["demo"])

Viewer = Annotated[
    User,
    Depends(require_role(UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN, UserRole.SOCIETY_MANAGER)),
]
Runner = Annotated[User, Depends(require_role(UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN))]


class DemoTile(BaseModel):
    camera_id: str
    label: str
    crime_class: str


class DemoState(BaseModel):
    enabled: bool = True
    status: str = "idle"
    run_id: str | None = None
    loop_position: float | None = None
    loop_seconds: float | None = None
    tiles: list[DemoTile] = []
    #: incident id -> the second in its evidence video where the crime starts
    markers: dict[str, float] = {}


@router.get("/state", response_model=DemoState)
async def demo_state(_user: Viewer) -> DemoState:
    current = await scripted.state() or {}
    return DemoState(**{k: v for k, v in current.items() if k in DemoState.model_fields})


@router.post("/{action}", response_model=DemoState)
async def demo_command(action: Literal["start", "reset"], _user: Runner) -> DemoState:
    await scripted.command(action)
    current = await scripted.state() or {}
    current["status"] = "starting" if action == "start" else "resetting"
    return DemoState(**{k: v for k, v in current.items() if k in DemoState.model_fields})
