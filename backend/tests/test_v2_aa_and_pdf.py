import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.money import rupees_to_paise
from app.db.init_db import DEFAULT_CATEGORIES
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import Category
from app.services.integrations.account_aggregator import get_aa_provider
from app.services.parsers.bank_parsers import StatementValidationError, validate_statement_upload


@pytest_asyncio.fixture
async def db_client(tmp_path):
    db_file = tmp_path / "v2_aa_pdf.db"
    async_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    engine = create_async_engine(async_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as seed_session:
        for cat in DEFAULT_CATEGORIES:
            seed_session.add(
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
        await seed_session.commit()

    async def _override_get_db():
        async with session_factory() as session:
            try:
                yield session
            finally:
                await session.close()

    app.dependency_overrides[get_db] = _override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_aa_provider_abstraction_sandbox_vs_disabled(db_client, monkeypatch):
    client = db_client
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "aa_u@test.com", "password": "StrongPassword!123", "full_name": "AA User"},
    )
    assert reg.status_code == 200
    token = reg.json()["access_token"]
    ws_resp = await client.post(
        "/api/v1/workspaces/",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "AA Personal", "workspace_type": "personal", "currency": "INR"},
    )
    ws_id = ws_resp.json()["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}

    monkeypatch.setattr(settings, "AA_PROVIDER", "sandbox")
    r_sand = await client.get("/api/v1/ingest/account-aggregator/provider-status", headers=headers)
    assert r_sand.status_code == 200
    assert r_sand.json()["synthetic_demo"] is True

    monkeypatch.setattr(settings, "AA_PROVIDER", "licensed_disabled")
    r_dis = await client.get("/api/v1/ingest/account-aggregator/provider-status", headers=headers)
    assert r_dis.status_code == 200
    assert r_dis.json()["mode"] == "disabled"
    with pytest.raises(RuntimeError):
        get_aa_provider().discover_accounts("SBI")


def test_pdf_statement_validation_rejects_spoofed_pdf():
    with pytest.raises(StatementValidationError):
        validate_statement_upload("statement.pdf", b"not_a_real_pdf_file")
    with pytest.raises(StatementValidationError):
        validate_statement_upload("statement.pdf", b"%PDF-1.4\n%corrupted_stream")
