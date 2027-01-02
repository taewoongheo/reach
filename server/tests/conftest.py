import asyncio
import os
import subprocess
import tempfile
import uuid

from sqlalchemy import make_url

# The tests empty their tables, so they get a database of their own. Set before app is imported.
# With `pytest -n 4`, each of the four processes gets its own.
TEST_DATABASE = "_".join(["reach_test", *filter(None, [os.environ.get("PYTEST_XDIST_WORKER")])])
SERVER_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://reach:reach@localhost:5432/reach")
TEST_URL = make_url(SERVER_URL).set(database=TEST_DATABASE)
os.environ["DATABASE_URL"] = TEST_URL.render_as_string(hide_password=False)
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="reach-test-")
# These are stronger than the .env file. With real keys, every test run would cost money.
os.environ |= {"MUSE_API_KEY": "", "GEMINI_API_KEY": ""}

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.making.production.pictures import muse, scenes  # noqa: E402
from app.making.video import store  # noqa: E402
from app.making.video.rendering import renders  # noqa: E402
from app.tables import Base, ContentRow, RunRow  # noqa: E402
from tests.fakes import PretendMuse, pretend_client, pretend_to_render  # noqa: E402
from tests.video_samples import document  # noqa: E402


@pytest.fixture(scope="session")
async def database():
    admin = create_async_engine(SERVER_URL, isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        await connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        await connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    await admin.dispose()
    async with engine.begin() as connection:
        await connection.execute(text("CREATE EXTENSION vector"))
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
async def client(session):
    """The API. It needs `session`, or a test could reach the database of an earlier test run."""
    async with AsyncClient(transport=ASGITransport(app), base_url=settings.api_url) as client:
        yield client


@pytest.fixture
def api(client, session, monkeypatch):
    """The HTTP client, with `session` making sure the tables are emptied afterwards."""
    monkeypatch.setattr(renders, "render_mp4", pretend_to_render)
    return client


@pytest.fixture
async def video(client, session) -> dict:
    """A saved video with one caption, as the API shows it."""
    content = ContentRow(id=uuid.uuid4(), exercise="deadlift")
    session.add(content)
    await session.flush()
    run = RunRow(id=uuid.uuid4(), content_id=content.id)
    session.add(run)
    await session.flush()
    video_id = await store.create(session, run.id, document("one"))
    await session.commit()
    return (await client.get(f"/videos/{video_id}")).json()


@pytest.fixture(scope="session")
async def started_app():
    """The app with its lifespan, which the tools need. The client above doesn't run it."""
    started, done = asyncio.Event(), asyncio.Event()

    async def live() -> None:
        async with app.router.lifespan_context(app):
            started.set()
            await done.wait()

    # A lifespan must end in the task it began in, and pytest runs setup and teardown in two.
    task = asyncio.create_task(live())
    await started.wait()
    yield
    done.set()
    await task


@pytest.fixture(scope="session")
def drawings(tmp_path_factory) -> dict[str, bytes]:
    """A white square on magenta, as a picture and as a video of four seconds."""
    folder = tmp_path_factory.mktemp("drawings")
    character = "drawbox=x=60:y=40:w=40:h=80:color=white:t=fill"
    source = ["-f", "lavfi", "-i", f"color=0xFF00FF:s=160x160:r=24:d=4,{character}"]
    ffmpeg = ["ffmpeg", "-v", "error", *source]
    subprocess.run([*ffmpeg, "-frames:v", "1", folder / "image.png"], check=True)
    subprocess.run([*ffmpeg, "-pix_fmt", "yuv420p", folder / "video.mp4"], check=True)
    return {
        "image": (folder / "image.png").read_bytes(),
        "video": (folder / "video.mp4").read_bytes(),
    }


@pytest.fixture
def service(drawings, monkeypatch, tmp_path) -> PretendMuse:
    pretend = PretendMuse(drawings)
    monkeypatch.setattr(muse, "open_client", lambda: pretend_client(pretend.answer))
    for name in (*scenes.CHARACTER, *scenes.LIT_MUSCLES):
        path = settings.character_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(drawings["image"])
    return pretend
