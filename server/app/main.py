from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import settings
from app.contents.posts import router as posts_router
from app.contents.routes import router as contents_router
from app.making.assets.routes import router as assets_router
from app.making.assistant.routes import router as assistant_router
from app.making.assistant.tools import server as tool_server
from app.making.pipeline.api.experiments import router as experiments_router
from app.making.pipeline.api.routes import router as pipeline_router
from app.making.slideshow.routes import router as slideshow_router
from app.making.video.routes import router as video_router
from app.planning.draft.api.routes import router as plan_router
from app.planning.formats.routes import router as formats_router

# Stateless: every tool call carries its own token, so the server has no sessions to keep.
tool_app = tool_server.streamable_http_app(
    streamable_http_path="/", stateless_http=True, json_response=True
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # FastAPI doesn't start the apps that are mounted in it.
    async with tool_server.session_manager.run():
        yield


own_host = urlsplit(settings.api_url).hostname
if own_host is None:
    raise ValueError(f"API_URL needs a host, such as http://localhost:8000: {settings.api_url}")

app = FastAPI(title="reach", lifespan=lifespan)


@app.middleware("http")
async def reject_other_sites(request: Request, call_next):
    """There is no login, so any page open in the browser could post here. Only ours may."""
    origin = request.headers.get("origin")
    # The API's own origin is its /docs page.
    if origin not in (None, settings.web_url, settings.api_url):
        return JSONResponse({"detail": "this origin is not allowed"}, status_code=403)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_url],
    allow_methods=["*"],
    allow_headers=["*"],
)
# A site can point its own name at 127.0.0.1. Its requests still carry that name as the host.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[own_host, "127.0.0.1"])

app.include_router(pipeline_router)
app.include_router(experiments_router)
app.include_router(plan_router)
app.include_router(formats_router)
app.include_router(video_router)
app.include_router(contents_router)
app.include_router(posts_router)
app.include_router(assets_router)
app.include_router(assistant_router)
app.include_router(slideshow_router)
app.mount("/mcp", tool_app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
