import os
import tempfile

from sqlalchemy import make_url

# The tests empty their tables, so they get a database of their own. Set before app is imported.
TEST_DATABASE = "reach_test"
SERVER_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://reach:reach@localhost:5432/reach")
TEST_URL = make_url(SERVER_URL).set(database=TEST_DATABASE)
os.environ["DATABASE_URL"] = TEST_URL.render_as_string(hide_password=False)
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="reach-test-")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.tables import Base  # noqa: E402


@pytest.fixture(scope="session")
async def database():
    admin = create_async_engine(SERVER_URL, isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        await connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        await connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    await admin.dispose()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest.fixture
async def session(database):
    async with SessionLocal() as session:
        yield session
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables}"))


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app), base_url=settings.api_url) as client:
        yield client
