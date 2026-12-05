from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.config import settings
from app.core.money import rupees_to_paise
from app.core.security import get_password_hash
from app.db.demo_accounts import seed_dev_demo_accounts
from app.db.session import Base, engine
from app.models.entities import (
    Account,
    Category,
    User,
    Workspace,
    WorkspaceMembership,
)

DEFAULT_CATEGORIES = [
    # Expenses
    {"name": "Food & Dining", "slug": "food-dining", "icon": "utensils", "color": "#F43F5E", "is_income": False, "monthly_budget_rupees": 15000},
    {"name": "Groceries & Essentials", "slug": "groceries", "icon": "shopping-cart", "color": "#10B981", "is_income": False, "monthly_budget_rupees": 12000},
    {"name": "Shopping & E-Commerce", "slug": "shopping", "icon": "shopping-bag", "color": "#8B5CF6", "is_income": False, "monthly_budget_rupees": 10000},
    {"name": "Transport & Travel", "slug": "transport", "icon": "car", "color": "#3B82F6", "is_income": False, "monthly_budget_rupees": 6000},
    {"name": "Bills & Utilities", "slug": "bills-utilities", "icon": "zap", "color": "#F59E0B", "is_income": False, "monthly_budget_rupees": 5000},
    {"name": "Housing & Rent", "slug": "housing-rent", "icon": "home", "color": "#6366F1", "is_income": False, "monthly_budget_rupees": 25000},
    {"name": "Entertainment & OTT", "slug": "entertainment", "icon": "film", "color": "#EC4899", "is_income": False, "monthly_budget_rupees": 2500},
    {"name": "Health & Medical", "slug": "health-medical", "icon": "activity", "color": "#14B8A6", "is_income": False, "monthly_budget_rupees": 4000},
    {"name": "Loans & EMIs", "slug": "loans-emi", "icon": "credit-card", "color": "#EF4444", "is_income": False, "monthly_budget_rupees": 20000},
    {"name": "UPI P2P & Personal", "slug": "upi-p2p", "icon": "send", "color": "#64748B", "is_income": False, "monthly_budget_rupees": 5000},
    # Business Expenses
    {"name": "Business Inventory & Supplies", "slug": "business-inventory", "icon": "package", "color": "#EA580C", "is_income": False, "monthly_budget_rupees": 40000},
    {"name": "Business Operations", "slug": "business-operations", "icon": "briefcase", "color": "#475569", "is_income": False, "monthly_budget_rupees": 15000},
    # Income
    {"name": "Salary & Income", "slug": "salary-income", "icon": "dollar-sign", "color": "#10B981", "is_income": True, "monthly_budget_rupees": 0},
    {"name": "Business Sales", "slug": "business-sales", "icon": "trending-up", "color": "#059669", "is_income": True, "monthly_budget_rupees": 0},
    {"name": "Investment Returns", "slug": "investment-returns", "icon": "pie-chart", "color": "#0284C7", "is_income": True, "monthly_budget_rupees": 0},
]


async def init_db() -> None:
    """
    Alembic owns schema migrations. Skip Base.metadata.create_all whenever
    alembic_version or application tables already exist; only bootstrap an
    empty ephemeral engine (e.g., isolated test fixtures lacking migrations).
    """
    async with engine.begin() as conn:
        def _bootstrap_if_empty(sync_conn):
            inspector = inspect(sync_conn)
            tables = set(inspector.get_table_names())
            if "alembic_version" in tables or tables:
                return
            Base.metadata.create_all(bind=sync_conn)

        await conn.run_sync(_bootstrap_if_empty)


async def seed_default_data(db: AsyncSession) -> None:
    # Seed system categories if missing
    result = await db.execute(select(Category).where(Category.is_system == True))
    if not result.scalars().first():
        for cat in DEFAULT_CATEGORIES:
            db.add(
                Category(
                    workspace_id=None,
                    name=cat["name"],
                    slug=cat["slug"],
                    icon=cat["icon"],
                    color=cat["color"],
                    is_income=cat["is_income"],
                    monthly_budget_minor=rupees_to_paise(cat["monthly_budget_rupees"]),
                    is_system=True,
                )
            )
        await db.commit()

    # Never seed predictable demo accounts or passwords when ENVIRONMENT=production
    if settings.ENVIRONMENT.strip().lower() == "production":
        await db.commit()
        return

    # Ensure default synthetic demo user + personal workspace + account exist
    user_result = await db.execute(select(User).where(User.email == "demo@finsight.in"))
    user = user_result.scalars().first()
    if not user:
        user = User(
            email="demo@finsight.in",
            hashed_password=get_password_hash("demo1234"),
            full_name="Aarav Sharma",
            role="personal",
            is_active=True,
            is_verified=True,
            phone_number="+919876543210",
            phone_verified_at=None,
        )
        db.add(user)
        await db.flush()

    ws_res = await db.execute(
        select(Workspace).where(
            Workspace.owner_user_id == user.id,
            Workspace.workspace_type == "personal",
        )
    )
    personal_ws = ws_res.scalars().first()
    if not personal_ws:
        personal_ws = Workspace(
            name="Aarav Sharma's Personal Finance",
            workspace_type="personal",
            owner_user_id=user.id,
            currency="INR",
            is_active=True,
        )
        db.add(personal_ws)
        await db.flush()
        db.add(
            WorkspaceMembership(
                workspace_id=personal_ws.id,
                user_id=user.id,
                role="owner",
                status="active",
            )
        )
        await db.flush()

    acc_res = await db.execute(select(Account).where(Account.workspace_id == personal_ws.id))
    if not acc_res.scalars().first():
        initial_minor = rupees_to_paise(145820)  # ₹1,45,820.00 = 14,582,000 paise
        db.add(
            Account(
                workspace_id=personal_ws.id,
                user_id=user.id,
                account_name="HDFC Savings (Demo)",
                account_number_mask="XX4392",
                bank_name="HDFC Bank",
                account_type="savings",
                available_balance_minor=initial_minor,
                posted_balance_minor=initial_minor,
                currency="INR",
                is_simulated=True,
                is_active=True,
            )
        )

    await seed_dev_demo_accounts(db)

    await db.commit()
