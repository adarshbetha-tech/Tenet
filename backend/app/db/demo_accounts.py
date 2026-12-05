from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.config import settings
from app.core.money import DEFAULT_APPROVAL_THRESHOLD_MINOR, apply_bps, rupees_to_paise
from app.core.security import get_password_hash
from app.models.entities import (
    Account,
    Budget,
    BusinessInvoice,
    BusinessInvoiceItem,
    BusinessParty,
    BusinessSale,
    Category,
    Goal,
    InventoryItem,
    Notification,
    ParentMinorLink,
    Transaction,
    User,
    Workspace,
    WorkspaceMembership,
)
from app.services.parsers.base import generate_dedupe_hash

DEV_DEMO_PASSWORD = "Demo@12345"

FOUR_WORKSPACE_DEMO_SPECS = [
    {
        "email": "personal@upismart.in",
        "full_name": "Aarav Mehta",
        "legacy_role": "personal",
        "workspace_name": "Aarav Personal Finance",
        "workspace_type": "personal",
        "membership_role": "owner",
        "account_name": "HDFC Savings (Personal Demo)",
        "bank_name": "HDFC Bank",
        "account_mask": "XX1101",
        "account_type": "savings",
        "balance_rupees": 145820,
    },
    {
        "email": "minor@upismart.in",
        "full_name": "Ananya Verma",
        "legacy_role": "minor",
        "workspace_name": "Ananya Minor Wallet",
        "workspace_type": "minor",
        "membership_role": "minor_member",
        "account_name": "SBI Pocket Wallet (Demo)",
        "bank_name": "SBI",
        "account_mask": "XX2202",
        "account_type": "wallet",
        "balance_rupees": 3500,
    },
    {
        "email": "parent@upismart.in",
        "full_name": "Rajesh Verma",
        "legacy_role": "parent",
        "workspace_name": "Verma Parent Oversight",
        "workspace_type": "parent",
        "membership_role": "parent_guardian",
        "account_name": "ICICI Family Reserve (Demo)",
        "bank_name": "ICICI Bank",
        "account_mask": "XX3303",
        "account_type": "savings",
        "balance_rupees": 240000,
    },
    {
        "email": "business@upismart.in",
        "full_name": "Vikram Sharma",
        "legacy_role": "business",
        "workspace_name": "Sharma Kirana Store",
        "workspace_type": "business",
        "membership_role": "owner",
        "account_name": "Axis Current Business (Demo)",
        "bank_name": "Axis Bank",
        "account_mask": "XX4404",
        "account_type": "current",
        "balance_rupees": 312500,
    },
]


async def _ensure_tx(
    db: AsyncSession,
    *,
    ws_id: str,
    user_id: str,
    account_id: str,
    category_id: str | None,
    amount_rupees: float,
    payee: str,
    vpa: str | None,
    upi_ref: str,
    description: str,
    days_ago: int,
    is_flagged: bool = False,
    flag_type: str | None = None,
    flag_reason: str | None = None,
) -> Transaction:
    tx_date = datetime.now(timezone.utc) - timedelta(days=days_ago)
    tx_date = tx_date.replace(hour=14, minute=30, second=0, microsecond=0)
    dedupe = generate_dedupe_hash(
        user_id=user_id,
        account_id=account_id,
        date=tx_date.replace(tzinfo=None),
        amount=amount_rupees,
        upi_ref=upi_ref,
        payee=payee,
    )
    existing = (
        await db.execute(
            select(Transaction).where(Transaction.workspace_id == ws_id, Transaction.dedupe_hash == dedupe)
        )
    ).scalars().first()
    if existing:
        return existing

    signed_minor = rupees_to_paise(amount_rupees)
    direction = "credit" if signed_minor >= 0 else "debit"
    tx = Transaction(
        workspace_id=ws_id,
        user_id=user_id,
        account_id=account_id,
        category_id=category_id,
        amount_minor=abs(signed_minor),
        direction=direction,
        txn_type=direction,
        currency="INR",
        date=tx_date,
        payee_merchant=payee,
        upi_ref=upi_ref,
        vpa=vpa,
        description=description,
        source="rule",
        confidence=0.98,
        status="flagged" if is_flagged else "verified",
        is_flagged=is_flagged,
        flag_type=flag_type,
        flag_reason=flag_reason,
        dedupe_hash=dedupe,
    )
    db.add(tx)
    await db.flush()
    return tx


async def seed_dev_demo_accounts(db: AsyncSession) -> dict[str, Any]:
    """
    Idempotently create development-only 4-workspace synthetic accounts with
    appropriate workspace roles, Parent-Minor link, and synthetic INR data.
    Refuses to run in production environments. Never alters real user accounts.
    """
    if settings.ENVIRONMENT.strip().lower() == "production":
        return {"skipped": True, "reason": "Demo accounts are disabled in production."}

    cat_rows = (await db.execute(select(Category).where(Category.is_system == True))).scalars().all()
    cats_by_slug = {c.slug: c.id for c in cat_rows}

    created_accounts: dict[str, dict[str, str]] = {}
    ws_by_type: dict[str, Workspace] = {}
    user_by_type: dict[str, User] = {}
    acc_by_type: dict[str, Account] = {}

    for spec in FOUR_WORKSPACE_DEMO_SPECS:
        user = (await db.execute(select(User).where(User.email == spec["email"]))).scalars().first()
        if not user:
            user = User(
                email=spec["email"],
                hashed_password=get_password_hash(DEV_DEMO_PASSWORD),
                full_name=spec["full_name"],
                role=spec["legacy_role"],
                is_active=True,
                is_verified=True,
                phone_number=None,
                phone_verified_at=None,
            )
            db.add(user)
            await db.flush()

        ws = (
            await db.execute(
                select(Workspace).where(
                    Workspace.owner_user_id == user.id,
                    Workspace.workspace_type == spec["workspace_type"],
                )
            )
        ).scalars().first()
        if not ws:
            ws = Workspace(
                name=spec["workspace_name"],
                workspace_type=spec["workspace_type"],
                owner_user_id=user.id,
                currency="INR",
                is_active=True,
            )
            db.add(ws)
            await db.flush()

        mem = (
            await db.execute(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == ws.id,
                    WorkspaceMembership.user_id == user.id,
                )
            )
        ).scalars().first()
        if not mem:
            mem = WorkspaceMembership(
                workspace_id=ws.id,
                user_id=user.id,
                role=spec["membership_role"],
                status="active",
            )
            db.add(mem)
            await db.flush()

        acc = (await db.execute(select(Account).where(Account.workspace_id == ws.id))).scalars().first()
        if not acc:
            bal_minor = rupees_to_paise(spec["balance_rupees"])
            acc = Account(
                workspace_id=ws.id,
                user_id=user.id,
                account_name=spec["account_name"],
                account_number_mask=spec["account_mask"],
                bank_name=spec["bank_name"],
                account_type=spec["account_type"],
                available_balance_minor=bal_minor,
                posted_balance_minor=bal_minor,
                currency="INR",
                is_simulated=True,
                is_active=True,
            )
            db.add(acc)
            await db.flush()

        user_by_type[spec["workspace_type"]] = user
        ws_by_type[spec["workspace_type"]] = ws
        acc_by_type[spec["workspace_type"]] = acc
        created_accounts[spec["email"]] = {
            "user_id": user.id,
            "workspace_id": ws.id,
            "workspace_type": spec["workspace_type"],
            "role": mem.role,
        }

    # Authorize Parent <-> Minor relationship with ₹3,000 (300000 paise) default threshold
    parent_ws = ws_by_type["parent"]
    minor_ws = ws_by_type["minor"]
    parent_user = user_by_type["parent"]
    minor_user = user_by_type["minor"]

    link = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.parent_workspace_id == parent_ws.id,
                ParentMinorLink.minor_workspace_id == minor_ws.id,
            )
        )
    ).scalars().first()
    if not link:
        link = ParentMinorLink(
            parent_workspace_id=parent_ws.id,
            minor_workspace_id=minor_ws.id,
            link_status="active",
            allowance_amount_minor=rupees_to_paise(4000),
            allowance_frequency="monthly",
            daily_limit_minor=rupees_to_paise(1500),
            monthly_limit_minor=rupees_to_paise(6000),
            approval_threshold_minor=DEFAULT_APPROVAL_THRESHOLD_MINOR,  # ₹3,000.00
            merchant_blocklist=["Dream11", "Online Casino", "Liquor Store"],
            education_mode=True,
            created_by_user_id=parent_user.id,
        )
        db.add(link)
        await db.flush()

    # Seed realistic Personal Finance transactions, budgets, goal, notification
    p_ws, p_user, p_acc = ws_by_type["personal"], user_by_type["personal"], acc_by_type["personal"]
    personal_txs = [
        (160000.0, "Tech Corp India", "techcorp@hdfcbank", "DEMO_P_SAL_01", "Salary credit", cats_by_slug.get("salary-income"), 12, False, None, None),
        (-28000.0, "House Landlord", "landlord@icici", "DEMO_P_RENT_01", "Monthly apartment rent", cats_by_slug.get("housing-rent"), 10, False, None, None),
        (-1840.0, "Blinkit Groceries", "blinkit@axis", "DEMO_P_GRC_01", "Weekly household essentials", cats_by_slug.get("groceries"), 6, False, None, None),
        (-680.0, "Swiggy UPI", "swiggy@icici", "DEMO_P_FD_01", "Lunch order", cats_by_slug.get("food-dining"), 4, False, None, None),
        (-666.0, "Jio Fiber Broadband", "jio@axisbank", "DEMO_P_BIL_01", "Monthly broadband bill", cats_by_slug.get("bills-utilities"), 3, False, None, None),
        (-9500.0, "Unusual Late-Night Gadget", "store@unknown", "DEMO_P_ANO_01", "Flagged unusual late-night debit", cats_by_slug.get("shopping"), 1, True, "outlier", "Exceeds typical shopping median by >2.5x"),
    ]
    for amt, payee, vpa, ref, desc, cid, days, flagged, ftype, freason in personal_txs:
        await _ensure_tx(
            db,
            ws_id=p_ws.id,
            user_id=p_user.id,
            account_id=p_acc.id,
            category_id=cid,
            amount_rupees=amt,
            payee=payee,
            vpa=vpa,
            upi_ref=ref,
            description=desc,
            days_ago=days,
            is_flagged=flagged,
            flag_type=ftype,
            flag_reason=freason,
        )

    if cats_by_slug.get("food-dining"):
        existing_budget = (
            await db.execute(
                select(Budget).where(Budget.workspace_id == p_ws.id, Budget.category_id == cats_by_slug["food-dining"])
            )
        ).scalars().first()
        if not existing_budget:
            db.add(
                Budget(
                    workspace_id=p_ws.id,
                    user_id=p_user.id,
                    category_id=cats_by_slug["food-dining"],
                    monthly_limit_minor=rupees_to_paise(12000),
                )
            )

    if not (await db.execute(select(Goal).where(Goal.workspace_id == p_ws.id))).scalars().first():
        db.add(
            Goal(
                workspace_id=p_ws.id,
                user_id=p_user.id,
                name="Emergency Buffer (6 Months)",
                target_amount_minor=rupees_to_paise(300000),
                current_amount_minor=rupees_to_paise(185000),
                target_date=datetime.now(timezone.utc) + timedelta(days=180),
                color="#10B981",
                icon="shield",
            )
        )

    # Seed realistic Minor Finance transactions & savings goal
    m_acc = acc_by_type["minor"]
    await _ensure_tx(
        db,
        ws_id=minor_ws.id,
        user_id=minor_user.id,
        account_id=m_acc.id,
        category_id=cats_by_slug.get("shopping"),
        amount_rupees=-450.0,
        payee="Sapna Book House",
        vpa="sapna@icici",
        upi_ref="DEMO_M_BK_01",
        description="Physics workbook & notes",
        days_ago=3,
    )
    await _ensure_tx(
        db,
        ws_id=minor_ws.id,
        user_id=minor_user.id,
        account_id=m_acc.id,
        category_id=cats_by_slug.get("transport"),
        amount_rupees=-300.0,
        payee="Namma Metro Card",
        vpa="metro@sbi",
        upi_ref="DEMO_M_TR_01",
        description="Student metro pass top-up",
        days_ago=2,
    )
    if not (await db.execute(select(Goal).where(Goal.workspace_id == minor_ws.id))).scalars().first():
        db.add(
            Goal(
                workspace_id=minor_ws.id,
                user_id=minor_user.id,
                name="Scientific Calculator",
                target_amount_minor=rupees_to_paise(2500),
                current_amount_minor=rupees_to_paise(1200),
                target_date=datetime.now(timezone.utc) + timedelta(days=45),
                color="#059669",
                icon="calculator",
            )
        )

    # Seed Parent transactions & active notification
    par_acc = acc_by_type["parent"]
    await _ensure_tx(
        db,
        ws_id=parent_ws.id,
        user_id=parent_user.id,
        account_id=par_acc.id,
        category_id=cats_by_slug.get("bills-utilities"),
        amount_rupees=-18500.0,
        payee="National Public School",
        vpa="npsfees@icici",
        upi_ref="DEMO_PAR_FEE_01",
        description="Quarterly tuition payment",
        days_ago=5,
    )
    if not (await db.execute(select(Notification).where(Notification.workspace_id == parent_ws.id))).scalars().first():
        db.add(
            Notification(
                workspace_id=parent_ws.id,
                recipient_user_id=parent_user.id,
                type="system",
                title="Parent Oversight Active",
                message="Linked to Ananya Minor Wallet with ₹3,000 approval threshold.",
                severity="info",
                action_url="/parent/minors",
                is_read=False,
            )
        )

    # Seed realistic Business Finance parties, inventory SKU, sale, GST invoice, transactions
    b_ws, b_user, b_acc = ws_by_type["business"], user_by_type["business"], acc_by_type["business"]
    customer = (
        await db.execute(
            select(BusinessParty).where(BusinessParty.workspace_id == b_ws.id, BusinessParty.name == "Hotel Shanti Sagar")
        )
    ).scalars().first()
    if not customer:
        customer = BusinessParty(
            workspace_id=b_ws.id,
            user_id=b_user.id,
            name="Hotel Shanti Sagar",
            party_type="customer",
            net_balance_minor=rupees_to_paise(14750),
        )
        db.add(customer)
        await db.flush()

    sku = (
        await db.execute(
            select(InventoryItem).where(InventoryItem.workspace_id == b_ws.id, InventoryItem.sku == "RICE-25KG")
        )
    ).scalars().first()
    if not sku:
        sku = InventoryItem(
            workspace_id=b_ws.id,
            sku="RICE-25KG",
            name="Sona Masoori Rice 25kg Bag",
            unit="bag",
            unit_cost_minor=rupees_to_paise(1200),
            selling_price_minor=rupees_to_paise(1450),
            quantity_on_hand=42,
            reorder_level=10,
            is_active=True,
        )
        db.add(sku)
        await db.flush()

    inv = (
        await db.execute(
            select(BusinessInvoice).where(
                BusinessInvoice.workspace_id == b_ws.id,
                BusinessInvoice.invoice_number == "INV-DEMO-001",
            )
        )
    ).scalars().first()
    if not inv:
        sub_minor = rupees_to_paise(12500)
        gst_bps = 1800
        tax_minor = apply_bps(sub_minor, gst_bps)
        inv = BusinessInvoice(
            workspace_id=b_ws.id,
            user_id=b_user.id,
            party_id=customer.id,
            invoice_number="INV-DEMO-001",
            invoice_type="receivable",
            subtotal_minor=sub_minor,
            gst_rate_bps=gst_bps,
            tax_amount_minor=tax_minor,
            total_amount_minor=sub_minor + tax_minor,
            due_date=datetime.now(timezone.utc) + timedelta(days=14),
            status="pending",
            notes="Weekly bulk grain supply",
        )
        db.add(inv)
        await db.flush()
        db.add(
            BusinessInvoiceItem(
                invoice_id=inv.id,
                inventory_item_id=sku.id,
                description="Sona Masoori Rice 25kg Bag (10x)",
                quantity=10,
                unit_price_minor=rupees_to_paise(1250),
                line_total_minor=sub_minor,
            )
        )

    await _ensure_tx(
        db,
        ws_id=b_ws.id,
        user_id=b_user.id,
        account_id=b_acc.id,
        category_id=cats_by_slug.get("business-sales"),
        amount_rupees=18450.0,
        payee="Daily Kirana UPI Settlement",
        vpa="kirana.pos@axisbank",
        upi_ref="DEMO_B_SALE_01",
        description="Retail counter UPI batch settlement",
        days_ago=1,
    )
    if not (await db.execute(select(BusinessSale).where(BusinessSale.workspace_id == b_ws.id))).scalars().first():
        gross = rupees_to_paise(18450)
        db.add(
            BusinessSale(
                workspace_id=b_ws.id,
                party_id=customer.id,
                account_id=b_acc.id,
                gross_amount_minor=gross,
                tax_amount_minor=0,
                net_amount_minor=gross,
                cogs_minor=rupees_to_paise(14200),
                payment_mode="upi",
                sold_at=datetime.now(timezone.utc) - timedelta(days=1),
            )
        )

    await db.commit()
    return {"skipped": False, "accounts": created_accounts, "parent_minor_link_id": link.id}
