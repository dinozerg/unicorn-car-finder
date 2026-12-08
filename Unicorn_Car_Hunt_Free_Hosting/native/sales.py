"""Persistent classroom sales. Catalog IDs identify physical simulated listings."""
import json
from datetime import datetime, timezone
from fastapi import HTTPException
from psycopg.rows import tuple_row
from engine import dealer_inventory


async def sold_ids(store):
    async with store._lakebase.connection() as conn:
        async with conn.cursor(row_factory=tuple_row) as cur:
            await cur.execute("SELECT key FROM unicorn_memory.store WHERE prefix = 'dealer.sales'")
            return {row[0] for row in await cur.fetchall()}


def available_cars(sold, size=None, deal=0):
    return [car for car in dealer_inventory(size, deal) if car["id"] not in sold]


async def sell_listing(store, buyer, listing):
    car = next((c for c in dealer_inventory() if c["id"] == listing), None)
    if car is None:
        raise HTTPException(404, "Unknown listing.")
    prefix = "buyers." + buyer
    async with store._lakebase.connection() as conn:
        async with conn.transaction(), conn.cursor(row_factory=tuple_row) as cur:
            await cur.execute("""SELECT 1 FROM unicorn_memory.store
                WHERE ((prefix=%s AND key='sharing') OR (prefix=%s AND key='structured_profile'))
                  AND (expires_at IS NULL OR expires_at > now()) LIMIT 1 FOR UPDATE""",
                              ("classroom." + buyer, prefix))
            if not await cur.fetchone():
                raise HTTPException(404, "Buyer no longer available.")
            await cur.execute("""SELECT value::jsonb ->> 'content' FROM unicorn_memory.store
                WHERE prefix=%s AND key='structured_profile' AND (expires_at IS NULL OR expires_at > now()) FOR UPDATE""", (prefix,))
            row = await cur.fetchone()
            profile = json.loads(row[0]) if row else {}
            purchases = profile.setdefault("purchases", [])
            for purchase in purchases:
                if purchase["id"] == listing:
                    return purchase
            purchase = {k:car[k] for k in ("id", "name", "price", "miles")}
            purchase["sold_at"] = datetime.now(timezone.utc).isoformat()
            await cur.execute("""INSERT INTO unicorn_memory.store (prefix,key,value)
                VALUES ('dealer.sales',%s,%s) ON CONFLICT (prefix,key) DO NOTHING RETURNING key""",
                              (listing, json.dumps({"sold_at":purchase["sold_at"]})))
            if not await cur.fetchone():
                raise HTTPException(409, "This vehicle has already been sold.")
            purchases.append(purchase)
            await cur.execute("""INSERT INTO unicorn_memory.store (prefix,key,value)
                VALUES (%s,'structured_profile',%s) ON CONFLICT (prefix,key) DO UPDATE
                SET value=excluded.value, updated_at=now(), expires_at=NULL""",
                              (prefix, json.dumps({"content":json.dumps(profile)})))
    return purchase
