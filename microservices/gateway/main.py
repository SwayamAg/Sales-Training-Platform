"""Unified API gateway on :8000 (TO-Debug.md §6.8).

Serves the existing frontend unchanged: extracted domains (question bank, video) are
routed to their services and translated to the legacy JSON shapes; everything else is
proxied to the monolith, which now runs on :8010."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from . import analytics, assessments, auth, bootstrap, questions, roleplay, uploads, videos
from .identity import identify, user_headers
from .config import settings
from .context import ctx
from .links import Links
from .proxy import forward
from .upstreams import Upstreams

log = logging.getLogger(__name__)


async def _import_legacy_questions(attempts: int = 20, delay: float = 3.0) -> None:
    """Copy the monolith's JSON question banks into mcq-gen-service (idempotent; skips what is already there).

    Retries in the background, since mcq-gen-service may still be starting."""
    for attempt in range(1, attempts + 1):
        try:
            response = await ctx.ups.mcq.post("/admin/import-legacy", json={})
            response.raise_for_status()
            log.info("Legacy question import: %s", response.json())
            return
        except Exception as exc:
            if attempt == attempts:
                log.warning("Legacy question import gave up: %s", exc)
                return
            await asyncio.sleep(delay)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start up: open the link store, create the upstream clients and start the background loops.
    Shut down: cancel the loops and close the clients.
    """
    ctx.links = Links(settings.db_path)
    ctx.links.init()
    ctx.links.interrupt_auto_runs()  # a generation cut off by a restart would otherwise show as running forever
    ctx.ups = Upstreams()
    tasks = [asyncio.create_task(videos.render_sync_loop())]
    if settings.import_legacy_questions_on_start:
        tasks.append(asyncio.create_task(_import_legacy_questions()))
    yield
    for task in tasks:
        task.cancel()
    await ctx.ups.aclose()


app = FastAPI(title="Sales Training Platform - API Gateway", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o for o in settings.cors_origins if o != "*"],  # SEC-08: a whitelist, never everyone
    allow_credentials=False,  # auth uses a Bearer header, not cookies
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/gateway/health")
async def health():
    """Reachability of every upstream."""
    async def up(client, path):
        """True when the service answers its health path with 200 within 3 seconds."""
        try:
            return (await client.get(path, timeout=3.0)).status_code == 200
        except Exception:
            return False
    checks = await asyncio.gather(up(ctx.ups.auth, "/health"), up(ctx.ups.monolith, "/api/health"), up(ctx.ups.pdf, "/health"),
                                  up(ctx.ups.mcq, "/health"), up(ctx.ups.video, "/health"),
                                  up(ctx.ups.assessment, "/health"), up(ctx.ups.roleplay, "/health"),
                                  up(ctx.ups.analytics, "/health"))
    names = ("core-auth-service", "monolith", "pdf-service", "mcq-gen-service", "video-gen-service", "assessment-engine", "roleplay-service",
             "analytics-service")
    upstreams = dict(zip(names, checks))
    return {"service": settings.service_name, "status": "healthy" if all(checks) else "degraded", "upstreams": upstreams}


app.include_router(auth.router)
app.include_router(bootstrap.router)
app.include_router(questions.router)
app.include_router(assessments.router)
app.include_router(roleplay.router)
app.include_router(analytics.router)
app.include_router(videos.router)
app.include_router(uploads.router)


# Everything else (policies, content, video progress, the frontend itself) is still the monolith's.
@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"], include_in_schema=False)
async def to_monolith(path: str, request: Request):
    """Send everything without its own route to the monolith.

    API calls are checked for a login first; /api/internal/ routes are never exposed.
    """
    if path.startswith("api/internal/"):  # service-only routes are never reachable from outside
        raise HTTPException(status_code=404, detail="Not found")
    if path.startswith("api/") and path != "api/health":
        identity = await identify(request)
        return await forward(request, ctx.ups.monolith, identity_headers=user_headers(request, identity))
    return await forward(request, ctx.ups.monolith)
