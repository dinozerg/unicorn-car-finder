"""Read-only classroom view of confirmed buyer profiles."""
import hashlib
import json
import os
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from string import Template
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from engine import FIELDS, PREFERENCE_FIELDS, TARGET, assess, normalize


def require_presenter(request: Request):
    allowed = set(os.environ.get("UNICORN_PRESENTER_IDS", "").split())
    identities = request.headers.getlist("x-forwarded-user")
    if len(identities) != 1 or identities[0] not in allowed:
        raise HTTPException(403, "Presenter access required")


router = APIRouter()
template = Template(Path(__file__).with_name("presenter.html").read_text())
query = """
    SELECT prefix, value::jsonb ->> 'content', updated_at
    FROM unicorn_memory.store
    WHERE key = 'structured_profile'
      AND prefix ~ '^buyers[.][0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
      AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
    ORDER BY prefix
"""


async def read_profiles(store):
    from psycopg.rows import tuple_row

    # The pinned 0.19.0 adapter exposes SQL connections through its Lakebase pool.
    async with store._lakebase.connection() as connection:
        async with connection.cursor(row_factory=tuple_row) as cursor:
            await cursor.execute(query)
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

    def order(buyer):
        label, profile, result, _ = buyer
        known = result["total"]
        score = result["score"] if known else -1
        if sort == "coverage":
            return -known, -score, label
        if sort == "readiness":
            funded = result["financial"] in ("Cash covers asking price", "Illustrative payment within cap")
            short = result["financial"] in ("Cash shortfall", "Illustrative payment over cap") or result["budget"] == "Over cap"
            return (2 if short else 0 if funded else 1), -known, -score, label
        return -score, -known, label

    return sorted(buyers, key=order), distributions


def render(records, sort):
    buyers, distributions = build_view(records, sort)
    rows = []
    for label, profile, result, updated in buyers:
        score = "Unknown" if result["score"] is None else f'{result["score"]}%'
        budget = f'${profile["budget"]:,}' if "budget" in profile else "Unknown"
        details = "".join(f"<li>{escape(FIELDS[k][2])}: {escape(str(v))}</li>" for k, v in profile.items())
        rows.append(
            f'<tr><td><details><summary>{label}</summary><ul>{details or "<li>No confirmed fields</li>"}</ul></details></td>'
            f'<td>{score}</td><td>{result["matches"]} matched · {result["total"]}/{len(PREFERENCE_FIELDS)} known</td>'
            f'<td>{budget}</td><td>{result["financial"]}</td><td>{result["action"]}</td>'
            f'<td>{updated.astimezone(timezone.utc):%Y-%m-%d %H:%M:%S}</td></tr>'
        )
    groups = []
    for field, counts in distributions.items():
        values = sorted(counts.items(), key=lambda pair: (-pair[1], str(pair[0])))
        groups.append(f"<li><strong>{escape(FIELDS[field][2])}</strong><br>" +
                      " · ".join(f"{escape(str(value))} ({count})" for value, count in values) + "</li>")
    options = "".join(f'<option value="{key}" {"selected" if key == sort else ""}>{text}</option>'
                      for key, text in [("fit", "Highest fit"), ("coverage", "Most known criteria"),
                                        ("readiness", "Financial readiness")])
    return template.substitute(vehicle=TARGET["name"], price=f'{TARGET["price"]:,}', miles=f'{TARGET["miles"]:,}',
                               total=len(buyers), matched=sum(r["total"] > 0 and r["matches"] == r["total"] for _, _, r, _ in buyers),
                               budgeted=sum("budget" in p for _, p, _, _ in buyers),
                               refreshed=datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                               options=options, rows="".join(rows) or '<tr><td colspan="7">No saved buyer profiles yet.</td></tr>',
                               groups="".join(groups) if buyers else "<li>No preferences recorded.</li>")


@router.get("/presenter", response_class=HTMLResponse, dependencies=[Depends(require_presenter)])
@router.get("/api/classroom", response_class=HTMLResponse)
async def dashboard(request: Request, sort: Literal["fit", "coverage", "readiness"] = "fit"):
    try:
        records = await read_profiles(request.app.state.agent.store)
        return HTMLResponse(render(records, sort), headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(503, "Buyer profiles could not be loaded. Refresh to retry.") from None
