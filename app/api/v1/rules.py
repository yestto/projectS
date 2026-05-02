from fastapi import APIRouter, Request

from app.models.rule import Rule

router = APIRouter(prefix="/rules", tags=["rules"])


@router.get("/active", response_model=list[Rule])
async def list_active_rules(request: Request):
    repo = request.app.state.rule_repository
    return await repo.get_active_rules()
