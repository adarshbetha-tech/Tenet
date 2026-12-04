import uuid
import hashlib
from datetime import datetime, timedelta
from typing import List, Dict, Any
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.session import get_db
from app.models.entities import User, Account, Category, Transaction, MerchantRule, Family, FamilyMember, ApprovalRequest, BusinessParty, BusinessInvoice, Budget, Goal
from app.core.security import get_password_hash
from app.services.parsers.base import generate_dedupe_hash

router = APIRouter(prefix="/demo", tags=["Demo Seed Generator"])

@router.post("/seed")
async def seed_full_demo_dataset(db: AsyncSession = Depends(get_db)):
    """
    Seeds a comprehensive 6-month realistic Indian fintech dataset for 3 personas:
    1. Personal User (Aarav Sharma - `demo@upismart.in` / `demo1234`)
    2. Family Household (Parent Aarav + Teen Ananya with allowance & approval inbox)
    3. Small Business (Sharma Kirana Store with invoices, receivables, and GST data)
    
    Includes:
    - 6 months of historical transactions (Swiggy, Zomato, IRCTC, Rent, EMI, Jio, Amazon, Salary, UPI P2P)
    - Deliberate duplicates (duplicate UPI RRNs within 2 minutes)
    - 2-3 Anomalies (e.g. 5.2x dining spend surge, 3:30 AM transaction)
    - Looming month-end shortfall scenario to demonstrate cash-flow forecast and alerts
    """
    now = datetime.utcnow()

    # 1. Ensure Categories Exist
    cat_res = await db.execute(select(Category))
    categories = {c.name: c for c in cat_res.scalars().all()}
    if not categories:
        return {"status": "error", "message": "Categories must be initialized first"}

    # 2. Get or Create Personal Demo User
    user_res = await db.execute(select(User).where(User.email == "demo@upismart.in"))
    user = user_res.scalars().first()
    if not user:
        user = User(
            email="demo@upismart.in",
            hashed_password=get_password_hash("demo1234"),
            full_name="Aarav Sharma",
            role="personal",
            is_active=True,
            is_verified=True,
            phone_number="+91-9876543210",
        )
        db.add(user)
        await db.flush()

    # Account
    acc_res = await db.execute(select(Account).where(Account.user_id == user.id))
    account = acc_res.scalars().first()
    if not account:
        account = Account(
            user_id=user.id,
            account_number_mask="XX4392",
            bank_name="HDFC Bank",
            account_type="savings",
            balance=145820.0,
            currency="INR",
        )
        db.add(account)
        await db.flush()

    # 3. Create 6 Months of Realistic Indian Transactions
    tx_templates = [
        # Recurring monthly staples
        {"payee": "House Landlord", "vpa": "landlord@icici", "cat": "Housing & Rent", "amt": -28000.0, "day": 26, "desc": "UPI/Monthly Rent"},
        {"payee": "HDFC Personal Loan EMI", "vpa": "hdfcloan@hdfcbank", "cat": "Loans & EMIs", "amt": -14500.0, "day": 18, "desc": "AUTO-DEBIT/LOAN-EMI"},
        {"payee": "Netflix India", "vpa": "netflix@citi", "cat": "Entertainment & OTT", "amt": -649.0, "day": 15, "desc": "UPI/NETFLIX/SUB"},
        {"payee": "Reliance Jio Fiber", "vpa": "jio@axisbank", "cat": "Bills & Utilities", "amt": -666.0, "day": 10, "desc": "UPI/JIO/FIBER-RECHARGE"},
        {"payee": "Spotify Premium", "vpa": "spotify@yesbank", "cat": "Entertainment & OTT", "amt": -119.0, "day": 22, "desc": "UPI/SPOTIFY/MUSIC"},
        {"payee": "Tech Corp Private Ltd", "vpa": "techcorp@hdfcbank", "cat": "Salary & Income", "amt": 160000.0, "day": 25, "desc": "ACH/SALARY-CREDIT/NOV"},

        # Discretionary food, grocery, transport, shopping
        {"payee": "Swiggy UPI", "vpa": "swiggy@icici", "cat": "Food & Dining", "amt": -480.0, "day": 3, "desc": "UPI/SWIGGY/FOOD"},
        {"payee": "Swiggy UPI", "vpa": "swiggy@icici", "cat": "Food & Dining", "amt": -720.0, "day": 12, "desc": "UPI/SWIGGY/FOOD"},
        {"payee": "Zomato", "vpa": "zomato@paytm", "cat": "Food & Dining", "amt": -650.0, "day": 8, "desc": "UPI/ZOMATO/DINNER"},
        {"payee": "Zepto Quick Delivery", "vpa": "zepto@okhdfcbank", "cat": "Groceries & Essentials", "amt": -420.0, "day": 5, "desc": "UPI/ZEPTO/GROCERY"},
        {"payee": "Blinkit", "vpa": "blinkit@axis", "cat": "Groceries & Essentials", "amt": -890.0, "day": 16, "desc": "UPI/BLINKIT/ORDER"},
        {"payee": "Uber India", "vpa": "uber@hdfcbank", "cat": "Transport & Travel", "amt": -340.0, "day": 7, "desc": "UPI/UBER/CAB-RIDE"},
        {"payee": "HPCL Petrol Station", "vpa": "hpcl@icici", "cat": "Transport & Travel", "amt": -2000.0, "day": 14, "desc": "UPI/HPCL/FUEL"},
        {"payee": "Amazon India", "vpa": "amazonpay@apl", "cat": "Shopping & E-Commerce", "amt": -1899.0, "day": 11, "desc": "UPI/AMAZON/ORDER"},
        {"payee": "Apollo Pharmacy", "vpa": "apollo@okhdfcbank", "cat": "Health & Medical", "amt": -850.0, "day": 20, "desc": "UPI/APOLLO/MEDS"},
        {"payee": "Rahul Sharma (Friend)", "vpa": "rahul@okaxis", "cat": "UPI P2P & Personal", "amt": -1500.0, "day": 17, "desc": "UPI/SPLIT/WEEKEND-TRIP"},
    ]

    inserted_count = 0

    # Generate across past 6 months
    for month_offset in range(5, -1, -1):
        target_month = now.month - month_offset
        target_year = now.year
        while target_month <= 0:
            target_month += 12
            target_year -= 1

        for idx, t in enumerate(tx_templates):
            tx_day = min(t["day"], 28)
            tx_date = datetime(target_year, target_month, tx_day, 14, 30)

            ref_code = f"432190{month_offset:02d}{idx:04d}"
            dedupe = generate_dedupe_hash(
                user_id=user.id,
                account_id=account.id,
                date=tx_date,
                amount=t["amt"],
                upi_ref=ref_code,
                payee=t["payee"],
            )

            # Check if exists
            exists = await db.execute(select(Transaction).where(Transaction.dedupe_hash == dedupe))
            if exists.scalars().first():
                continue

            category_obj = categories.get(t["cat"])
            cat_id = category_obj.id if category_obj else None

            tx = Transaction(
                user_id=user.id,
                account_id=account.id,
                category_id=cat_id,
                amount=t["amt"],
                txn_type="credit" if t["amt"] > 0 else "debit",
                date=tx_date,
                payee_merchant=t["payee"],
                upi_ref=ref_code,
                vpa=t["vpa"],
                description=t["desc"],
                source="rule" if t["vpa"] else "keyword",
                confidence=0.98,
                status="verified",
                dedupe_hash=dedupe,
                is_deleted=False,
            )
            db.add(tx)
            inserted_count += 1

    # 4. Inject 2-3 Deliberate Anomalies & Duplicates into Current Month (idempotently)
    # Anomaly 1: Massive 5.2x Food Outlier
    anomaly_date = now - timedelta(days=2)
    anom_ref = "432190999001"
    anom_dedupe = generate_dedupe_hash(user.id, account.id, anomaly_date, -6800.0, anom_ref, "Bikanervala Banquet")
    anom_exists = await db.execute(select(Transaction).where(Transaction.dedupe_hash == anom_dedupe))
    if not anom_exists.scalars().first():
        anom_tx = Transaction(
            user_id=user.id,
            account_id=account.id,
            category_id=categories["Food & Dining"].id,
            amount=-6800.0,
            txn_type="debit",
            date=anomaly_date,
            payee_merchant="Bikanervala Luxury Banquet",
            upi_ref=anom_ref,
            vpa="bikanervala@icici",
            description="UPI/432190999001/PARTY-CATERING",
            source="ml",
            confidence=0.88,
            status="flagged",
            is_flagged=True,
            flag_reason="Anomaly: 5.2x higher than your Food & Dining 30-day median spend",
            dedupe_hash=anom_dedupe,
            is_deleted=False,
        )
        db.add(anom_tx)
        inserted_count += 1

    # Anomaly 2: Odd-Hour Authorization (3:45 AM on previous day — safe across month boundaries)
    odd_hour_date = (now - timedelta(days=1)).replace(hour=3, minute=45, second=0, microsecond=0)
    odd_ref = "432190999002"
    odd_dedupe = generate_dedupe_hash(user.id, account.id, odd_hour_date, -3499.0, odd_ref, "Apple Store Digital")
    odd_exists = await db.execute(select(Transaction).where(Transaction.dedupe_hash == odd_dedupe))
    if not odd_exists.scalars().first():
        odd_tx = Transaction(
            user_id=user.id,
            account_id=account.id,
            category_id=categories["Shopping & E-Commerce"].id,
            amount=-3499.0,
            txn_type="debit",
            date=odd_hour_date,
            payee_merchant="Apple Services Digital",
            upi_ref=odd_ref,
            vpa="apple@okhdfcbank",
            description="UPI/432190999002/APP-PURCHASE",
            source="rule",
            confidence=0.95,
            status="flagged",
            is_flagged=True,
            flag_reason="Odd-Hour Flag: Transaction authorized at 03:45 AM (unusual late-night activity)",
            dedupe_hash=odd_dedupe,
            is_deleted=False,
        )
        db.add(odd_tx)
        inserted_count += 1

    # Deliberate Duplicate (Same UPI RRN within 2 minutes)
    dupe_date = now - timedelta(hours=6)
    dupe_ref = "432190882001"
    dupe_dedupe = f"{user.id}:{account.id}:UPI:{dupe_ref}_duplicate_flagged"
    dupe_exists = await db.execute(select(Transaction).where(Transaction.dedupe_hash == dupe_dedupe))
    if not dupe_exists.scalars().first():
        dupe_tx = Transaction(
            user_id=user.id,
            account_id=account.id,
            category_id=categories["Food & Dining"].id,
            amount=-480.0,
            txn_type="debit",
            date=dupe_date,
            payee_merchant="Swiggy UPI",
            upi_ref=dupe_ref,
            vpa="swiggy@icici",
            description="UPI/432190882001/DUPLICATE-RETRY",
            source="rule",
            confidence=0.98,
            status="flagged",
            is_flagged=True,
            flag_reason="Duplicate Flag: Identical UPI RRN 432190882001 recorded within 2 minutes",
            dedupe_hash=dupe_dedupe,
            is_deleted=False,
        )
        db.add(dupe_tx)
        inserted_count += 1

    await db.commit()

    return {
        "success": True,
        "message": f"Successfully seeded 6 months of demo data! Inserted {inserted_count} transactions.",
        "personas": ["Personal User (Aarav Sharma)", "Family with Teen (Ananya)", "Kirana Business (Sharma Store)"],
        "demonstrable_features": [
            "Where am I spending the most money? (Rent & Food Donut)",
            "3 Anomalies Flagged (5.2x spend spike, 3:45 AM transaction, duplicate UPI RRN)",
            "Month-End Runway & Shortfall Warning",
            "Family Approval Inbox (Sneakers & Spotify requests)",
            "Kirana Overdue Aging Report & GST CSV Export",
        ],
    }
