"""Read-only classroom view of confirmed buyer profiles."""
import hashlib
import json
import os
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from string import Template
from uuid import UUID
from typing import Literal

Sort = Literal["fit", "coverage", "readiness", "name"]

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from engine import FIELDS, PREFERENCE_FIELDS, PRESETS, TARGET, assess, normalize


def require_presenter(request: Request):
    allowed = set(os.environ.get("UNICORN_PRESENTER_IDS", "").split())
    identities = request.headers.getlist("x-forwarded-user")
    if len(identities) != 1 or identities[0] not in allowed:
        raise HTTPException(403, "Presenter access required")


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
    SELECT prefix, content, updated_at, settings, facts.facts
    FROM dashboard FULL JOIN facts USING (prefix) ORDER BY prefix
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
        stored = json.loads(content)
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


def render(records, sort, first_name="", public=False):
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
            if name or facts:
                visible.append((name or label, {}, assess(TARGET, {}), None,
                                "buyer" if facts else "name_only", buyer_id, facts))
        else:
            _, profile, result, stamp = by_label[label]
            visible.append((name or label, profile, result, stamp, "buyer", buyer_id, facts))
    if public:
        examples = [(name, PRESETS[preset][0]) for name, preset in
                    [("Alex", "Snow-country commuter"), ("Jordan", "City student")]]
        examples.append(("Riley", {"budget": 10000, "drive": "AWD", "payment": "finance",
                                    "down": 2000, "apr": 6, "months": 48, "monthly_cap": 200}))
        for name, profile in examples:
            visible.append((name, profile, assess(TARGET, profile), None, "demo", None, {}))
    rows = []
    for row in sort_buyers(visible, sort):
        label, profile, result, updated, kind, buyer_id, facts = row
        if first_name and not label.casefold().startswith(first_name.strip().casefold()):
            continue
        label = escape(label)
        manage = (f'<td><button type="button" data-delete="{buyer_id}" data-label="{label}">Delete</button></td>'
                  if buyer_id else "")
        if kind == "name_only":
            rows.append(f"<tr><td>{label}</td><td colspan='6'>First name shared</td>{manage}</tr>")
            continue
        if kind == "demo":
            label += " · Fictional example"
        stamp = updated.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if updated else "—"
        score = "Unknown" if result["score"] is None else f'{result["score"]}%'
        budget = f'${profile["budget"]:,}' if "budget" in profile else "Unknown"
        details = "".join(f"<li>{escape(FIELDS[k][2])}: {escape(str(v))}</li>" for k, v in profile.items())
        details += "".join(f"<li>{escape(key.replace('_', ' ').capitalize())}: {escape(str(value))}</li>"
                           for key, value in sorted(facts.items()))
        rows.append(
            f'<tr><td><details><summary>{label}</summary><ul>{details or "<li>No confirmed fields</li>"}</ul></details></td>'
            f'<td>{score}</td><td>{result["matches"]} matched · {result["total"]}/{len(PREFERENCE_FIELDS)} known</td>'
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
    return template.substitute(vehicle=TARGET["name"], price=f'{TARGET["price"]:,}', miles=f'{TARGET["miles"]:,}',
                               total=len(buyers), matched=sum(r["total"] > 0 and r["matches"] == r["total"] for _, _, r, _ in buyers),
                               budgeted=sum("budget" in p for _, p, _, _ in buyers),
                               refreshed=datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                               manage_heading="" if public else "<th>Manage</th>",
                               manage_link='<a href="/manage-buyers">Manage buyers</a>' if public else "",
                               first_name=escape(first_name, quote=True), options=options, rows="".join(rows) or '<tr><td colspan="7">No matching buyers.</td></tr>',
                               groups="".join(groups) if buyers else "<li>No preferences recorded.</li>")


async def dashboard_page(request, sort, first_name, *, public):
    try:
        records = await read_profiles(request.app.state.agent.store, public=public)
        return HTMLResponse(render(records, sort, first_name, public), headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(503, "Buyer profiles could not be loaded. Refresh to retry.") from None


@router.get("/presenter", response_class=HTMLResponse, dependencies=[Depends(require_presenter)])
async def dashboard(request: Request, sort: Sort = "fit", first_name: str = ""):
    return await dashboard_page(request, sort, first_name, public=False)


@router.get("/api/classroom", response_class=HTMLResponse)
async def classroom(request: Request, sort: Sort = "fit", first_name: str = ""):
    return await dashboard_page(request, sort, first_name, public=True)

@router.delete("/presenter/buyers/{buyer_id}", dependencies=[Depends(require_presenter)])
async def delete_buyer(buyer_id: UUID, request: Request):
    # Both namespaces are removed in one SQL statement. Duplicate first names
    # never affect selection, and repeating a completed deletion is harmless.
    async with request.app.state.agent.store._lakebase.connection() as connection:
        await connection.execute(
            "DELETE FROM unicorn_memory.store WHERE prefix IN (%s, %s)",
            (f"buyers.{buyer_id}", f"classroom.{buyer_id}"),
        )
    return {"deleted": True}

@router.get("/manage-buyers")
def manage_buyers():
    return RedirectResponse("/presenter", status_code=303)
