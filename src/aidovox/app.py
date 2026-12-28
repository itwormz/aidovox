from __future__ import annotations

import asyncio
import logging
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .auth import AuthService, build_auth_router
from .calls.external import ExternalAgentService
from .calls.prompts import load_prompts
from .calls.scheduler import SchedulerService
from .calls.service import CallError, SimulationService
from .calls.voice_runtime import RuntimeCoordinator
from .config import Settings
from .identity import IdentityVault
from .identity.vault import VaultConflictError, VaultError, VaultNotFoundError
from .readiness import ReadinessService
from .results.artifacts import ArtifactError, ArtifactManager
from .results.verification import VerificationError
from .storage.backup import apply_pending_restore
from .storage.database import Database
from .storage.filesystem import ensure_private_directory, ensure_private_file
from .tasks.policy import PolicyResolver
from .tasks.store import TaskConflictError, TaskNotFoundError, TaskStore, TaskValidationError
from .telephony.runtime import AudioSocketServer, RuntimeRegistry
from .telephony.service import TelephonyService
from .voice.balances import BalanceService
from .voice.bridge import BrowserBridge
from .voice.contracts import VoiceError
from .voice.loopback import VoiceLoopback
from .voice.service import VoiceService
from .voice.turn_log import recent_turns, save_issues, save_turns
from .web.agent import build_agent_admin_router, build_agent_router
from .web.api import build_api_router
from .web.artifacts import build_artifacts_router
from .web.attempts import build_attempts_router
from .web.backup import build_backup_router
from .web.balances import build_balances_router
from .web.bridge import build_bridge_router
from .web.calls import build_calls_router
from .web.dial import build_dial_router
from .web.library import build_library_router
from .web.readiness import build_readiness_router
from .web.telephony import build_telephony_router
from .web.voice import build_voice_router

# A plain host[:port]; anything else stays out of the CSP header.
HOST_HEADER = re.compile(r"[A-Za-z0-9.-]+(?::[0-9]{1,5})?|\[[0-9A-Fa-f:.]+\](?::[0-9]{1,5})?")


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        ensure_private_directory(resolved_settings.data_dir)
        # A restore staged by the UI or the CLI takes effect here, before the database opens.
        if restored := apply_pending_restore(
            resolved_settings.data_dir, resolved_settings.database_path
        ):
            logging.getLogger("uvicorn.error").info(
                "restored backup from %s", restored.get("created_at")
            )
        ensure_private_directory(resolved_settings.secret_dir)
        ensure_private_directory(resolved_settings.artifact_dir)
        if resolved_settings.tls_cert_file and resolved_settings.tls_key_file:
            ensure_private_file(resolved_settings.tls_cert_file)
            ensure_private_file(resolved_settings.tls_key_file)
        database = Database(resolved_settings.database_path)
        database.open()
        auth = AuthService(
            database,
            resolved_settings.secret_dir,
            resolved_settings.web_bind,
            trust_loopback_publish=resolved_settings.trust_loopback_publish,
        )
        auth.initialize()
        identity_vault = IdentityVault(database)
        policy = PolicyResolver(identity_vault)
        app.state.settings = resolved_settings
        app.state.database = database
        app.state.auth = auth
        app.state.identity_vault = identity_vault
        app.state.policy = policy
        app.state.tasks = TaskStore(database, policy)
        simulations = SimulationService(database, app.state.tasks)
        app.state.simulations = simulations
        app.state.external_agent = ExternalAgentService(simulations)
        app.state.bridge = BrowserBridge()
        app.state.voice = VoiceService(
            database, resolved_settings.secret_dir, bridge=app.state.bridge
        )
        app.state.voice_loopback = VoiceLoopback(
            app.state.voice,
            system_prompt=lambda account_id: load_prompts(database, account_id).loopback,
        )
        app.state.telephony = TelephonyService(
            database,
            resolved_settings.secret_dir,
            resolved_settings.artifact_dir / "asterisk",
            ami_host=os.environ.get("AIDOVOX_AMI_HOST", "127.0.0.1"),
        )
        if managed_dir := os.environ.get("AIDOVOX_ASTERISK_CONFIG_DIR"):
            app.state.telephony.configure_managed_asterisk(Path(managed_dir))
        app.state.readiness = ReadinessService(app.state.voice, app.state.telephony)
        app.state.balances = BalanceService(
            database,
            resolved_settings.secret_dir,
            app.state.voice,
            app.state.telephony.telnyx_token,
        )
        app.state.artifacts = ArtifactManager(database, resolved_settings.artifact_dir)
        app.state.scheduler = SchedulerService(database, app.state.tasks, simulations)
        app.state.setting_up = False
        app.state.runtime_registry = RuntimeRegistry()
        app.state.runtime_registry.restore_metrics(recent_turns(database))
        app.state.runtime_registry.save_metrics = partial(save_turns, database)
        app.state.runtime_registry.save_issues = partial(save_issues, database)
        app.state.runtime_server = None
        app.state.runtime_coordinator = None

        async def start_runtime() -> None:
            if not resolved_settings.runtime_enabled or app.state.runtime_server is not None:
                return
            account_row = database.connection.execute(
                "SELECT id FROM accounts ORDER BY created_at LIMIT 1"
            ).fetchone()
            if account_row is not None:
                coordinator = RuntimeCoordinator(
                    app.state.voice,
                    app.state.tasks,
                    app.state.identity_vault,
                    account_row["id"],
                    artifacts=app.state.artifacts,
                )
                app.state.runtime_coordinator = coordinator
                runtime_server = AudioSocketServer(
                    resolved_settings.runtime_host,
                    resolved_settings.runtime_port,
                    coordinator.factory,
                    registry=app.state.runtime_registry,
                    dtmf_sender=app.state.telephony.send_dtmf,
                )
                await runtime_server.start()
                app.state.runtime_server = runtime_server

        await start_runtime()
        simulations.abort_active("server_restart")
        app.state.scheduler.close_interrupted()

        async def watchdog() -> None:
            ticks = 0
            while True:
                await asyncio.sleep(0.25)
                if resolved_settings.runtime_enabled and app.state.runtime_server is None:
                    await start_runtime()
                simulations.tick()
                ticks += 1
                if ticks % 240 == 0:
                    app.state.artifacts.sweep_expired()
                    if os.environ.get("AIDOVOX_SCHEDULER_AUTORUN") == "1":
                        app.state.scheduler.dispatch_all()

        watchdog_task = asyncio.create_task(watchdog())
        try:
            yield
        finally:
            watchdog_task.cancel()
            with suppress(asyncio.CancelledError):
                await watchdog_task
            if app.state.runtime_server is not None:
                await app.state.runtime_server.stop()
            if dial := app.state.runtime_registry.dial:
                await dial.abort()
            simulations.abort_active("server_shutdown")
            database.close()

    app = FastAPI(title="AidoVox", version=__version__, lifespan=lifespan)
    app.include_router(build_auth_router())
    app.include_router(build_api_router())
    app.include_router(build_agent_router())
    app.include_router(build_agent_admin_router())
    app.include_router(build_artifacts_router())
    app.include_router(build_attempts_router())
    app.include_router(build_backup_router())
    app.include_router(build_balances_router())
    app.include_router(build_dial_router())
    app.include_router(build_calls_router())
    app.include_router(build_library_router())
    app.include_router(build_readiness_router())
    app.include_router(build_telephony_router())
    app.include_router(build_voice_router())
    app.include_router(build_bridge_router())
    assets = Path(__file__).parent / "web" / "static"
    app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/", include_in_schema=False)
    async def workbench():
        return FileResponse(assets / "index.html")

    @app.exception_handler(CallError)
    async def call_error(request: Request, error: CallError):
        return JSONResponse({"detail": {"code": error.code}}, status_code=error.status)

    @app.exception_handler(VaultError)
    async def vault_error(request: Request, error: VaultError):
        status, code = 422, "library_invalid"
        if isinstance(error, VaultNotFoundError):
            status, code = 404, "library_not_found"
        elif isinstance(error, VaultConflictError):
            status, code = 409, "library_conflict"
        return JSONResponse({"detail": {"code": code}}, status_code=status)

    @app.exception_handler(VoiceError)
    async def voice_error(request: Request, error: VoiceError):
        return JSONResponse({"detail": {"code": error.code}}, status_code=error.status)

    @app.exception_handler(ArtifactError)
    async def artifact_error(request: Request, error: ArtifactError):
        return JSONResponse({"detail": {"code": error.code}}, status_code=error.status)

    @app.exception_handler(VerificationError)
    async def evidence_error(request: Request, error: VerificationError):
        return JSONResponse({"detail": {"code": "verification_invalid_evidence"}}, status_code=409)

    @app.exception_handler(TaskValidationError)
    async def validation_error(request: Request, error: TaskValidationError):
        return JSONResponse(
            {
                "detail": {
                    "code": "task_validation_failed",
                    "issues": [i.model_dump() for i in error.issues],
                }
            },
            status_code=422,
        )

    @app.exception_handler(TaskNotFoundError)
    async def not_found(request: Request, error: TaskNotFoundError):
        return JSONResponse({"detail": {"code": "task_not_found"}}, status_code=404)

    @app.exception_handler(TaskConflictError)
    async def conflict(request: Request, error: TaskConflictError):
        return JSONResponse({"detail": {"code": "stale_revision_or_preflight"}}, status_code=409)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        # Pydantic's default errors echo submitted input, including passwords and tokens.
        return JSONResponse(
            {
                "detail": {
                    "code": "invalid_request",
                    "issues": [
                        {"path": ".".join(map(str, e["loc"])), "code": e["type"]}
                        for e in error.errors()
                    ],
                }
            },
            status_code=422,
        )

    @app.middleware("http")
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        # Only the fonts are the same for everyone and never change under their name.
        font = request.url.path.startswith("/assets/fonts/") and response.status_code in (200, 304)
        response.headers["Cache-Control"] = "public, max-age=2592000" if font else "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        # Some browsers do not match WebSockets with 'self'; name this host explicitly.
        host = request.headers.get("host", "")
        sockets = f" ws://{host} wss://{host}" if HOST_HEADER.fullmatch(host) else ""
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            # The page may carry requests to models on the operator's own computer.
            f"connect-src 'self'{sockets} http://localhost:* http://127.0.0.1:*; "
            "frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'self'"
        )
        return response

    @app.get("/health/live")
    async def health_live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    async def health_ready(request: Request) -> dict[str, object]:
        database: Database = request.app.state.database
        ready = database.ping()
        return {
            "status": "ready" if ready else "not_ready",
            "checks": {"database": "ready" if ready else "unavailable"},
        }

    @app.get("/capabilities")
    async def capabilities(request: Request) -> dict[str, object]:
        runtime_settings: Settings = request.app.state.settings
        return {
            "version": __version__,
            "deployment_profile": runtime_settings.deployment_profile,
            "capabilities": {
                "core": "ready",
                "telephony": "not_configured",
                "speech_to_text": "not_configured",
                "text_to_speech": "not_configured",
                "dialogue": "not_configured",
            },
        }

    return app


app = create_app()
