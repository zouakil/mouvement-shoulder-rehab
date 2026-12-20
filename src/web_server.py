"""Starlette + Uvicorn local server backing the desktop WebView UI."""
from __future__ import annotations

import asyncio
from pathlib import Path
import socket
import threading
import time

from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
import uvicorn

from src.app_backend import RehabController

UI_DIR = Path(__file__).resolve().parent / "ui"


async def _mjpeg_generator(render_fn, interval_sec: float, active_check=None):
    inactive = 0
    while True:
        if active_check is not None and not active_check():
            inactive += 1
            if inactive >= 10:
                break
            await asyncio.sleep(0.15)
            continue
        inactive = 0
        try:
            frame = await asyncio.to_thread(render_fn)
        except Exception:
            frame = b""
        if frame:
            header = (
                b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                + str(len(frame)).encode("ascii")
                + b"\r\n\r\n"
            )
            yield header + frame + b"\r\n"
        await asyncio.sleep(interval_sec)


def create_app(controller: RehabController) -> Starlette:
    async def index(_request):
        return FileResponse(UI_DIR / "index.html")

    async def get_state(_request):
        return JSONResponse(controller.state_snapshot())

    async def get_accounts(_request):
        return JSONResponse({"accounts": controller.list_accounts()})

    async def post_login(request):
        data = await request.json()
        try:
            return JSONResponse(controller.login_with_code(data.get("code", "")))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    async def post_signup(request):
        data = await request.json()
        try:
            return JSONResponse(controller.signup_patient(data))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    async def post_continue(_request):
        return JSONResponse(controller.continue_from_code())

    async def post_logout(_request):
        return JSONResponse(controller.logout())

    async def post_willy_hello(request):
        data = await request.json()
        return JSONResponse(controller.willy_hello(str(data.get("page", ""))))

    async def post_pain_before(request):
        data = await request.json()
        return JSONResponse(controller.submit_pain_before(
            data.get("level", 0),
            seated=data.get("seated"),
            force_continue=bool(data.get("force_continue", False)),
        ))

    async def post_pain_rest(request):
        data = await request.json()
        return JSONResponse(controller.stop_for_pain(level=data.get("level"), seated=data.get("seated")))

    async def post_pain_after(request):
        data = await request.json()
        return JSONResponse(controller.submit_pain_after(data.get("level", 0)))

    async def post_exercise_start(_request):
        return JSONResponse(controller.start_current_exercise())

    async def post_exercise_redo(request):
        data = await request.json()
        return JSONResponse(controller.redo_exercise(data.get("index", 0)))

    async def post_exercise_pause(_request):
        return JSONResponse(controller.toggle_pause())

    async def post_exercise_recalibrate(_request):
        return JSONResponse(controller.recalibrate())

    async def post_exercise_finish(_request):
        return JSONResponse(controller.finish_exercise_early())

    async def post_exercise_hurt(_request):
        return JSONResponse(controller.report_pain_stop())

    async def post_assessment_restart(_request):
        return JSONResponse(controller.restart_assessment())

    async def post_export_pdf(_request):
        return JSONResponse(controller.export_pdf())

    async def post_camera(request):
        data = await request.json()
        return JSONResponse(controller.switch_camera(data.get("index", 0)))

    async def post_cameras_refresh(_request):
        return JSONResponse(controller.refresh_cameras())

    async def post_posture(request):
        data = await request.json()
        return JSONResponse(controller.set_posture(bool(data.get("seated", True))))

    async def post_language(request):
        data = await request.json()
        return JSONResponse(controller.set_language(data.get("language", "en")))

    async def post_mute(_request):
        return JSONResponse(controller.toggle_mute())

    async def post_mirror(_request):
        return JSONResponse(controller.toggle_mirror())

    def video_live(_request):
        return StreamingResponse(
            _mjpeg_generator(controller.render_live_jpeg, 0.033, lambda: controller.stage == "exercise"),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"},
        )

    def video_demo(_request):
        return StreamingResponse(
            _mjpeg_generator(controller.render_demo_jpeg, 0.05, lambda: controller.stage == "preview"),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"},
        )

    async def willy_png(_request):
        data = await asyncio.to_thread(controller.render_willy_bytes)
        return Response(data, media_type="image/png", headers={"Cache-Control": "no-store"})

    async def ws_state(websocket):
        await websocket.accept()
        last_willy_key = None
        try:
            while True:
                snap = controller.state_snapshot()
                w_key, w_b64 = await asyncio.to_thread(controller.render_willy_b64)
                if w_b64 and w_key != last_willy_key:
                    snap["willy_png"] = w_b64
                    last_willy_key = w_key
                await websocket.send_json(snap)
                stage = snap.get("stage")
                await asyncio.sleep(0.08 if stage in ("exercise", "preview") else 0.14)
        except Exception:
            pass

    routes = [
        Route("/", index),
        Route("/api/state", get_state),
        Route("/api/accounts", get_accounts),
        Route("/api/auth/login", post_login, methods=["POST"]),
        Route("/api/auth/signup", post_signup, methods=["POST"]),
        Route("/api/auth/continue", post_continue, methods=["POST"]),
        Route("/api/auth/logout", post_logout, methods=["POST"]),
        Route("/api/willy/hello", post_willy_hello, methods=["POST"]),
        Route("/api/pain/before", post_pain_before, methods=["POST"]),
        Route("/api/pain/rest", post_pain_rest, methods=["POST"]),
        Route("/api/pain/after", post_pain_after, methods=["POST"]),
        Route("/api/exercise/start", post_exercise_start, methods=["POST"]),
        Route("/api/exercise/redo", post_exercise_redo, methods=["POST"]),
        Route("/api/exercise/pause", post_exercise_pause, methods=["POST"]),
        Route("/api/exercise/recalibrate", post_exercise_recalibrate, methods=["POST"]),
        Route("/api/exercise/finish", post_exercise_finish, methods=["POST"]),
        Route("/api/exercise/hurt", post_exercise_hurt, methods=["POST"]),
        Route("/api/assessment/restart", post_assessment_restart, methods=["POST"]),
        Route("/api/export/pdf", post_export_pdf, methods=["POST"]),
        Route("/api/settings/camera", post_camera, methods=["POST"]),
        Route("/api/settings/cameras/refresh", post_cameras_refresh, methods=["POST"]),
        Route("/api/settings/posture", post_posture, methods=["POST"]),
        Route("/api/settings/language", post_language, methods=["POST"]),
        Route("/api/settings/mute", post_mute, methods=["POST"]),
        Route("/api/settings/mirror", post_mirror, methods=["POST"]),
        Route("/api/video/live", video_live),
        Route("/api/video/demo", video_demo),
        Route("/api/willy.png", willy_png),
        WebSocketRoute("/ws/state", ws_state),
        Mount("/static", StaticFiles(directory=UI_DIR), name="static"),
    ]
    return Starlette(routes=routes)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_server(controller: RehabController, host: str = "127.0.0.1", port: int = 0):
    """Run the Starlette app in a daemon Uvicorn thread and return (server, url)."""
    chosen_port = port or free_port()
    app = create_app(controller)
    config = uvicorn.Config(app, host=host, port=chosen_port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="rehab-uvicorn", daemon=True)
    thread.start()
    deadline = time.monotonic() + 5.0
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    return server, f"http://{host}:{chosen_port}"
