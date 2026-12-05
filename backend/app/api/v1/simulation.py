from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.db.session import get_db
from app.schemas.simulation import (
    SaveSimulationRequest,
    SimulationCompareRequest,
    SimulationPreviewRequest,
)
from app.services.simulation import (
    SCENARIO_TEMPLATES_BY_WORKSPACE,
    compare_simulations,
    delete_saved_simulation,
    list_saved_simulations,
    preview_simulation,
    save_simulation,
)

router = APIRouter(prefix="/simulation", tags=["Financial Digital Twin"])


@router.get("/templates")
async def get_simulation_templates(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    ws_type = ctx.workspace.workspace_type
    return {
        "workspace_id": ctx.workspace.id,
        "workspace_type": ws_type,
        "templates": SCENARIO_TEMPLATES_BY_WORKSPACE.get(ws_type, SCENARIO_TEMPLATES_BY_WORKSPACE["personal"]),
    }


@router.post("/preview")
async def preview_financial_simulation(
    req: SimulationPreviewRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await preview_simulation(
        db,
        workspace_id=ctx.workspace.id,
        workspace_type=ctx.workspace.workspace_type,
        req=req,
    )


@router.post("/compare")
async def compare_financial_simulations(
    req: SimulationCompareRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await compare_simulations(
        db,
        workspace_id=ctx.workspace.id,
        workspace_type=ctx.workspace.workspace_type,
        horizon_days=req.horizon_days,
        scenarios=req.scenarios,
    )


@router.post("/scenarios", status_code=status.HTTP_201_CREATED)
async def create_saved_simulation(
    req: SaveSimulationRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await save_simulation(
        db,
        workspace_id=ctx.workspace.id,
        workspace_type=ctx.workspace.workspace_type,
        user_id=ctx.user.id,
        title=req.title,
        req=req.scenario,
    )


@router.get("/scenarios")
async def get_saved_simulations(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return {
        "workspace_id": ctx.workspace.id,
        "scenarios": await list_saved_simulations(db, workspace_id=ctx.workspace.id),
    }


@router.delete("/scenarios/{scenario_id}")
async def remove_saved_simulation(
    scenario_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    deleted = await delete_saved_simulation(
        db,
        workspace_id=ctx.workspace.id,
        scenario_id=scenario_id,
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved scenario not found")
    return {"success": True, "id": scenario_id}
