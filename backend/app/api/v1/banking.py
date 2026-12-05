from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_current_user, require_workspace_role
from app.db.session import get_db
from app.models.entities import User
from app.services.banking.provider import (
    ONBOARDING_ACCOUNT_TYPES,
    SandboxAccountAggregatorProvider,
    get_banking_provider,
    normalize_account_type,
    normalize_ownership_type,
)
from app.services.ledger_service import LedgerServiceError, create_account_with_opening_ledger

router = APIRouter(prefix="/banking", tags=["Banking Integrations & Onboarding"])


class DiscoverAccountsRequest(BaseModel):
    institution_code: str = Field(..., min_length=2, max_length=20)
    account_number_hint: str = Field(..., min_length=4, max_length=32)
    account_type: Optional[str] = None
    opening_balance_minor: int = Field(0, ge=0)


class ConnectAccountItem(BaseModel):
    account_name: str = Field(..., min_length=2, max_length=150)
    bank_name: str = Field(..., min_length=2, max_length=100)
    account_number_mask: str = Field(..., min_length=4, max_length=50)
    account_type: str = Field(default="savings")
    ownership_type: str = Field(default="personal")
    initial_balance_minor: int = Field(0, ge=0)
    integration_provider: Optional[str] = Field(default="manual", max_length=50)
    external_account_ref: Optional[str] = Field(default=None, max_length=120)


class ConnectAccountsBatchRequest(BaseModel):
    accounts: List[ConnectAccountItem] = Field(..., min_length=1, max_length=10)
    mark_onboarding_complete: bool = True


@router.get("/institutions")
async def list_supported_institutions(
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    provider = get_banking_provider()
    institutions = provider.list_institutions()
    return {
        "supported_account_types": list(ONBOARDING_ACCOUNT_TYPES),
        "supported_ownership_types": ["personal", "family", "joint"],
        "institutions": [
            {
                "code": inst.code,
                "name": inst.name,
                "ifsc_prefix": inst.ifsc_prefix,
                "supports_account_discovery": inst.supports_account_discovery,
                "supports_statement_import": inst.supports_statement_import,
                "supported_account_types": list(inst.supported_account_types),
                "integration_mode": inst.integration_mode,
            }
            for inst in institutions
        ],
    }


@router.post("/discover")
async def discover_bank_accounts(
    req: DiscoverAccountsRequest,
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    provider = SandboxAccountAggregatorProvider()
    try:
        discovered = provider.discover_accounts(
            institution_code=req.institution_code,
            account_hint=req.account_number_hint,
            account_type=req.account_type,
            opening_balance_minor=req.opening_balance_minor,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return {
        "requires_explicit_ownership_classification": True,
        "accounts": [
            {
                "institution_code": item.institution_code,
                "bank_name": item.bank_name,
                "account_name": item.account_name,
                "account_number_mask": item.account_number_mask,
                "suggested_account_type": item.suggested_account_type,
                "supports_auto_classification": item.supports_auto_classification,
                "available_balance_minor": item.available_balance_minor,
                "posted_balance_minor": item.posted_balance_minor,
                "currency": item.currency,
                "integration_provider": item.integration_provider,
                "external_account_ref": item.external_account_ref,
                "retrieved_at": item.retrieved_at.isoformat(),
            }
            for item in discovered
        ],
    }


@router.post("/workspaces/{ws_id}/connect", status_code=status.HTTP_201_CREATED)
async def connect_bank_accounts(
    req: ConnectAccountsBatchRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(require_workspace_role({"owner", "parent_guardian", "business_manager"})),
    db: AsyncSession = Depends(get_db),
):
    created_accounts = []
    base_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    ws_id = ctx.workspace.id
    ws_currency = ctx.workspace.currency
    user_id = ctx.user.id

    for idx, item in enumerate(req.accounts):
        try:
            acc_type = normalize_account_type(item.account_type)
            own_type = normalize_ownership_type(item.ownership_type)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

        item_key = f"{base_key}:{idx}" if base_key else None
        try:
            _, body, _ = await create_account_with_opening_ledger(
                db,
                workspace_id=ws_id,
                currency=ws_currency,
                user_id=user_id,
                account_name=item.account_name,
                bank_name=item.bank_name,
                account_number_mask=item.account_number_mask,
                account_type=acc_type,
                ownership_type=own_type,
                initial_balance_minor=item.initial_balance_minor,
                is_demo=False,
                is_simulated=False if (item.integration_provider or "").startswith("open_banking") else True,
                integration_provider=item.integration_provider or "manual",
                external_account_ref=item.external_account_ref,
                mark_onboarding_complete=req.mark_onboarding_complete,
                idempotency_key=item_key,
            )
            created_accounts.append(body)
        except LedgerServiceError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": exc.message, "details": exc.details},
            ) from exc

    return {
        "connected_count": len(created_accounts),
        "onboarding_completed": bool(req.mark_onboarding_complete and created_accounts),
        "accounts": created_accounts,
    }
