"""Read-only classroom view of confirmed buyer profiles."""
import hashlib
import json
import os
from contextlib import contextmanager
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from string import Template
from uuid import UUID
from typing import Literal

LotSize = Literal["1", "100", "1000"]
Sort = Literal["fit", "coverage", "readiness", "name"]

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from context_profile import effective
from engine import FIELDS, PREFERENCE_FIELDS, PRESETS, TARGET, assess, normalize, dealer_inventory, rank_cars


def require_presenter(request: Request):
    allowed = set(os.environ.get("UNICORN_PRESENTER_IDS", "").split())
    identities = request.headers.getlist("x-forwarded-user")
    if len(identities) != 1 or identities[0] not in allowed:
        raise HTTPException(403, "Presenter access required")


# The classroom app runs one async worker. Reserve the buyer across each
# mutating operation so deletion cannot race a running turn or sharing update.
active_buyers = set()


@contextmanager
def buyer_write(buyer):
    if buyer in active_buyers:
        raise HTTPException(409, "This buyer is being updated. Try again shortly.")
    active_buyers.add(buyer)
    try:
        yield
    finally:
        active_buyers.remove(buyer)


router = APIRouter()
template = Template(Path(__file__).with_name("presenter.html").read_text())
query = """
    WITH profiles AS (
        SELECT prefix, value::jsonb ->> 'content' AS content, updated_at
        FROM unicorn_memory.store
        WHERE key = 'structured_profile' AND prefix ~ '^buyers[.][0-9a-f-]{36}$'
          AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
    ), sharing AS (
        SELECT replace(prefix,'classroom.','buyers.') AS prefix, value::jsonb AS settings
        FROM unicorn_memory.store
        WHERE key = 'sharing' AND prefix ~ '^classroom[.][0-9a-f-]{36}$'
          AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
    )
    SELECT prefix, content, updated_at, settings
    FROM profiles FULL JOIN sharing USING (prefix) ORDER BY prefix
"""


private_query = f"""
    WITH dashboard AS ({query}), facts AS (
        SELECT prefix, jsonb_object_agg(key, value::jsonb ->> 'content') AS facts
        FROM unicorn_memory.store
        WHERE prefix ~ '^buyers[.][0-9a-f-]{{36}}$'
          AND key IN ('vehicle_history','driving_use','lifestyle','purchase_intent',
                      'favorite_vehicle','why_it_matters','location_climate','ownership_priorities')
          AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
        GROUP BY prefix
    )
    , owners AS (
        SELECT DISTINCT 'buyers.' || (metadata ->> 'user_id') AS prefix
        FROM unicorn_memory.checkpoints
        WHERE (metadata ->> 'user_id') ~ '^[0-9a-f]{{8}}(-[0-9a-f]{{4}}){{3}}-[0-9a-f]{{12}}$'
    )
    SELECT prefix, content, updated_at, settings, facts.facts
    FROM dashboard FULL JOIN facts USING (prefix) FULL JOIN owners USING (prefix) ORDER BY prefix
"""


async def read_profiles(store, *, public):
    from psycopg.rows import tuple_row

    # The pinned 0.19.0 adapter exposes SQL connections through its Lakebase pool.
    async with store._lakebase.connection() as connection:
        async with connection.cursor(row_factory=tuple_row) as cursor:
            await cursor.execute(query if public else private_query)
            return await cursor.fetchall()


def build_view(records, sort):
    buyers = []
    distributions = {field: Counter() for field in PREFERENCE_FIELDS}
    for namespace, content, updated in records:
        stored = effective(json.loads(content))
        profile = {key: normalize(key, stored[key]) for key in FIELDS
                   if stored.get(key) is not None}
        result = assess(TARGET, profile)
        for field, counts in distributions.items():
            counts[profile.get(field, "Unknown")] += 1
        label = hashlib.sha256(namespace.encode()).hexdigest()[:10]
        buyers.append((label, profile, result, updated))

    return sort_buyers(buyers, sort), distributions


def sort_buyers(buyers, sort):
    def order(buyer):
        label, profile, result, _ = buyer[:4]
        if sort == "name":
            return label.casefold(), label
        known = result["total"]
        score = result["score"] if known else -1
        if sort == "coverage":
            return -known, -score, label
        if sort == "readiness":
            funded = result["financial"] in ("Cash covers asking price", "Illustrative payment within cap")
            short = result["financial"] in ("Cash shortfall", "Illustrative payment over cap") or result["budget"] == "Over cap"
            return (2 if short else 0 if funded else 1), -known, -score, label
        return -score, -known, label

    return sorted(buyers, key=order)


def dealer_results(visible, size):
    inventory = dealer_inventory(int(size))
    rows = []
    for label, profile, _, _, kind, *_ in visible:
        if kind == "name_only":
            continue
        buyer = escape(label) + (" · Fictional example" if kind == "demo" else "")
        if not any(key in profile for key in PREFERENCE_FIELDS):
            detail = "More vehicle preferences needed."
        else:
            car, result = rank_cars(profile, inventory)[0]
            if result["blocked"]:
                detail = "No listing meets the buyer’s known hard constraints."
            else:
                checks = ", ".join(escape(check["criterion"]) for check in result["checks"] if check["match"])
                detail = (f'<strong>{escape(car["name"])}</strong> · {car["id"]} · '
                          f'${car["price"]:,} · {car["miles"]:,} miles<br>'
                          f'{result["matches"]}/{result["total"]} known preferences match ({result["score"]}%)'
                          f' · {result["financial"]} · {result["action"]}')
                if checks:
                    detail += f"<br>Matches: {checks}"
        rows.append(f"<tr><td>{buyer}</td><td>{detail}</td></tr>")
    return "".join(rows) or '<tr><td colspan="2">No eligible profiles in this view.</td></tr>'


def render(records, sort, first_name="", public=False, lot="1"):
    saved = [(row[0], row[1], row[2]) for row in records if row[1] is not None]
    buyers, distributions = build_view(saved, sort)
    by_label = {row[0]: row for row in buyers}
    visible = []
    for namespace, content, updated, *extra in records:
        settings = (extra[0] if extra else None) or {}
        name = settings.get("name", "")
        label = hashlib.sha256(namespace.encode()).hexdigest()[:10]
        facts = extra[1] if not public and len(extra) > 1 and extra[1] else {}
        buyer_id = None if public else UUID(namespace.split(".", 1)[1])
        if public and not name:
            continue
        if content is None or (public and settings.get("share_profile") is not True):
            if name or facts or not public:
                visible.append((name or label, {}, assess(TARGET, {}), None,
                                "buyer" if facts or not name else "name_only", buyer_id, facts))
        else:
            _, profile, result, stamp = by_label[label]
            visible.append((name or label, profile, result, stamp, "buyer", buyer_id, facts, json.loads(content).get("_inferred", {})))
    if public:
        examples = [(name, PRESETS[preset][0]) for name, preset in
                    [("Alex", "Snow-country commuter"), ("Jordan", "City student")]]
        examples.append(("Riley", {"budget": 10000, "drive": "AWD", "payment": "finance",
                                    "down": 2000, "apr": 6, "months": 48, "monthly_cap": 200}))
        for name, profile in examples:
            visible.append((name, profile, assess(TARGET, profile), None, "demo", None, {}))
    rows = []
    visible = [row for row in sort_buyers(visible, sort)
               if row[0].casefold().startswith(first_name.strip().casefold())]
    for row in visible:
        label, profile, result, updated, kind, buyer_id, facts, *provenance = row
        inferred = provenance[0] if provenance else {}
        label = escape(label)
        manage = (f'<td><button type="button" data-delete="{buyer_id}" data-label="{label}">Delete</button></td>'
                  if buyer_id else "")
        if buyer_id and facts and not profile:
            manage = manage.replace("</td>", f'<button type="button" data-structure="{buyer_id}">Structure saved facts</button></td>')
        if kind == "name_only":
            rows.append(f"<tr><td>{label}</td><td colspan='6'>First name shared</td>{manage}</tr>")
            continue
        if kind == "demo":
            label += " · Fictional example"
        stamp = updated.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if updated else "—"
        score = "Unknown" if result["score"] is None else f'{result["score"]}%'
        budget = f'${profile["budget"]:,}' if "budget" in profile else "Unknown"
        details = "".join(f"<li>{escape(FIELDS[k][2])}: {escape(str(v))}{' (inferred)' if k in inferred else ''}</li>" for k, v in profile.items())
        details += "".join(f"<li>{escape(key.replace('_', ' ').capitalize())}: {escape(str(value))}</li>"
                           for key, value in sorted(facts.items()))
        rows.append(
            f'<tr><td><details><summary>{label}</summary><ul>{details or "<li>No confirmed fields</li>"}</ul></details></td>'
            f'<td>{score}{" · provisional" if inferred else ""}</td><td>{result["matches"]} matched · {result["total"]}/{len(PREFERENCE_FIELDS)} known</td>'
            f'<td>{budget}</td><td>{result["financial"]}</td><td>{result["action"]}</td>'
            f'<td>{stamp}</td>{manage}</tr>'
        )
    groups = []
    for field, counts in distributions.items():
        values = sorted(counts.items(), key=lambda pair: (-pair[1], str(pair[0])))
        groups.append(f"<li><strong>{escape(FIELDS[field][2])}</strong><br>" +
                      " · ".join(f"{escape(str(value))} ({count})" for value, count in values) + "</li>")
    options = "".join(f'<option value="{key}" {"selected" if key == sort else ""}>{text}</option>'
                      for key, text in [("fit", "Highest fit"), ("coverage", "Most known criteria"),
                                        ("readiness", "Financial readiness"), ("name", "First name A–Z")])
    lot_options = "".join(f'<option value="{n}" {"selected" if str(n) == lot else ""}>{n:,}</option>'
                          for n in (1, 100, 1000))
    inventory_section = ""
    if lot != "1":
        inventory_section = (f'<section><h2>Dealer lot · {int(lot):,} simulated cars</h2>'
                             '<p>Best candidate per buyer. Known hard constraints come first, then preference fit, then price. Buyers can match the same listing.</p>'
                             '<div class="tablebox"><table><thead><tr><th>Buyer</th><th>Best inventory match</th></tr></thead>'
                             f'<tbody>{dealer_results(visible, lot)}</tbody></table></div></section>')
    return template.substitute(lot_options=lot_options, inventory_section=inventory_section, vehicle=TARGET["name"], price=f'{TARGET["price"]:,}', miles=f'{TARGET["miles"]:,}',
                               total=len(buyers), matched=sum(r["total"] > 0 and r["matches"] == r["total"] for _, _, r, _ in buyers),
                               budgeted=sum("budget" in p for _, p, _, _ in buyers),
                               refreshed=datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                               manage_heading="" if public else "<th>Manage</th>",
                               manage_link='<a href="/manage-buyers">Manage buyers · delete a row</a>' if public else "",
                               first_name=escape(first_name, quote=True), options=options, rows="".join(rows) or '<tr><td colspan="7">No matching buyers.</td></tr>',
                               groups="".join(groups) if buyers else "<li>No preferences recorded.</li>")


async def dashboard_page(request, sort, first_name, *, public, lot):
    try:
        records = await read_profiles(request.app.state.agent.store, public=public)
        from starlette.concurrency import run_in_threadpool
        html = await run_in_threadpool(render, records, sort, first_name, public, lot)
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(503, "Buyer profiles could not be loaded. Refresh to retry.") from None


@router.get("/presenter", response_class=HTMLResponse, dependencies=[Depends(require_presenter)])
async def dashboard(request: Request, sort: Sort = "fit", first_name: str = "", lot: LotSize = "1"):
    return await dashboard_page(request, sort, first_name, public=False, lot=lot)


@router.get("/api/classroom", response_class=HTMLResponse)
async def classroom(request: Request, sort: Sort = "fit", first_name: str = "", lot: LotSize = "1"):
    return await dashboard_page(request, sort, first_name, public=True, lot=lot)

@router.delete("/presenter/buyers/{buyer_id}", dependencies=[Depends(require_presenter)])
async def delete_buyer(buyer_id: UUID, request: Request):
    user = str(buyer_id)
    with buyer_write(user):
        async with request.app.state.agent.store._lakebase.connection() as connection:
            async with connection.transaction():
                from psycopg.rows import tuple_row
                async with connection.cursor(row_factory=tuple_row) as cursor:
                    await cursor.execute(
                        "SELECT DISTINCT thread_id FROM unicorn_memory.checkpoints "
                        "WHERE metadata ->> 'user_id' = %s", (user,))
                    threads = [row[0] for row in await cursor.fetchall()]
                    for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
                        await cursor.execute(
                            f"DELETE FROM unicorn_memory.{table} WHERE thread_id = ANY(%s::text[])",
                            (threads,))
                    # The store_vectors foreign key cascades on deletion.
                    await cursor.execute(
                        "DELETE FROM unicorn_memory.store WHERE prefix IN (%s, %s)",
                        (f"buyers.{user}", f"classroom.{user}"))
    return {"deleted": True}

@router.get("/manage-buyers")
def manage_buyers():
    return RedirectResponse("/presenter", status_code=303)

@router.post("/presenter/buyers/{buyer_id}/structure", dependencies=[Depends(require_presenter)])
async def structure_saved_facts(buyer_id: UUID, request: Request):
    user = str(buyer_id)
    agent = request.app.state.agent
    with buyer_write(user):
        snapshot = await agent.snapshot(user)
        if not snapshot["facts"]:
            raise HTTPException(409, "No saved facts to structure.")
        await agent.capture(user, json.dumps(snapshot["facts"]), fill_missing=True)
    return {"updated": True}
