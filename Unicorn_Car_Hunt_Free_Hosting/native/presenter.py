"""Read-only classroom view of confirmed buyer profiles."""
import hashlib
import json
import os
import secrets
from functools import lru_cache
from urllib.parse import urlencode
from contextlib import contextmanager
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from string import Template
from uuid import UUID
from typing import Literal

Sort = Literal["fit", "coverage", "readiness", "name"]

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse

from context_profile import effective
from engine import FIELDS, PREFERENCE_FIELDS, TARGET, assess, normalize, dealer_inventory, rank_cars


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


def dealer_results(visible, size, deal=0):
    inventory = dealer_inventory(int(size), deal)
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


def match_order(row):
    result = row[2]
    return result["blocked"], -result["score"], -result["total"]


def vehicle_ranking(rows):
    if not rows:
        return "<p>No classroom buyers have shared vehicle preferences yet.</p>"
    ranked = sorted(rows, key=lambda row: (match_order(row), row[0].casefold()))
    items = []
    previous = None
    for index, row in enumerate(ranked, 1):
        label, _, result = row[:3]
        key = match_order(row)
        if key != previous:
            rank = index
        previous = key
        criteria = " · ".join(f'{escape(check["criterion"])} {"✓" if check["match"] else "✕"}'
                              for check in result["checks"])
        items.append(f'<li><b>#{rank} {escape(label)}</b><span>{result["score"]}% fit · '
                     f'{result["matches"]}/{result["total"]} matched</span>'
                     f'<progress value="{result["score"]}" max="100"></progress>'
                     f'<small>{criteria} · {result["budget"]} · {result["financial"]} · {result["action"]}</small></li>')
    return '<ol class="ranking">' + "".join(items) + "</ol>"


@lru_cache(maxsize=1)
def model_photos():
    return json.loads(Path(__file__).with_name("dealer_photos.json").read_text())


def comparison_tabs(visible, car):
    def leaders(rows, key):
        if not rows:
            return []
        best = min(map(key, rows))
        return sorted((row for row in rows if key(row) == best), key=lambda row: row[0].casefold())

    matches = leaders([row for row in visible if row[2]["total"]], match_order)
    budgets = leaders([row for row in visible if "budget" in row[1]], lambda row: -row[1]["budget"])
    baseline = [("", {}, assess(car, {}))]
    tabs = []
    panels = []
    for index, (title, winners, empty) in enumerate([
        ("No context", baseline, ""),
        ("Highest match", matches, "No buyer has shared vehicle preferences yet."),
        ("Highest budget", budgets, "No buyer has shared a purchase budget yet."),
    ]):
        selected = index == 0
        tabs.append(f'<button type="button" role="tab" id="tab-{index}" aria-controls="panel-{index}" '
                    f'aria-selected="{str(selected).lower()}" tabindex="{0 if selected else -1}">{title}</button>')
        cards = []
        for row in winners:
            name, profile, result = row[:3]
            inferred = row[7] if len(row) > 7 else {}
            fit = "Unknown" if result["score"] is None else f'{result["score"]}%'
            budget = f'${profile["budget"]:,}' if "budget" in profile else "Unknown"
            heading = f'<h3>{escape(name)}</h3>' if index else ""
            decision = result["action"] if index else "Insufficient context"
            context = " · ".join(escape(f'{FIELDS[k][2]}: {v}') + (' (inferred)' if k in inferred else '')
                                 for k, v in profile.items())
            cards.append(f'{heading}<p>{context or "I am looking for a car."}</p><div class="compare-metrics">'
                         f'<div>Personal fit<strong>{fit}</strong></div><div>Purchase budget<strong>{budget}</strong></div></div>'
                         f'<p>{result["matches"]} matched · {result["total"]}/{len(PREFERENCE_FIELDS)} known preferences</p>'
                         f'<div class="decision"><small>Decision</small><strong>{escape(decision)}</strong></div>')
        tie = f'<p>{len(winners)} buyers tied</p>' if len(winners) > 1 else ""
        panels.append(f'<div class="compare-panel" id="panel-{index}" role="tabpanel" '
                      f'aria-labelledby="tab-{index}" tabindex="0" {"" if selected else "hidden"}>'
                      + tie + ("".join(cards) or f"<p>{empty}</p>") + '</div>')
    return '<div role="tablist" aria-label="Compare buyer context">' + "".join(tabs) + '</div>' + "".join(panels)


def render(records, sort, first_name="", public=False, lot=5, vehicle=1, manage=False, deal=0):
    saved = [(row[0], row[1], row[2]) for row in records if row[1] is not None]
    buyers, distributions = build_view(saved, sort)
    by_label = {row[0]: row for row in buyers}
    visible = []
    for namespace, content, updated, *extra in records:
        settings = (extra[0] if extra else None) or {}
        name = settings.get("name", "")
        label = hashlib.sha256(namespace.encode()).hexdigest()[:10]
        facts = extra[1] if not public and len(extra) > 1 and extra[1] else {}
        buyer_id = None if public and not manage else UUID(namespace.split(".", 1)[1])
        if public and not name:
            continue
        if content is None or (public and settings.get("share_profile") is not True):
            if name or facts or not public:
                visible.append((name or label, {}, assess(TARGET, {}), None,
                                "buyer" if facts or not name else "name_only", buyer_id, facts))
        else:
            _, profile, result, stamp = by_label[label]
            visible.append((name or label, profile, result, stamp, "buyer", buyer_id, facts, json.loads(content).get("_inferred", {})))
    lot = int(lot)
    vehicle = min(int(vehicle), lot)
    inventory = dealer_inventory(lot, deal)
    car = inventory[vehicle - 1]
    visible = [(label, profile, assess(car, profile), *rest)
               for label, profile, _, *rest in visible]
    class_rows = [r for r in visible if r[4] != "demo" and r[2]["total"]]
    ranking = vehicle_ranking(class_rows)
    tabs = comparison_tabs(visible, car)
    photo = model_photos()[car["photo"]]
    alternatives = [i for i, item in enumerate(inventory, 1) if item["photo"] != car["photo"]]
    if alternatives:
        next_vehicle, next_deal = secrets.choice(alternatives), deal
    else:
        next_vehicle = 1
        next_deal = secrets.choice([i for i, item in enumerate(dealer_inventory(100))
                                    if item["photo"] != car["photo"]])
    shuffle = urlencode(dict(vehicle=next_vehicle, deal=next_deal, lot=lot, sort=sort, first_name=first_name))
    rows = []
    visible = [row for row in sort_buyers(visible, sort)
               if row[0].casefold().startswith(first_name.strip().casefold())]
    for row in visible:
        label, profile, result, updated, kind, buyer_id, facts, *provenance = row
        inferred = provenance[0] if provenance else {}
        label = escape(label)
        actions = (f'<td><button type="button" data-delete="{buyer_id}" data-label="{label}">Delete</button></td>'
                  if buyer_id else "")
        if buyer_id and facts and not profile:
            actions = actions.replace("</td>", f'<button type="button" data-structure="{buyer_id}">Structure saved facts</button></td>')
        if kind == "name_only":
            rows.append(f"<tr><td>{label}</td><td class='context' colspan='7'>First name shared · profile details unavailable here</td>{actions}</tr>")
            continue
        if kind == "demo":
            label += " · Fictional example"
        stamp = updated.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if updated else "—"
        score = "Unknown" if result["score"] is None else f'{result["score"]}%'
        budget = f'${profile["budget"]:,}' if "budget" in profile else "Unknown"
        details = "".join(f"<li>{escape(FIELDS[k][2])}: {escape(str(v))}{' (inferred)' if k in inferred else ''}</li>" for k, v in profile.items())
        details += "".join(f"<li>{escape(key.replace('_', ' ').capitalize())}: {escape(str(value))}</li>"
                           for key, value in sorted(facts.items()))
        context = []
        for key, pattern in (("drive","{}"), ("body","{}"), ("transmission","{}"), ("seats","{}+ seats"),
                             ("cargo","{} cargo"), ("budget","${:,} cap"), ("max_miles","≤ {:,} mi"),
                             ("min_mpg","{}+ MPG"), ("cash","${:,} cash"), ("payment","{}")):
            if key in profile:
                context.append(escape(pattern.format(profile[key])))
        summary = " · ".join(context) or "Expand for saved details"
        rows.append(
            f'<tr><td><details><summary>{label}</summary><ul>{details or "<li>No confirmed fields</li>"}</ul></details></td>'
            f'<td class="context">{summary}<small class="phone-fit">{score} fit · {result["matches"]}/{result["total"]} matched</small></td><td>{score}{" · provisional" if inferred else ""}</td><td>{result["matches"]} matched · {result["total"]}/{len(PREFERENCE_FIELDS)} known</td>'
            f'<td>{budget}</td><td>{result["financial"]}</td><td>{result["action"]}</td>'
            f'<td>{stamp}</td>{actions}</tr>'
        )
    groups = []
    for field, counts in distributions.items():
        values = sorted(counts.items(), key=lambda pair: (-pair[1], str(pair[0])))
        groups.append(f"<li><strong>{escape(FIELDS[field][2])}</strong><br>" +
                      " · ".join(f"{escape(str(value))} ({count})" for value, count in values) + "</li>")
    options = "".join(f'<option value="{key}" {"selected" if key == sort else ""}>{text}</option>'
                      for key, text in [("fit", "Highest fit"), ("coverage", "Most known criteria"),
                                        ("readiness", "Financial readiness"), ("name", "First name A–Z")])
    by_year = sorted(enumerate(inventory, 1), key=lambda entry: int(entry[1]["name"][:4]))
    vehicle_options = "".join(
        f'<option value="{i}" {"selected" if i == vehicle else ""}>{escape(item["name"])} · {item["id"]}</option>'
        for i, item in by_year)
    inventory_section = (f'<details class="more"><summary>Best car per buyer · {lot:,} simulated cars</summary>'
                         '<div class="tablebox"><table><thead><tr><th>Buyer</th><th>Best inventory match</th></tr></thead>'
                         f'<tbody>{dealer_results(visible, lot, deal)}</tbody></table></div></details>')
    return template.substitute(tabs=tabs, deal=deal, shuffle=escape(shuffle),
                               photo=photo["jpeg"], photo_source=escape(photo["source"]),
                               photographer=escape(photo["author"]), license=escape(photo["license"]),
                               license_url=escape(photo["url"] or photo["source"]),
                               view_label="Classroom" if public else "Manage saved records", sort=escape(sort), lot=lot, selected=vehicle, vehicle_options=vehicle_options, ranking=ranking,
                               inventory_section=inventory_section, vehicle=escape(car["name"]), price=f'{car["price"]:,}', miles=f'{car["miles"]:,}',
                               specs=f'{car["drive"]} · {car["transmission"]} · {car["seats"]} seats · {car["mpg"]} MPG',
                               filter_status=(f'<p>Showing names starting with <strong>{escape(first_name)}</strong> · '
                                              f'<a href="?lot={lot}&amp;vehicle={vehicle}&amp;deal={deal}">Show all buyers</a></p>'
                                              if first_name.strip() else ""),
                               show_all=f'<a href="?lot={lot}&amp;vehicle={vehicle}&amp;deal={deal}">Show all buyers</a>' if first_name.strip() else "",
                               total=len(buyers), matched=sum(r["total"] > 0 and r["matches"] == r["total"] for _, _, r, _ in buyers),
                               budgeted=sum("budget" in p for _, p, _, _ in buyers),
                               refreshed=datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                               manage_heading="" if public and not manage else "<th>Manage</th>",
                               manage_link='<a href="/manage-buyers">Manage buyers · delete a row</a>' if public and not manage else ('<a href="/presenter/records">Manage all saved records</a>' if manage else ""),
                               first_name=escape(first_name, quote=True), options=options, rows="".join(rows) or '<tr><td colspan="8">No matching buyers.</td></tr>',
                               groups="".join(groups) if buyers else "<li>No preferences recorded.</li>")


async def dashboard_page(request, sort, first_name, *, public, lot, vehicle, manage=False, deal=0):
    try:
        records = await read_profiles(request.app.state.agent.store, public=public)
        from starlette.concurrency import run_in_threadpool
        html = await run_in_threadpool(render, records, sort, first_name, public, lot, vehicle, manage, deal)
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(503, "Buyer profiles could not be loaded. Refresh to retry.") from None


@router.get("/presenter", response_class=HTMLResponse, dependencies=[Depends(require_presenter)])
async def dashboard(request: Request, sort: Sort = "fit", first_name: str = "", lot: int = Query(5, ge=1, le=100), vehicle: int = Query(1, ge=1, le=100), deal: int = Query(0, ge=0, le=99)):
    return await dashboard_page(request, sort, first_name, public=True, lot=lot, deal=deal, vehicle=vehicle, manage=True)


@router.get("/presenter/records", response_class=HTMLResponse, dependencies=[Depends(require_presenter)])
async def manage_records(request: Request, sort: Sort = "fit", first_name: str = "", lot: int = Query(5, ge=1, le=100), vehicle: int = Query(1, ge=1, le=100), deal: int = Query(0, ge=0, le=99)):
    return await dashboard_page(request, sort, first_name, public=False, lot=lot, deal=deal, vehicle=vehicle)


@router.get("/api/classroom", response_class=HTMLResponse)
async def classroom(request: Request, sort: Sort = "fit", first_name: str = "", lot: int = Query(5, ge=1, le=100), vehicle: int = Query(1, ge=1, le=100), deal: int = Query(0, ge=0, le=99)):
    return await dashboard_page(request, sort, first_name, public=True, lot=lot, deal=deal, vehicle=vehicle)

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
