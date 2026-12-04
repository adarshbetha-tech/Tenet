from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.money import DEFAULT_APPROVAL_THRESHOLD_MINOR, rupees_to_paise
from app.db.demo_accounts import DEV_DEMO_PASSWORD, seed_dev_demo_accounts
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Category, User


@pytest.mark.asyncio
async def test_demo_accounts_production_blocked(tmp_path):
    db_file = tmp_path / "prod_guard.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        with patch.object(settings, "ENVIRONMENT", "production"):
            res = await seed_dev_demo_accounts(session)
            assert res["skipped"] is True
        users_cnt = (await session.execute(select(func.count(User.id)))).scalar_one()
        assert users_cnt == 0
    await engine.dispose()


@pytest.mark.asyncio
async def test_four_demo_accounts_idempotent_seed_login_and_rbac(tmp_path):
    db_file = tmp_path / "demo_seed.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _fk(dbapi_conn, _):
        c = dbapi_conn.cursor()
        c.execute("PRAGMA foreign_keys=ON")
        c.close()

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with factory() as session:
        for cat in DEFAULT_CATEGORIES:
            session.add(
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
        await session.commit()

        with patch.object(settings, "ENVIRONMENT", "development"):
            first_seed = await seed_dev_demo_accounts(session)
            second_seed = await seed_dev_demo_accounts(session)

        assert first_seed["skipped"] is False
        assert second_seed["skipped"] is False
        assert first_seed["accounts"] == second_seed["accounts"]
        assert (await session.execute(select(func.count(User.id)))).scalar_one() == 4

        # Verify Argon2 hash stored
        u = (await session.execute(select(User).where(User.email == "personal@upismart.in"))).scalars().first()
        assert u is not None and u.hashed_password.startswith("$argon2")

    async def _override_db():
        async with factory() as s:
            try:
                yield s
            finally:
                await s.close()

    app.dependency_overrides[get_db] = _override_db
    transport = httpx.ASGITransport(app=app)
    tokens: dict[str, tuple[str, dict]] = {}

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        for email, expected_ws_type, expected_role in [
            ("personal@upismart.in", "personal", "owner"),
            ("minor@upismart.in", "minor", "minor_member"),
            ("parent@upismart.in", "parent", "parent_guardian"),
            ("business@upismart.in", "business", "owner"),
        ]:
            resp = await client.post(
                "/api/v1/auth/login",
                data={"username": email, "password": DEV_DEMO_PASSWORD},
            )
            assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
            payload = resp.json()
            assert len(payload["workspaces"]) == 1
            ws = payload["workspaces"][0]
            assert ws["workspace_type"] == expected_ws_type
            assert ws["role"] == expected_role
            tokens[expected_ws_type] = (payload["access_token"], ws)

        # Parent sees authorized linked minor & ₹3,000 threshold
        parent_tok, parent_ws = tokens["parent"]
        minor_tok, minor_ws = tokens["minor"]

        minors_list = await client.get(
            f"/api/v1/workspaces/{parent_ws['id']}/parent/minors",
            headers={"Authorization": f"Bearer {parent_tok}", "X-Workspace-Id": parent_ws["id"]},
        )
        assert minors_list.status_code == 200
        minors_data = minors_list.json()
        assert len(minors_data) == 1
        assert minors_data[0]["minor_workspace_id"] == minor_ws["id"]
        assert minors_data[0]["approval_threshold_minor"] == DEFAULT_APPROVAL_THRESHOLD_MINOR

        # Minor sees parent permissions read-only
        perms_res = await client.get(
            f"/api/v1/workspaces/{minor_ws['id']}/minor/permissions",
            headers={"Authorization": f"Bearer {minor_tok}", "X-Workspace-Id": minor_ws["id"]},
        )
        assert perms_res.status_code == 200
        assert perms_res.json()[0]["approval_threshold_minor"] == DEFAULT_APPROVAL_THRESHOLD_MINOR

        # Minor cannot access business workspace or parent endpoints
        biz_ws = tokens["business"][1]
        minor_biz = await client.get(
            f"/api/v1/workspaces/{biz_ws['id']}/accounts",
            headers={"Authorization": f"Bearer {minor_tok}", "X-Workspace-Id": biz_ws["id"]},
        )
        assert minor_biz.status_code == 403

    app.dependency_overrides.clear()
    await engine.dispose()
