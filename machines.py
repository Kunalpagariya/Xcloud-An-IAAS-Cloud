"""Single-host QEMU lifecycle. Only trusted, administrator-installed templates."""
import asyncio
import os
import shutil

from aiohttp import web

IMAGES = {"ubuntu": "Ubuntu", "debian": "Debian", "fedora": "Fedora"}
SIZES = {"standard": (2, 2048), "performance": (4, 4096)}


class Machines:
    sizes = SIZES

    async def connect(self, mid):
        reader, writer = await asyncio.open_unix_connection(str(self.socket(mid)))
        return reader, writer, None

    async def remove(self, mid):
        self.disk(mid).unlink(missing_ok=True)

    def __init__(self, state, images):
        self.state = state.resolve()
        self.images = images.resolve()
        self.active = {}
        self.lock = asyncio.Lock()

    def catalog(self):
        return {key: title for key, title in IMAGES.items()
                if self.base(key).is_file()}

    def ready(self):
        return bool(shutil.which("qemu-system-x86_64") and shutil.which("qemu-img"))

    def base(self, image):
        return self.images / (image + ".qcow2")

    def disk(self, mid):
        return self.state / (mid + ".qcow2")

    def socket(self, mid):
        return self.state / (mid + ".sock")

    def running(self, mid):
        proc = self.active.get(mid)
        return proc is not None and proc.returncode is None

    async def start(self, row):
        mid = row["id"]
        if self.running(mid):
            return
        if not self.ready() or row["image"] not in self.catalog():
            raise web.HTTPServiceUnavailable(text="Host or OS image unavailable")
        if sum(self.running(k) for k in self.active) >= 4:
            raise web.HTTPConflict(text="Host limit reached. Stop another desktop first.")
        disk = self.disk(mid)
        if not disk.exists():
            proc = await asyncio.create_subprocess_exec(
                "qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2",
                "-b", str(self.base(row["image"])), str(disk))
            if await proc.wait():
                disk.unlink(missing_ok=True)
                raise web.HTTPBadGateway(text="Disk creation failed")
        cpu, ram = SIZES[row["size"]]
        self.socket(mid).unlink(missing_ok=True)
        accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
        args = [
            "qemu-system-x86_64", "-accel", accel, "-smp", str(cpu), "-m", str(ram),
            "-drive", f"file={disk.name},format=qcow2,if=virtio",
            "-nic", "none", "-monitor", "none", "-serial", "none",
            "-vga", "std", "-usb", "-device", "usb-tablet",
            "-display", "none", "-vnc", "unix:" + self.socket(mid).name,
        ]
        proc = await asyncio.create_subprocess_exec(*args, cwd=self.state)
        self.active[mid] = proc
        for _ in range(150):
            await asyncio.sleep(0.1)
            if not self.running(mid):
                break
            if self.socket(mid).is_socket():
                return
        await self.stop(mid)
        raise web.HTTPBadGateway(text="VM failed to start. Check the host logs.")

    async def stop(self, mid):
        proc = self.active.pop(mid, None)
        if proc and proc.returncode is None:
            try:
                proc.terminate()
                await asyncio.wait_for(proc.wait(), 10)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
        self.socket(mid).unlink(missing_ok=True)

    async def close(self):
        async with self.lock:
            for mid in list(self.active):
                await self.stop(mid)
