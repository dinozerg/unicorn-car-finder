import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native"))
import server


class JoinTests(unittest.IsolatedAsyncioTestCase):
    async def test_classroom_arrival(self):
        saved = {}
        class Store:
            async def aput(self, ns, key, value, *, index):
                await asyncio.sleep(0)
                saved[ns] = value
            async def aget(self, ns, key):
                return SimpleNamespace(value=saved[ns])

        async def join(i):
            name = "Buyer " + chr(65 + i % 26) + chr(65 + i // 26)
            transport = httpx.ASGITransport(app=server.app)
            async with httpx.AsyncClient(transport=transport, base_url="https://classroom.example") as c:
                r = await c.post("/api/join", json={"name":name})
                self.assertEqual(r.json(), {"name":name})
                user = server.serializer.loads(c.cookies.get(server.COOKIE))["u"]
                self.assertEqual(saved["classroom", user], {"name":name, "share_profile":False})
                saved["classroom", user]["share_profile"] = True
                await c.post("/api/join", json={"name":name})
                self.assertTrue(saved["classroom", user]["share_profile"])

        with patch.object(server.app.state, "agent", SimpleNamespace(store=Store()), create=True):
            await asyncio.gather(*(join(i) for i in range(30)))
        self.assertEqual(len(saved), 30)
