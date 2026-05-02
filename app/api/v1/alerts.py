from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.middleware.auth import JWTBearer
from app.pipeline.orchestrator import AlertPipeline

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertRequest(BaseModel):
    prompt: str
    user_id: str
    request_id: str


class AlertResponse(BaseModel):
    request_id: str
    status: str
    rule_id: str | None = None
    reason: str
    alert_details: dict | None = None
    trace_id: str | None = None


async def get_pipeline(request: Request) -> AlertPipeline:
    return request.app.state.pipeline


@router.post("/generate", response_model=AlertResponse)
async def generate_alerts(
    payload: AlertRequest,
    pipeline: AlertPipeline = Depends(get_pipeline),
    user_id: str = Depends(JWTBearer()),
):
    if payload.user_id != user_id:
        return AlertResponse(
            request_id=payload.request_id,
            status="rejected",
            rule_id=None,
            reason="user_mismatch",
            alert_details=None,
            trace_id=None,
        )
    result = await pipeline.run(payload.prompt, user_id, payload.request_id)
    return AlertResponse(**result)
