"""Start a real native desktop, verify VNC, restart and verify home persistence."""
import asyncio
import secrets
import tempfile
from pathlib import Path
from containers import Containers, command


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        vm = Containers(Path(tmp), Path(tmp))
        mid = secrets.token_hex(12)
        row = dict(id=mid, image="debian", size="standard")
        try:
            for action in ("touch", "stat"):
                await vm.start(row)
                reader, writer, proc = await vm.connect(mid)
                try:
                    greeting = await asyncio.wait_for(reader.readexactly(12), 10)
                    if not greeting.startswith(b"RFB "):
                        raise RuntimeError("No VNC greeting")
                finally:
                    writer.close()
                    await asyncio.wait_for(proc.wait(), 10)
                if await command("exec", "xcloud-" + mid, action, "/home/desktop/saved"):
                    raise RuntimeError("Home volume check failed")
                await vm.stop(mid)
        finally:
            await vm.close()
            await vm.remove(mid)


asyncio.run(main())
