from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.db.session import get_db
from app.models.entities import Receipt
from app.services.receipts import (
    ReceiptValidationError,
    confirm_receipt_and_split,
    delete_workspace_receipt,
    find_receipt_match_candidates,
    get_workspace_receipt,
    list_workspace_receipts,
    upload_and_analyze_receipt,
)

router = APIRouter(prefix="/receipts", tags=["Receipt Intelligence & Split Expenses"])


class SplitAllocationInput(BaseModel):
    category_id: str
    amount_minor: int = Field(..., gt=0)
    note: Optional[str] = Field(None, max_length=255)


class ConfirmReceiptRequest(BaseModel):
    transaction_id: Optional[str] = None
    item_categories: dict[str, str] = Field(default_factory=dict)
    allocations: list[SplitAllocationInput] = Field(default_factory=list)
    save_learned_rules: bool = True


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_receipt(
    file: UploadFile = File(...),
    ai_consent_granted: bool = Form(False),
    raw_text_hint: Optional[str] = Form(None),
    transaction_id: Optional[str] = Form(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    raw_bytes = await file.read()
    try:
        return await upload_and_analyze_receipt(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            file_name=file.filename or "receipt.bin",
            content=raw_bytes,
            declared_mime=file.content_type,
            ai_consent_granted=ai_consent_granted,
            raw_text_hint=raw_text_hint,
            transaction_id=transaction_id,
        )
    except ReceiptValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("")
async def list_receipts(
    limit: int = Query(25, ge=1, le=100),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return {
        "workspace_id": ctx.workspace.id,
        "receipts": await list_workspace_receipts(db, ctx.workspace.id, limit=limit),
    }


@router.get("/{receipt_id}")
async def get_receipt(
    receipt_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    data = await get_workspace_receipt(db, ctx.workspace.id, receipt_id)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    return data


@router.get("/{receipt_id}/match-candidates")
async def get_receipt_match_candidates(
    receipt_id: str,
    limit: int = Query(5, ge=1, le=20),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    receipt = (
        await db.execute(
            select(Receipt).where(
                Receipt.id == receipt_id,
                Receipt.workspace_id == ctx.workspace.id,
                Receipt.status != "deleted",
            )
        )
    ).scalar_one_or_none()
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    return {
        "receipt_id": receipt_id,
        "candidates": await find_receipt_match_candidates(db, workspace_id=ctx.workspace.id, receipt=receipt, limit=limit),
    }


@router.post("/{receipt_id}/confirm")
async def confirm_receipt(
    receipt_id: str,
    req: ConfirmReceiptRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await confirm_receipt_and_split(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            receipt_id=receipt_id,
            transaction_id=req.transaction_id,
            item_categories=req.item_categories,
            allocations=[a.model_dump() for a in req.allocations],
            save_learned_rules=req.save_learned_rules,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{receipt_id}")
async def delete_receipt(
    receipt_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    ok = await delete_workspace_receipt(db, workspace_id=ctx.workspace.id, receipt_id=receipt_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    return {"deleted": True, "receipt_id": receipt_id}
