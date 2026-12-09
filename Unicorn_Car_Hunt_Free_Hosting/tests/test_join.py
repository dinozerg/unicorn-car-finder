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
    async def test_closed_connection_retries_same_new_buyer(self):
        from unittest.mock import AsyncMock
        store = SimpleNamespace(aput=AsyncMock(side_effect=[server.OperationalError("connection closed"), None]))
        transport = httpx.ASGITransport(app=server.app)
        with patch.object(server.app.state, "agent", SimpleNamespace(store=store), create=True):
            async with httpx.AsyncClient(transport=transport, base_url="https://classroom.example") as client:
                response = await client.post("/api/join", json={"name":"Sam", "mode":"new"})
                self.assertEqual(response.status_code, 200)
                self.assertIn(server.COOKIE, client.cookies)
                first, retry = store.aput.await_args_list
                self.assertEqual(first, retry)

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

    async def test_return_after_refresh_and_add_context(self):
        saved, profiles = {}, {}
        class Store:
            async def aput(self, ns, key, value, *, index):
                saved[ns[1]] = value
            async def aget(self, ns, key):
                return SimpleNamespace(value=saved[ns[1]]) if ns[1] in saved else None
        async def matches(store, token, name):
            return [{"user":u,"name":v["name"],"time":1} for u,v in saved.items()
                    if (v.get("name_lookup") or v.get("device") == server.device_hash(token))
                    and v["name"].casefold()==name.casefold()]
        async def snapshot(u):
            return {"profile": profiles.get(u, {})}
        async def turn(message, thread, u, *, mobile=False):
            profiles.setdefault(u, {})["drive"] = "AWD"
            return "Recorded"
        agent = SimpleNamespace(store=Store(), snapshot=snapshot, run_agent=turn)
        with patch.object(server.app.state, "agent", agent, create=True), patch.object(server, "matching_buyers", matches):
            transport = httpx.ASGITransport(app=server.app)
            async with httpx.AsyncClient(transport=transport, base_url="https://classroom.example") as client:
                async def join(mode, **extras):
                    return await client.post("/api/join", json=dict(name="SAM", mode=mode, **extras))
                first = (await join("new")).json()
                user = server.serializer.loads(client.cookies[server.COOKIE])["u"]
                profiles[user] = {"budget":12000}
                await join("new")
                self.assertEqual(len(saved), 2)
                client.cookies.delete(server.COOKIE)
                self.assertEqual(len((await join("return")).json()["choices"]), 2)
                result = (await join("return", choice=user)).json()
                self.assertEqual(result["context"]["profile"], {"budget":12000})
                self.assertNotEqual(first["conversation"], result["conversation"])
                stale = await client.post("/api/chat", json={"conversation":first["conversation"],"message":"test"})
                self.assertEqual(stale.status_code, 409)
                updated = await client.post("/api/chat", json={"conversation":result["conversation"],"message":"Prefer AWD"})
                self.assertEqual(updated.json()["context"]["profile"], {"budget":12000,"drive":"AWD"})
                async with httpx.AsyncClient(transport=transport, base_url="https://classroom.example") as visitor:
                    lookup = {"mode":"return", "name":"sam"}
                    self.assertEqual((await visitor.post("/api/join", json=lookup)).status_code, 404)
                    self.assertTrue(result["can_enable_lookup"])
                    self.assertEqual((await join("enable_lookup")).status_code, 200)
                    restored = (await visitor.post("/api/join", json=lookup)).json()
                    self.assertEqual(restored["context"], updated.json()["context"])
                    self.assertNotEqual(restored["conversation"], result["conversation"])
                    await join("new", name_lookup=True)
                    self.assertEqual(len((await visitor.post("/api/join", json=lookup)).json()["choices"]), 2)
                    portable_user = server.serializer.loads(client.cookies[server.COOKIE])["u"]
                    saved.pop(portable_user)
                saved.pop(user)
                self.assertEqual((await join("return", choice=user)).status_code, 404)
                client.cookies.clear()
                self.assertEqual((await join("return")).status_code, 404)
