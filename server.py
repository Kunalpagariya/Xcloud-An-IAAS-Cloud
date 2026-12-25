import asyncio
import getpass
import hashlib
import os
import re
import secrets
import sqlite3
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web, WSMsgType
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from machines import Machines
from containers import Containers

ROOT = Path(__file__).resolve().parent
TTL = 8 * 3600
HASH = PasswordHasher()
routes = web.RouteTableDef()


def database(state):
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(state / "cloud.db", isolation_level=None)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, password TEXT);
        CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, owner TEXT, expires REAL);
        CREATE TABLE IF NOT EXISTS machines(id TEXT PRIMARY KEY, owner TEXT, name TEXT,
            image TEXT, size TEXT, created INTEGER, UNIQUE(owner, name));
    """)
    return db


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Cloud:
    def __init__(self, state, images, origin):
        self.origin = origin
        self.db = database(state)
        self.vm = (Containers if os.getenv("XCLOUD_BACKEND") == "podman" else Machines)(state, images)
        self.attempts = {}
        self.auth_slots = asyncio.Semaphore(2)
        self.dummy = HASH.hash(secrets.token_hex(32))
        self.sockets = {}

    def identity(self, req):
        row = self.db.execute("SELECT owner FROM sessions WHERE id=? AND expires>?",
                              (req["sid"], time.time())).fetchone()
        if not row:
            raise web.HTTPUnauthorized(text="Please sign in again")
        return row[0]

    def owned(self, req):
        row = self.db.execute("SELECT * FROM machines WHERE id=? AND owner=?",
                              (req.match_info["mid"], self.identity(req))).fetchone()
        if not row:
            raise web.HTTPNotFound(text="Desktop not found")
        return row

    def describe(self, row):
        return dict(id=row["id"], name=row["name"], image=row["image"],
                    size=row["size"], running=self.vm.running(row["id"]))

    async def shutdown(self, app):
        await asyncio.gather(*(ws.close() for ws in list(self.sockets)))
        await self.vm.close()


@web.middleware
async def guard(req, handler):
    cloud = req.config_dict[CLOUD]
    if req.host != urlsplit(cloud.origin).netloc:
        raise web.HTTPForbidden()
    if req.method != "GET" or req.path.endswith("/console"):
        if req.headers.get("Origin") != cloud.origin:
            raise web.HTTPForbidden(text="Origin mismatch")
    req["sid"] = digest(req.cookies.get("session", ""))
    if req.path.startswith("/api/") and req.path != "/api/login":
        req["user"] = cloud.identity(req)
    return await handler(req)


async def body(req):
    if req.content_type != "application/json":
        raise web.HTTPBadRequest(text="Expected JSON")
    try:
        data = await req.json()
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid JSON")
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise web.HTTPBadRequest(text="Invalid form")
    return data


@routes.post("/api/login")
async def login(req):
    c = req.config_dict[CLOUD]
    data = await body(req)
    user, password = data.get("user", ""), data.get("password", "")
    now = time.time()
    c.attempts = {k: v for k, v in c.attempts.items() if v[0] > now - 60}
    count = c.attempts.setdefault(req.remote, [now, 0])
    if count[1] >= 10:
        raise web.HTTPTooManyRequests(text="Too many attempts. Try again in a minute.")
    count[1] += 1
    row = c.db.execute("SELECT password FROM users WHERE name=?", (user,)).fetchone()
    try:
        async with c.auth_slots:
            await asyncio.to_thread(HASH.verify, row[0] if row else c.dummy, password)
    except VerifyMismatchError:
        raise web.HTTPUnauthorized(text="Incorrect username or password")
    if not row:
        raise web.HTTPUnauthorized()
    count[1] -= 1
    token = secrets.token_urlsafe(32)
    c.db.execute("DELETE FROM sessions WHERE id=? OR expires<=?", (req["sid"], now))
    c.db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), user, now + TTL))
    res = web.json_response({"user": user})
    res.set_cookie("session", token, httponly=True, secure=c.origin.startswith("https:"),
                   samesite="Strict", max_age=TTL)
    return res


@routes.post("/api/logout")
async def logout(req):
    c = req.config_dict[CLOUD]
    c.db.execute("DELETE FROM sessions WHERE id=?", (req["sid"],))
    for ws, sid in list(c.sockets.items()):
        if sid == req["sid"]:
            await ws.close()
    res = web.json_response({})
    res.del_cookie("session")
    return res


@routes.get("/api/desktops")
async def inventory(req):
    c = req.config_dict[CLOUD]
    rows = c.db.execute("SELECT * FROM machines WHERE owner=? ORDER BY created DESC",
                        (req["user"],))
    return web.json_response(dict(user=req["user"], ready=c.vm.ready(), sizes=c.vm.sizes,
                                  images=c.vm.catalog(), desktops=[c.describe(r) for r in rows]))


@routes.post("/api/desktops")
async def create(req):
    c = req.config_dict[CLOUD]
    data = await body(req)
    name = data.get("name", "").strip()
    image, size = data.get("image"), data.get("size")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}", name):
        raise web.HTTPBadRequest(text="Use 1–40 letters, numbers, spaces, dots, underscores or dashes.")
    if image not in c.vm.catalog() or size not in c.vm.sizes:
        raise web.HTTPBadRequest(text="Choose an available OS and size")
    async with c.vm.lock:
        user = c.identity(req)
        if c.db.execute("SELECT COUNT(*) FROM machines WHERE owner=?", (user,)).fetchone()[0] >= 5:
            raise web.HTTPConflict(text="Five desktop limit reached")
        mid = secrets.token_hex(12)
        try:
            c.db.execute("INSERT INTO machines VALUES(?,?,?,?,?,?)",
                         (mid, user, name, image, size, time.time_ns()))
        except sqlite3.IntegrityError:
            raise web.HTTPConflict(text="Choose a different desktop name")
        row = c.db.execute("SELECT * FROM machines WHERE id=?", (mid,)).fetchone()
        try:
            await c.vm.start(row)
        except Exception:
            await c.vm.stop(mid)
            await c.vm.remove(mid)
            c.db.execute("DELETE FROM machines WHERE id=?", (mid,))
            raise
        return web.json_response(c.describe(row), status=201)


@routes.post("/api/desktops/{mid}/{action:start|stop}")
async def power(req):
    c = req.config_dict[CLOUD]
    async with c.vm.lock:
        row = c.owned(req)
        if req.match_info["action"] == "start":
            await c.vm.start(row)
        else:
            await c.vm.stop(row["id"])
        return web.json_response(c.describe(row))


@routes.delete("/api/desktops/{mid}")
async def destroy(req):
    c = req.config_dict[CLOUD]
    async with c.vm.lock:
        mid = c.owned(req)["id"]
        if c.vm.running(mid):
            raise web.HTTPConflict(text="Shut down the desktop first")
        await c.vm.remove(mid)
        c.db.execute("DELETE FROM machines WHERE id=?", (mid,))
        return web.json_response({})


@routes.get("/api/desktops/{mid}/console", allow_head=False)
async def console(req):
    c = req.config_dict[CLOUD]
    mid = c.owned(req)["id"]
    ws = web.WebSocketResponse(heartbeat=25)
    if not ws.can_prepare(req).ok:
        raise web.HTTPBadRequest(text="WebSocket required")
    if not c.vm.running(mid):
        raise web.HTTPConflict(text="Desktop is stopped")
    try:
        reader, writer, relay = await c.vm.connect(mid)
    except OSError:
        raise web.HTTPBadGateway(text="Console unavailable")

    async def downstream():
        while chunk := await reader.read(65536):
            await ws.send_bytes(chunk)

    async def upstream():
        async for msg in ws:
            if msg.type != WSMsgType.BINARY:
                break
            writer.write(msg.data)
            await writer.drain()

    async def expiry():
        while True:
            await asyncio.sleep(1)
            try:
                c.identity(req)
            except web.HTTPUnauthorized:
                return

    tasks = []
    try:
        c.identity(req)
        await ws.prepare(req)
        c.sockets[ws] = req["sid"]
        tasks = [asyncio.create_task(f()) for f in (downstream, upstream, expiry)]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        c.sockets.pop(ws, None)
        writer.close()
        if relay is not None:
            try:
                await asyncio.wait_for(relay.wait(), 2)
            except asyncio.TimeoutError:
                relay.kill()
                await relay.wait()
        if ws.prepared:
            await ws.close()
    return ws


CLOUD = web.AppKey("cloud", Cloud)


async def headers(req, response):
    response.headers.update({
        "Cache-Control": "no-store" if req.path.startswith("/api/") else "no-cache",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                   "img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'",
    })


async def index(req):
    return web.FileResponse(ROOT / "web/index.html")


def application(state, images, origin):
    app = web.Application(middlewares=[guard], client_max_size=8192)
    app[CLOUD] = Cloud(state, images, origin)
    app.on_shutdown.append(app[CLOUD].shutdown)
    app.on_response_prepare.append(headers)
    app.add_routes(routes)
    app.router.add_get("/", index)
    app.router.add_static("/web/", ROOT / "web")
    for directory in ("core", "vendor"):
        app.router.add_static("/novnc/" + directory, ROOT / "novnc" / directory)
    return app


if __name__ == "__main__":
    os.umask(0o077)
    state = ROOT / "state"
    if os.getenv("XCLOUD_BACKEND") == "podman":
        state = state / "podman"
    if len(sys.argv) == 3 and sys.argv[1] == "add-user":
        user = sys.argv[2]
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,32}", user):
            sys.exit("Invalid username")
        password = getpass.getpass("New password (12+ characters): ")
        if len(password) < 12 or password != getpass.getpass("Confirm password: "):
            sys.exit("Password too short or confirmation mismatch")
        database(state).execute("INSERT INTO users VALUES(?,?)", (user, HASH.hash(password)))
    elif len(sys.argv) == 1:
        origin = os.getenv("XCLOUD_ORIGIN", "http://127.0.0.1:8080")
        web.run_app(application(state, ROOT / "images", origin), host="127.0.0.1", port=8080)
    else:
        sys.exit("Usage: python server.py [add-user NAME]")
