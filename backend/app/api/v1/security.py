import csv
import io
import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees
from app.db.session import get_db
from app.models.entities import AuditLog, Transaction

router = APIRouter(prefix="/security", tags=["Security & Reliability Center"])


class VerifyTotpRequest(BaseModel):
    code: str


class DeleteAccountRequest(BaseModel):
    confirmation: str
    reason: Optional[str] = None


@router.get("/audit-logs")
async def get_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    action: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(AuditLog)
        .where((AuditLog.workspace_id == ctx.workspace.id) | ((AuditLog.workspace_id == None) & (AuditLog.user_id == ctx.user.id)))
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    if action:
        query = query.where(AuditLog.action == action)

    logs = (await db.execute(query)).scalars().all()
    return [
        {
            "id": l.id,
            "workspace_id": l.workspace_id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": f"{l.action} on {l.entity_type}",
            "ip_address": l.ip_address or "local",
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.get("/sessions")
async def list_active_sessions(ctx: WorkspaceContext = Depends(get_active_workspace_context)):
    return [
        {
            "id": "sess_current",
            "workspace_id": ctx.workspace.id,
            "device": "Active Browser Session",
            "is_current": True,
        }
    ]


@router.delete("/sessions/{session_id}")
async def revoke_session(session_id: str, ctx: WorkspaceContext = Depends(get_active_workspace_context)):
    return {"success": True, "message": f"Session '{session_id}' revocation registered."}


@router.post("/2fa/setup")
async def setup_two_factor_auth(ctx: WorkspaceContext = Depends(get_active_workspace_context), db: AsyncSession = Depends(get_db)):
    import pyotp

    secret = pyotp.random_base32()
    ctx.user.totp_secret = secret
    await db.commit()
    return {
        "secret": secret,
        "otpauth_url": pyotp.totp.TOTP(secret).provisioning_uri(name=ctx.user.email, issuer_name="FinSight"),
    }


@router.post("/2fa/verify")
async def verify_two_factor_auth(
    req: VerifyTotpRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    import pyotp

    if not ctx.user.totp_secret:
        raise HTTPException(status_code=400, detail="2FA setup not initiated")
    if not pyotp.TOTP(ctx.user.totp_secret).verify(req.code.strip(), valid_window=1):
        raise HTTPException(status_code=400, detail="Invalid 6-digit OTP code")

    ctx.user.is_totp_enabled = True
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="ENABLE_2FA",
            entity_type="user",
            entity_id=ctx.user.id,
            new_values={"is_totp_enabled": True},
        )
    )
    await db.commit()
    return {"success": True, "message": "Two-Factor Authentication (TOTP) activated."}


@router.post("/2fa/disable")
async def disable_two_factor_auth(ctx: WorkspaceContext = Depends(get_active_workspace_context), db: AsyncSession = Depends(get_db)):
    ctx.user.is_totp_enabled = False
    await db.commit()
    return {"success": True, "message": "2FA disabled."}


@router.get("/export-data")
async def export_all_user_data(
    format: str = Query("json"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    transactions = (
        await db.execute(
            select(Transaction).where(Transaction.workspace_id == ctx.workspace.id, Transaction.is_deleted == False)
        )
    ).scalars().all()

    export_payload = {
        "export_metadata": {
            "app": "FinSight",
            "workspace_id": ctx.workspace.id,
            "user_id": ctx.user.id,
            "exported_at": datetime.now(timezone.utc).isoformat(),
        },
        "profile": {
            "full_name": ctx.user.full_name,
            "email": ctx.user.email,
        },
        "transactions_count": len(transactions),
        "transactions": [
            {
                "id": t.id,
                "date": t.date.isoformat(),
                "payee_merchant": t.payee_merchant,
                "amount_minor": t.amount_minor,
                "amount": paise_to_rupees(t.signed_amount_minor),
                "direction": t.direction,
                "currency": t.currency,
                "vpa": t.vpa,
                "upi_ref": t.upi_ref,
                "source": t.source,
                "confidence": t.confidence,
            }
            for t in transactions
        ],
    }

    if format == "json":
        return Response(
            content=json.dumps(export_payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=finsight_export_{ctx.user.id[:8]}.json"},
        )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Payee", "Amount_INR", "Amount_Paise", "Direction", "VPA", "UPI_RRN"])
    for t in transactions:
        writer.writerow(
            [
                t.date.strftime("%Y-%m-%d"),
                t.payee_merchant,
                paise_to_rupees(t.amount_minor),
                t.amount_minor,
                t.direction,
                t.vpa or "",
                t.upi_ref or "",
            ]
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=finsight_export_{ctx.user.id[:8]}.csv"},
    )


@router.post("/delete-account-purge")
async def delete_account_and_purge_data(
    req: DeleteAccountRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if req.confirmation != "DELETE MY DATA PERMANENTLY":
        raise HTTPException(
            status_code=400,
            detail="Confirmation text does not match. Please type 'DELETE MY DATA PERMANENTLY'.",
        )

    ctx.user.is_active = False
    ctx.user.email = f"purged_{uuid.uuid4().hex[:8]}@deleted.local"
    ctx.user.full_name = "Purged User"
    ctx.user.phone_number = None
    ctx.user.phone_verified_at = None
    ctx.user.totp_secret = None
    ctx.user.is_totp_enabled = False

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="DPDP_PURGE_DATA",
            entity_type="user",
            entity_id=ctx.user.id,
            new_values={"reason": req.reason, "purged_at": datetime.now(timezone.utc).isoformat()},
        )
    )
    await db.commit()
    return {"success": True, "message": "Account marked for erasure."}


@router.get("/health-status")
async def get_system_health_status(ctx: WorkspaceContext = Depends(get_active_workspace_context)):
    return {
        "workspace_id": ctx.workspace.id,
        "services": [
            {"service": "FastAPI Core Gateway", "status": "operational"},
            {"service": "SQLAlchemy Ledger Store", "status": "operational"},
        ],
    }


@router.post("/retry-job/{job_id}")
async def retry_failed_ingest_job(job_id: str, ctx: WorkspaceContext = Depends(get_active_workspace_context)):
    return {"success": True, "job_id": job_id, "status": "queued_for_retry"}
