from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.db.session import engine, Base
from app.models.entities import User, Category, Account
from app.core.security import get_password_hash

DEFAULT_CATEGORIES = [
    # Expenses
    {"name": "Food & Dining", "slug": "food-dining", "icon": "utensils", "color": "#F43F5E", "is_income": False, "monthly_budget": 15000},
    {"name": "Groceries & Essentials", "slug": "groceries", "icon": "shopping-cart", "color": "#10B981", "is_income": False, "monthly_budget": 12000},
    {"name": "Shopping & E-Commerce", "slug": "shopping", "icon": "shopping-bag", "color": "#8B5CF6", "is_income": False, "monthly_budget": 10000},
    {"name": "Transport & Travel", "slug": "transport", "icon": "car", "color": "#3B82F6", "is_income": False, "monthly_budget": 6000},
    {"name": "Bills & Utilities", "slug": "bills-utilities", "icon": "zap", "color": "#F59E0B", "is_income": False, "monthly_budget": 5000},
    {"name": "Housing & Rent", "slug": "housing-rent", "icon": "home", "color": "#6366F1", "is_income": False, "monthly_budget": 25000},
    {"name": "Entertainment & OTT", "slug": "entertainment", "icon": "film", "color": "#EC4899", "is_income": False, "monthly_budget": 2500},
    {"name": "Health & Medical", "slug": "health-medical", "icon": "activity", "color": "#14B8A6", "is_income": False, "monthly_budget": 4000},
    {"name": "Loans & EMIs", "slug": "loans-emi", "icon": "credit-card", "color": "#EF4444", "is_income": False, "monthly_budget": 20000},
    {"name": "UPI P2P & Personal", "slug": "upi-p2p", "icon": "send", "color": "#64748B", "is_income": False, "monthly_budget": 5000},

    # Business Expenses
    {"name": "Business Inventory & Supplies", "slug": "business-inventory", "icon": "package", "color": "#EA580C", "is_income": False, "monthly_budget": 40000},
    {"name": "Business Operations", "slug": "business-operations", "icon": "briefcase", "color": "#475569", "is_income": False, "monthly_budget": 15000},

    # Income
    {"name": "Salary & Income", "slug": "salary-income", "icon": "dollar-sign", "color": "#10B981", "is_income": True, "monthly_budget": 0},
    {"name": "Business Sales", "slug": "business-sales", "icon": "trending-up", "color": "#059669", "is_income": True, "monthly_budget": 0},
    {"name": "Investment Returns", "slug": "investment-returns", "icon": "pie-chart", "color": "#0284C7", "is_income": True, "monthly_budget": 0},
]

async def init_db():
    async with engine.begin() as conn:
        # Create all tables
        await conn.run_sync(Base.metadata.create_all)

async def seed_default_data(db: AsyncSession):
    # Check if categories already exist
    result = await db.execute(select(Category))
    existing = result.scalars().first()
    if not existing:
        for cat in DEFAULT_CATEGORIES:
            db.add(Category(**cat))
        await db.commit()

    # Check if demo personal user exists
    user_result = await db.execute(select(User).where(User.email == "demo@upismart.in"))
    user = user_result.scalars().first()
    if not user:
        demo_user = User(
            email="demo@upismart.in",
            hashed_password=get_password_hash("demo1234"),
            full_name="Aarav Sharma",
            role="personal",
            is_active=True,
            is_verified=True,
            phone_number="+91-9876543210",
        )
        db.add(demo_user)
        await db.flush()

        # Add default bank account
        account = Account(
            user_id=demo_user.id,
            account_number_mask="XX4392",
            bank_name="HDFC Bank",
            account_type="savings",
            balance=145820.0,
            currency="INR",
            is_active=True,
        )
        db.add(account)
        await db.commit()
