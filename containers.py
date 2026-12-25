"""Native Linux desktops for small ARM hosts using local rootless Podman."""
import asyncio
import shutil
from aiohttp import web
from machines import Machines

IMAGE = "localhost/xcloud-xfce:1"
LIMITS = {"standard": (1, 2048), "performance": (2, 4096)}


async def command(*args):
    proc = await asyncio.create_subprocess_exec(
        "podman", *args, stdout=asyncio.subprocess.DEVNULL)
    return await proc.wait()


class Containers(Machines):
    sizes = LIMITS

    def catalog(self):
        return {"debian": "Debian XFCE"}

    def ready(self):
        return bool(shutil.which("podman"))

    async def start(self, row):
        mid = row["id"]
        if self.running(mid):
            return
        if not self.ready() or row["image"] != "debian":
            raise web.HTTPServiceUnavailable(text="Podman or desktop unavailable")
        if sum(self.running(k) for k in self.active) >= 2:
            raise web.HTTPConflict(text="Two desktops are already running on this host.")
        name = "xcloud-" + mid
        cpu, ram = self.sizes[row["size"]]
        self.active[mid] = await asyncio.create_subprocess_exec(
            "podman", "run", "--rm", "--pull=never", "--name", name,
            "--network=none", "--cap-drop=all", "--security-opt=no-new-privileges",
            "--pids-limit=384", "--cpus", str(cpu), "--memory", f"{ram}m",
            "--volume", f"{name}:/home/desktop:U", IMAGE)
        for _ in range(60):
            await asyncio.sleep(.4)
            if not self.running(mid):
                break
            if not await command("exec", name, "pgrep", "-x", "xfce4-session"):
                return
        await self.stop(mid)
        raise web.HTTPBadGateway(text="Desktop failed to start. Check Podman and the image.")

    async def connect(self, mid):
        proc = await asyncio.create_subprocess_exec(
            "podman", "exec", "-i", "xcloud-" + mid, "socat", "-", "TCP4:127.0.0.1:5901",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        return proc.stdout, proc.stdin, proc

    async def stop(self, mid):
        if self.running(mid):
            await command("stop", "--time=4", "xcloud-" + mid)
        await super().stop(mid)

    async def remove(self, mid):
        name = "xcloud-" + mid
        status = await command("volume", "exists", name)
        if status == 1:
            return
        if status or await command("volume", "rm", name):
            raise web.HTTPConflict(text="Could not remove the private home volume")
