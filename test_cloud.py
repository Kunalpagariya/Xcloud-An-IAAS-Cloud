import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import AioHTTPTestCase

from server import application, CLOUD, HASH


class CloudTest(AioHTTPTestCase):
    async def get_application(self):
        self.tmp = tempfile.TemporaryDirectory(dir="/tmp")
        folder = Path(self.tmp.name)
        app = application(folder, folder, "")
        self.c = app[CLOUD]
        self.vm = self.c.vm
        self.vm.base("ubuntu").touch()
        for user in ("alice", "bob"):
            self.c.db.execute("INSERT INTO users VALUES(?,?)", (user, HASH.hash(user)))
        return app

    async def setUpAsync(self):
        await super().setUpAsync()
        self.c.origin = str(self.client.make_url("/")).rstrip("/")
        self.headers = {"Origin": self.c.origin}

    async def tearDownAsync(self):
        await super().tearDownAsync()
        self.c.db.close()
        self.tmp.cleanup()

    async def login(self, name="alice"):
        res = await self.client.post("/api/login", headers=self.headers,
                                     json={"user": name, "password": name})
        self.assertEqual(res.status, 200)
        self.assertTrue(res.cookies["session"]["httponly"])
        self.assertEqual(res.cookies["session"]["samesite"], "Strict")

    async def test_access(self):
        self.assertEqual((await self.client.get("/api/desktops")).status, 401)
        self.assertEqual((await self.client.post("/api/login")).status, 403)
        bad = await self.client.post("/api/login", headers=self.headers,
                                     json={"user": "alice", "password": "bad"})
        self.assertEqual(bad.status, 401)
        await self.login()
        self.c.db.execute("UPDATE sessions SET expires=0")
        self.assertEqual((await self.client.get("/api/desktops")).status, 401)

    async def test_lifecycle(self):
        await self.login()
        async def create(image="ubuntu"):
            return await self.client.post("/api/desktops", headers=self.headers,
                                          json=dict(name="Studio", image=image, size="standard"))
        self.assertEqual((await create("../")).status, 400)
        with patch.object(self.vm, "ready", return_value=False):
            self.assertEqual((await create()).status, 503)
        with patch.object(self.vm, "start") as start:
            res = await create()
            self.assertEqual(res.status, 201)
            self.assertEqual((await create()).status, 409)
            path = "/api/desktops/" + (await res.json())["id"]
            self.assertEqual((await self.client.post(path+"/start", headers=self.headers)).status, 200)
            self.assertEqual(start.await_count, 2)
        self.client.session.cookie_jar.clear()
        await self.login("bob")
        self.assertEqual((await (await self.client.get("/api/desktops")).json())["desktops"], [])
        self.assertEqual((await self.client.post(path+"/stop", headers=self.headers)).status, 404)
        self.assertEqual((await self.client.delete(path, headers=self.headers)).status, 404)
        with self.assertRaises(WSServerHandshakeError) as error:
            await self.client.ws_connect(path+"/console", headers=self.headers)
        self.assertEqual(error.exception.status, 404)
        await self.login()
        self.assertEqual((await self.client.delete(path, headers=self.headers)).status, 200)

    async def test_console(self):
        await self.login()
        self.c.db.execute("INSERT INTO machines VALUES('demo','alice','Demo','ubuntu','standard',1)")
        async def echo(reader, writer):
            writer.write(await reader.read(64))
            await reader.read()
            writer.close()
        server = await asyncio.start_unix_server(echo, path=str(self.vm.socket("demo")))
        async with server:
            with patch.object(self.vm, "running", return_value=True):
                path = "/api/desktops/demo/console"
                with self.assertRaises(WSServerHandshakeError) as error:
                    await self.client.ws_connect(path, origin="https://example.org")
                self.assertEqual(error.exception.status, 403)
                ws = await self.client.ws_connect(path, headers=self.headers)
                await ws.send_bytes(b"RFB")
                self.assertEqual(await ws.receive_bytes(timeout=3), b"RFB")
                logout = asyncio.create_task(self.client.post("/api/logout", headers=self.headers))
                await ws.receive(timeout=3)
                self.assertTrue(ws.closed)
                self.assertEqual((await logout).status, 200)
                self.assertEqual((await self.client.get("/api/desktops")).status, 401)


class QemuTest(unittest.IsolatedAsyncioTestCase):
    async def test_real_qemu_overlay_and_vnc(self):
        """No OS download required. Exercise QEMU firmware and the real VNC socket."""
        from machines import Machines
        with tempfile.TemporaryDirectory(dir="/tmp") as folder:
            vm = Machines(Path(folder), Path(folder))
            if not vm.ready():
                self.skipTest("QEMU unavailable")
            proc = await asyncio.create_subprocess_exec(
                "qemu-img", "create", "-q", "-f", "qcow2", str(vm.base("ubuntu")), "64M")
            self.assertEqual(await proc.wait(), 0)
            row = dict(id="firmware", image="ubuntu", size="standard")
            try:
                for _ in range(2):
                    await vm.start(row)
                    self.assertTrue(vm.disk("firmware").is_file())
                    reader, writer = await asyncio.open_unix_connection(str(vm.socket("firmware")))
                    self.assertEqual(await asyncio.wait_for(reader.readexactly(4), 5), b"RFB ")
                    writer.close()
                    await writer.wait_closed()
                    await vm.stop("firmware")
            finally:
                await vm.close()
