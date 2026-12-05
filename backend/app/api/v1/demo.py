from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.config import settings
from app.core.money import rupees_to_paise
from app.db.session import get_db
from app.models.entities import Account, Category, Transaction
from app.services.parsers.base import generate_dedupe_hash

router = APIRouter(prefix="/demo", tags=["Demo Seed Generator"])


@router.post("/seed")
async def seed_full_demo_dataset(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Seeds synthetic 6-month Indian INR transactions inside the authenticated user's
    authorized workspace. Gated out in production and requires authentication.
    """
    if settings.ENVIRONMENT.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo seeding endpoint is disabled in production",
        )

    now = datetime.now(timezone.utc)
    user = ctx.user
    ws = ctx.workspace

    cat_res = await db.execute(select(Category))
    categories = {c.name: c for c in cat_res.scalars().all()}
    if not categories:
        return {"status": "error", "message": "Categories must be initialized first"}

    acc_res = await db.execute(
        select(Account).where(Account.workspace_id == ws.id, Account.is_demo == True, Account.is_active == True)
    )
    account = acc_res.scalars().first()
    if not account:
        initial_minor = rupees_to_paise(24500)
        account = Account(
            workspace_id=ws.id,
            user_id=user.id,
            account_name="HDFC Bank (Demo Exploration)",
            account_number_mask="XX4392",
            bank_name="HDFC Bank",
            account_type="savings",
            ownership_type="personal",
            available_balance_minor=initial_minor,
            posted_balance_minor=initial_minor,
            currency="INR",
            is_simulated=True,
            is_demo=True,
            integration_provider="demo_seed",
        )
        db.add(account)
        await db.flush()

    tx_templates = [
        {"payee": "House Landlord", "vpa": "landlord@icici", "cat": "Housing & Rent", "amt": -9500.0, "day": 26, "desc": "UPI/Monthly Rent"},
        {"payee": "HDFC Personal Loan EMI", "vpa": "hdfcloan@hdfcbank", "cat": "Loans & EMIs", "amt": -4800.0, "day": 18, "desc": "AUTO-DEBIT/LOAN-EMI"},
        {"payee": "Netflix India", "vpa": "netflix@citi", "cat": "Entertainment & OTT", "amt": -499.0, "day": 15, "desc": "UPI/NETFLIX/SUB"},
        {"payee": "Reliance Jio Fiber", "vpa": "jio@axisbank", "cat": "Bills & Utilities", "amt": -599.0, "day": 10, "desc": "UPI/JIO/FIBER-RECHARGE"},
        {"payee": "Spotify Premium", "vpa": "spotify@yesbank", "cat": "Entertainment & OTT", "amt": -119.0, "day": 22, "desc": "UPI/SPOTIFY/MUSIC"},
        {"payee": "Tech Corp Private Ltd", "vpa": "techcorp@hdfcbank", "cat": "Salary & Income", "amt": 36000.0, "day": 25, "desc": "ACH/SALARY-CREDIT"},
        {"payee": "Swiggy UPI", "vpa": "swiggy@icici", "cat": "Food & Dining", "amt": -280.0, "day": 3, "desc": "UPI/SWIGGY/FOOD"},
        {"payee": "Swiggy UPI", "vpa": "swiggy@icici", "cat": "Food & Dining", "amt": -420.0, "day": 12, "desc": "UPI/SWIGGY/FOOD"},
        {"payee": "Zomato", "vpa": "zomato@paytm", "cat": "Food & Dining", "amt": -350.0, "day": 8, "desc": "UPI/ZOMATO/DINNER"},
        {"payee": "Zepto Quick Delivery", "vpa": "zepto@okhdfcbank", "cat": "Groceries & Essentials", "amt": -320.0, "day": 5, "desc": "UPI/ZEPTO/GROCERY"},
        {"payee": "Blinkit", "vpa": "blinkit@axis", "cat": "Groceries & Essentials", "amt": -490.0, "day": 16, "desc": "UPI/BLINKIT/ORDER"},
        {"payee": "Uber India", "vpa": "uber@hdfcbank", "cat": "Transport & Travel", "amt": -240.0, "day": 7, "desc": "UPI/UBER/CAB-RIDE"},
        {"payee": "HPCL Petrol Station", "vpa": "hpcl@icici", "cat": "Transport & Travel", "amt": -850.0, "day": 14, "desc": "UPI/HPCL/FUEL"},
        {"payee": "Amazon India", "vpa": "amazonpay@apl", "cat": "Shopping & E-Commerce", "amt": -699.0, "day": 11, "desc": "UPI/AMAZON/ORDER"},
        {"payee": "Apollo Pharmacy", "vpa": "apollo@okhdfcbank", "cat": "Health & Medical", "amt": -380.0, "day": 20, "desc": "UPI/APOLLO/MEDS"},
        {"payee": "Rahul Sharma (Friend)", "vpa": "rahul@okaxis", "cat": "UPI P2P & Personal", "amt": -600.0, "day": 17, "desc": "UPI/SPLIT/WEEKEND-TRIP"},
    ]

    inserted_count = 0

    for month_offset in range(5, -1, -1):
        target_month = now.month - month_offset
        target_year = now.year
        while target_month <= 0:
            target_month += 12
            target_year -= 1

        for idx, t in enumerate(tx_templates):
            tx_day = min(t["day"], 28)
            tx_date = datetime(target_year, target_month, tx_day, 14, 30, tzinfo=timezone.utc)
            ref_code = f"432190{month_offset:02d}{idx:04d}"
            dedupe = generate_dedupe_hash(
                user_id=user.id,
                account_id=account.id,
                date=tx_date.replace(tzinfo=None),
                amount=t["amt"],
                upi_ref=ref_code,
                payee=t["payee"],
            )

            exists = await db.execute(
                select(Transaction).where(Transaction.workspace_id == ws.id, Transaction.dedupe_hash == dedupe)
            )
            if exists.scalars().first():
                continue

            cat_obj = categories.get(t["cat"])
            signed_minor = rupees_to_paise(t["amt"])
            direction = "credit" if signed_minor >= 0 else "debit"
            db.add(
                Transaction(
                    workspace_id=ws.id,
                    user_id=user.id,
                    account_id=account.id,
                    category_id=cat_obj.id if cat_obj else None,
                    amount_minor=abs(signed_minor),
                    direction=direction,
                    txn_type=direction,
                    currency="INR",
                    date=tx_date,
                    payee_merchant=t["payee"],
                    upi_ref=ref_code,
                    vpa=t["vpa"],
                    description=t["desc"],
                    source="rule" if t["vpa"] else "keyword",
                    confidence=0.98,
                    status="succeeded",
                    dedupe_hash=dedupe,
                    is_deleted=False,
                )
            )
            inserted_count += 1

    anomaly_date = now - timedelta(days=2)
    anom_ref = "432190999001"
    anom_dedupe = generate_dedupe_hash(
        user.id, account.id, anomaly_date.replace(tzinfo=None), -2400.0, anom_ref, "Bikanervala Banquet"
    )
    if not (
        await db.execute(
            select(Transaction).where(Transaction.workspace_id == ws.id, Transaction.dedupe_hash == anom_dedupe)
        )
    ).scalars().first():
        db.add(
            Transaction(
                workspace_id=ws.id,
                user_id=user.id,
                account_id=account.id,
                category_id=categories["Food & Dining"].id,
                amount_minor=rupees_to_paise(2400),
                direction="debit",
                txn_type="debit",
                currency="INR",
                date=anomaly_date,
                payee_merchant="Bikanervala Luxury Banquet",
                upi_ref=anom_ref,
                vpa="bikanervala@icici",
                description="UPI/432190999001/PARTY-CATERING",
                source="ml",
                confidence=0.88,
                status="succeeded",
                is_flagged=True,
                flag_type="outlier",
                flag_reason="Anomaly: 5.2x higher than your Food & Dining 30-day median spend",
                dedupe_hash=anom_dedupe,
                is_deleted=False,
            )
        )
        inserted_count += 1

    odd_hour_date = (now - timedelta(days=1)).replace(hour=3, minute=45, second=0, microsecond=0)
    odd_ref = "432190999002"
    odd_dedupe = generate_dedupe_hash(
        user.id, account.id, odd_hour_date.replace(tzinfo=None), -3499.0, odd_ref, "Apple Store Digital"
    )
    if not (
        await db.execute(
            select(Transaction).where(Transaction.workspace_id == ws.id, Transaction.dedupe_hash == odd_dedupe)
        )
    ).scalars().first():
        db.add(
            Transaction(
                workspace_id=ws.id,
                user_id=user.id,
                account_id=account.id,
                category_id=categories["Shopping & E-Commerce"].id,
                amount_minor=rupees_to_paise(3499),
                direction="debit",
                txn_type="debit",
                currency="INR",
                date=odd_hour_date,
                payee_merchant="Apple Services Digital",
                upi_ref=odd_ref,
                vpa="apple@okhdfcbank",
                description="UPI/432190999002/APP-PURCHASE",
                source="rule",
                confidence=0.95,
                status="succeeded",
                is_flagged=True,
                flag_type="odd_hour",
                flag_reason="Odd-Hour Flag: Transaction authorized at 03:45 AM (unusual late-night activity)",
                dedupe_hash=odd_dedupe,
                is_deleted=False,
            )
        )
        inserted_count += 1

    dupe_date = now - timedelta(hours=6)
    dupe_ref = "432190882001"
    dupe_dedupe = f"{ws.id}:{account.id}:UPI:{dupe_ref}_duplicate_flagged"
    if not (
        await db.execute(
            select(Transaction).where(Transaction.workspace_id == ws.id, Transaction.dedupe_hash == dupe_dedupe)
        )
    ).scalars().first():
        db.add(
            Transaction(
                workspace_id=ws.id,
                user_id=user.id,
                account_id=account.id,
                category_id=categories["Food & Dining"].id,
                amount_minor=rupees_to_paise(480),
                direction="debit",
                txn_type="debit",
                currency="INR",
                date=dupe_date,
                payee_merchant="Swiggy UPI",
                upi_ref=dupe_ref,
                vpa="swiggy@icici",
                description="UPI/432190882001/DUPLICATE-RETRY",
                source="rule",
                confidence=0.98,
                status="succeeded",
                is_flagged=True,
                flag_type="fuzzy_duplicate",
                flag_reason="Duplicate Flag: Identical UPI RRN 432190882001 recorded within 2 minutes",
                dedupe_hash=dupe_dedupe,
                is_deleted=False,
            )
        )
        inserted_count += 1

    if user.onboarding_completed_at is None:
        user.onboarding_completed_at = now

    await db.commit()

    return {
        "success": True,
        "workspace_id": ws.id,
        "account_id": account.id,
        "is_demo": True,
        "message": f"Successfully seeded clearly labelled demo data! Inserted {inserted_count} transactions.",
    }


@router.delete("/clear")
async def clear_demo_dataset(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    """Remove clearly labelled demo accounts and their transactions without touching real accounts."""
    if settings.ENVIRONMENT.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo endpoint is disabled in production",
        )

    demo_accs = (
        await db.execute(
            select(Account).where(Account.workspace_id == ctx.workspace.id, Account.is_demo == True)
        )
    ).scalars().all()
    demo_ids = [a.id for a in demo_accs]
    if not demo_ids:
        return {"success": True, "removed_accounts": 0, "removed_transactions": 0}

    demo_txs = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.account_id.in_(demo_ids),
            )
        )
    ).scalars().all()
    for tx in demo_txs:
        await db.delete(tx)
    for acc in demo_accs:
        await db.delete(acc)
    await db.commit()
    return {
        "success": True,
        "removed_accounts": len(demo_accs),
        "removed_transactions": len(demo_txs),
    }
