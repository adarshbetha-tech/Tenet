import asyncio
import sys
from pathlib import Path

# Allow running directly as `python scripts/seed_demo_accounts.py` from backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.db.demo_accounts import seed_dev_demo_accounts  # noqa: E402
from app.db.init_db import init_db, seed_default_data  # noqa: E402
from app.db.session import AsyncSessionLocal  # noqa: E402


async def main() -> None:
    if settings.ENVIRONMENT.strip().lower() == "production":
        raise SystemExit("Refusing to seed predictable demo accounts when ENVIRONMENT=production.")

    await init_db()
    async with AsyncSessionLocal() as db:
        await seed_default_data(db)
        result = await seed_dev_demo_accounts(db)
    print("Demo seed result:", result)


if __name__ == "__main__":
    asyncio.run(main())
