from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections import Counter, defaultdict
from http.cookies import SimpleCookie
from typing import Any
from uuid import UUID

logger = logging.getLogger("lobby_live")

_loop: asyncio.AbstractEventLoop | None = None
_lock = threading.Lock()
_sockets: dict[UUID, set[Any]] = defaultdict(set)
_online: dict[UUID, Counter[int]] = defaultdict(Counter)


def publish(lobby_id: UUID, revision: int) -> None:
    loop = _loop
    if loop is not None:
        loop.call_soon_threadsafe(_broadcast, lobby_id, {"type": "revision", "revision": revision})


def online_members(lobby_id: UUID) -> set[int]:
    with _lock:
        return {member for member, count in _online.get(lobby_id, Counter()).items() if count > 0}


def running() -> bool:
    return _loop is not None


def _broadcast(lobby_id: UUID, message: dict[str, Any]) -> None:
    text = json.dumps(message)
    for socket in list(_sockets.get(lobby_id, ())):
        asyncio.ensure_future(_send(socket, text))


async def _send(socket: Any, text: str) -> None:
    try:
        await socket.send(text)
    except Exception:
        pass


def start(app: Any) -> None:
    port = int(app.config.get("LOBBY_LIVE_PORT") or 0)
    if not port or _loop is not None:
        return
    ready = threading.Event()
    thread = threading.Thread(target=_serve, args=(app, port, ready), name="lobby-live", daemon=True)
    thread.start()
    ready.wait(10)


def _serve(app: Any, port: int, ready: threading.Event) -> None:
    global _loop
    from websockets.asyncio.server import serve

    async def main() -> None:
        global _loop
        try:
            async with serve(lambda socket: _handle(app, socket), "127.0.0.1", port, max_size=4096):
                _loop = asyncio.get_running_loop()
                logger.info("Live lobby updates on 127.0.0.1:%d", port)
                ready.set()
                await asyncio.Future()
        finally:
            ready.set()

    try:
        asyncio.run(main())
    except Exception:
        logger.exception("The live lobby update server stopped")
    finally:
        _loop = None


async def _handle(app: Any, socket: Any) -> None:
    request = socket.request
    path = request.path.split("?", 1)[0].rstrip("/")
    lobby_key = path.rsplit("/", 1)[-1]
    session_id = _session_id(app, request.headers.get("Cookie", ""))
    loop = asyncio.get_running_loop()
    access = await loop.run_in_executor(None, _check_access, app, lobby_key, session_id)
    if access is None:
        await socket.close(4403, "Not allowed")
        return
    lobby_id, member_id, revision = access
    with _lock:
        _sockets[lobby_id].add(socket)
        if member_id is not None:
            _online[lobby_id][member_id] += 1
    if member_id is not None:
        _broadcast_online(lobby_id)
    try:
        await socket.send(json.dumps({"type": "revision", "revision": revision}))
        async for _ in socket:
            pass
    except Exception:
        pass
    finally:
        with _lock:
            _sockets[lobby_id].discard(socket)
            if not _sockets[lobby_id]:
                del _sockets[lobby_id]
            if member_id is not None:
                _online[lobby_id][member_id] -= 1
                if _online[lobby_id][member_id] <= 0:
                    del _online[lobby_id][member_id]
                if not _online[lobby_id]:
                    del _online[lobby_id]
        if member_id is not None:
            _broadcast_online(lobby_id)


def _broadcast_online(lobby_id: UUID) -> None:
    _broadcast(lobby_id, {"type": "online", "members": sorted(online_members(lobby_id))})


def _session_id(app: Any, cookie_header: str) -> UUID | None:
    cookie = SimpleCookie()
    try:
        cookie.load(cookie_header)
    except Exception:
        return None
    name = app.config.get("SESSION_COOKIE_NAME", "session")
    if name not in cookie:
        return None
    serializer = app.session_interface.get_signing_serializer(app)
    if serializer is None:
        return None
    try:
        data = serializer.loads(cookie[name].value,
                                max_age=int(app.permanent_session_lifetime.total_seconds()))
    except Exception:
        return None
    session_id = data.get("_id")
    return session_id if isinstance(session_id, UUID) else None


def _check_access(app: Any, lobby_key: str, session_id: UUID | None) -> tuple[UUID, int | None, int] | None:
    from pony.orm import db_session
    from . import service
    try:
        lobby_id = app.url_map.converters["suuid"](app.url_map).to_python(lobby_key)
    except Exception:
        return None
    with db_session:
        from ..models import GameLobby
        lobby = GameLobby.get(id=lobby_id)
        if lobby is None:
            return None
        member = service.member_of(lobby, session_id) if session_id else None
        if member is None and not service.can_view(lobby, session_id):
            return None
        return lobby.id, member.id if member else None, lobby.revision

