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

Sort = Literal["fit", "coverage", "readiness", "name", "credit"]

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse

from observations import Observation, save_observation, read_observations, history_table, extract_screenshot
from live_inventory import source_switch, read_feed, live_page
from sales import available_cars, sell_listing, sold_ids
from context_profile import effective
from engine import FIELDS, PREFERENCE_FIELDS, TARGET, assess, normalize, dealer_inventory, rank_cars, best_options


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
        SELECT prefix, value::jsonb ->> 'content' AS content, updated_at, created_at
        FROM unicorn_memory.store
        WHERE key = 'structured_profile' AND prefix ~ '^buyers[.][0-9a-f-]{36}$'
          AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
    ), sharing AS (
        SELECT replace(prefix,'classroom.','buyers.') AS prefix, value::jsonb AS settings, created_at
        FROM unicorn_memory.store
        WHERE key = 'sharing' AND prefix ~ '^classroom[.][0-9a-f-]{36}$'
          AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
    )
    SELECT prefix, content, updated_at, COALESCE(settings, '{}'::jsonb) || jsonb_build_object(
        'created_utc', to_char(LEAST(profiles.created_at, sharing.created_at) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')
    ) AS settings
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
    SELECT prefix, content, updated_at, settings, facts.facts, feedback.decisions
    FROM dashboard FULL JOIN facts USING (prefix) FULL JOIN owners USING (prefix)
    LEFT JOIN (
        SELECT prefix, value::jsonb AS decisions FROM unicorn_memory.store
        WHERE key = 'listing_feedback' AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
    ) feedback USING (prefix) ORDER BY prefix
"""


async def read_profiles(store, *, public):
    from psycopg.rows import tuple_row

    # The pinned 0.19.0 adapter exposes SQL connections through its Lakebase pool.
    async with store._lakebase.connection() as connection:
        async with connection.cursor(row_factory=tuple_row) as cursor:
            await cursor.execute(query if public else private_query)
            return await cursor.fetchall()


def build_view(records, sort, car=TARGET):
    buyers = []
    distributions = {field: Counter() for field in PREFERENCE_FIELDS}
    for namespace, content, updated in records:
        stored = effective(json.loads(content))
        profile = {key: normalize(key, stored[key]) for key in FIELDS
                   if stored.get(key) is not None}
        result = assess(car, profile)
        for field, counts in distributions.items():
            value = profile.get(field, "Unknown")
            counts.update(value if isinstance(value, list) else [value])
        label = hashlib.sha256(namespace.encode()).hexdigest()[:10]
        buyers.append((label, profile, result, updated))

    return sort_buyers(buyers, sort), distributions


def sort_buyers(buyers, sort):
    def order(buyer):
        label, profile, result, _ = buyer[:4]
        if sort == "credit":
            band = buyer[9] if len(buyer) > 9 else None
            return -int(band[:3]) if band else 0, label.casefold()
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


def dealer_results(visible, inventory):
    if not inventory:
        return '<tr><td colspan="2">This lot is sold out.</td></tr>'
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


def buyer_ranks(rows, value):
    """Competition ranks, with equal values sharing a rank and unknowns unranked."""
    values = [value(row) for row in rows]
    ranks = {}
    for index, key in enumerate(sorted(v for v in values if v is not None), 1):
        ranks.setdefault(key, index)
    return [ranks.get(key, "") for key in values]


def fit_meter(result, provisional=False):
    score = result["score"]
    if score is None:
        return '<span class="fit-score">Unknown fit</span>'
    qualifier = " · provisional" if provisional else ""
    return (f'<span class="fit-score"><b>{score}%</b>{qualifier}'
            f'<meter min="0" max="100" value="{score}" aria-label="Preference match">{score}%</meter>'
            f'<small>{result["matches"]} of {result["total"]} matched</small></span>')


def best_match_card(name, profile, sold=(), passed=()):
    eligible = any(key in profile for key in PREFERENCE_FIELDS)
    heading = f"<h2>{escape(name)}’s top vehicle match</h2>"
    if not eligible:
        return heading + "<p>Add a vehicle preference in chat to get a match.</p>"
    inventory = [car for car in available_cars(sold) if car["id"] not in passed]
    if not inventory and passed:
        return heading + "<p>You’ve reached the end of the available matches.</p>"
    if not inventory:
        return heading + "<p>All vehicles have been sold.</p>"
    car, result, value = best_options(profile, inventory)
    if result["blocked"]:
        return heading + f"<p>No listing among the {len(inventory)} meets your known hard constraints.</p>"
    photo = model_photos()[car["photo"]]
    reasons = " · ".join(escape(check["criterion"]) for check in result["checks"] if check["match"])
    pricing = (f'Among equal fits, closest to your &#36;{profile["budget"]:,} purchase cap.'
               if profile.get("budget") else "Lower price breaks equal fits.")
    if value:
        pricing += f' Same matched criteria for less: {escape(value["name"])} · &#36;{value["price"]:,}.'
    return (heading + f'<div class="listing-head" data-listing="{escape(car["id"])}"><figure>'
            f'<img alt="{escape(car["name"])} model photo" src="data:image/jpeg;base64,{photo["jpeg"]}">'
            f'<figcaption><a href="{escape(photo["source"])}">{escape(photo["author"])}</a> · '
            f'<a href="{escape(photo["url"] or photo["source"])}">{escape(photo["license"])}</a></figcaption></figure>'
            f'<div><h3>{escape(car["name"])}</h3><p>${car["price"]:,} · {car["miles"]:,} miles · {car["fuel"]}</p>'
            f'{fit_meter(result)}'
            f'<p>{reasons}</p><p>{result["action"]} · {result["financial"]}</p>'
            f'<small>Compared {len(inventory)} listings. {pricing}</small></div></div>')


def render(records, sort, first_name="", public=False, lot=300, vehicle=1, manage=False, deal=0, sold=(), style="", recommendation=""):
    lot = int(lot)
    vehicle = min(int(vehicle), lot)
    inventory = dealer_inventory(lot, deal)
    remaining = available_cars(sold, lot, deal)
    styles = {item["body"] for item in remaining}
    style = style if style in styles else ""
    filtered = [item for item in remaining if not style or item["body"] == style]
    car = inventory[vehicle - 1]
    if filtered and car not in filtered:
        car = min(filtered, key=lambda item: item["name"])
        vehicle = inventory.index(car) + 1
    sold_out = not remaining
    saved = [(row[0], row[1], row[2]) for row in records if row[1] is not None]
    buyers, _ = build_view(saved, sort, car)
    by_label = {row[0]: row for row in buyers}
    catalog = dealer_inventory()
    listings = {item["id"]:(i,item) for i,item in enumerate(catalog,1)}
    visible = []
    sale_options = []
    for namespace, content, updated, *extra in records:
        settings = (extra[0] if extra else None) or {}
        name = settings.get("name", "")
        label = hashlib.sha256(namespace.encode()).hexdigest()[:10]
        facts = extra[1] if not public and len(extra) > 1 and extra[1] else {}
        buyer_id = None if public and not manage else UUID(namespace.split(".", 1)[1])
        if (manage or not public) and len(extra) > 2 and extra[2]:
            interested = [listings[key][1]["name"] + " · " + key for key, feedback in extra[2].items()
                          if feedback.get("decision") == "interested" and key in listings]
            if interested and (not public or settings.get("share_profile") is True):
                facts = {**facts, "marked_interested": " · ".join(interested)}
        if public and not name:
            continue
        if buyer_id and (name or content is not None):
            sale_options.append(f'<option value="{buyer_id}">{escape(name or label)}</option>')
        if content is None or (public and settings.get("share_profile") is not True):
            if name or facts or not public:
                visible.append((name or label, {}, assess(car, {}), None,
                                "record_only" if facts or not name else "name_only", buyer_id, facts, {}, [], None, settings.get("created_utc")))
        else:
            raw = json.loads(content)
            if not public or manage:
                facts = {**facts, **raw.get("_context", {})}
                if raw.get("volunteered_context"):
                    facts["volunteered_context"] = " · ".join(raw["volunteered_context"])
            _, profile, result, stamp = by_label[label]
            visible.append((name or label, profile, result, stamp, "buyer", buyer_id, facts, raw.get("_inferred", {}), raw.get("purchases", []), raw.get("reported_credit_range"), settings.get("created_utc")))
    class_rows = [r for r in visible if r[4] != "demo" and r[2]["total"]]
    ranking = vehicle_ranking(class_rows)
    photo = model_photos()[car["photo"]]
    alternatives = [i for i, item in enumerate(inventory, 1) if item["id"] not in sold and item["photo"] != car["photo"]]
    if style:
        options = [i for i, item in enumerate(inventory, 1)
                   if i != vehicle and item["id"] not in sold and item["body"] == style]
        next_vehicle, next_deal = secrets.choice(options) if options else vehicle, deal
    elif alternatives:
        next_vehicle, next_deal = secrets.choice(alternatives), deal
    else:
        next_vehicle = 1
        choices = [i for i, item in enumerate(dealer_inventory()) if item["id"] not in sold and item != car]
        next_deal = secrets.choice(choices) if choices else deal
        if not choices:
            next_vehicle = vehicle
    shuffle = urlencode(dict(vehicle=next_vehicle, deal=next_deal, lot=lot, sort=sort, first_name=first_name, style=style, recommendation=recommendation))
    rows = []
    visible = [row for row in sort_buyers(visible, sort)
               if row[0].casefold().startswith(first_name.strip().casefold())]
    recommendations = {row[2]["action"] for row in visible if row[4] != "name_only"}
    if recommendation:
        recommendations.add(recommendation)
        visible = [row for row in visible if row[4] != "name_only" and row[2]["action"] == recommendation]
    recommendation_options = "".join(
        f'<option{" selected" if value == recommendation else ""}>{escape(value)}</option>'
        for value in sorted(recommendations)
    )
    saved_profiles = [row for row in visible if row[4] == "buyer"]
    exact = [row for row in visible if row[0].casefold() == first_name.strip().casefold()]
    personal_match = '<div id="my-match" aria-live="polite">'
    if len(exact) == 1 and exact[0][1]:
        personal_match += best_match_card(exact[0][0], exact[0][1], sold)
    personal_match += "</div>"
    fit_ranks = buyer_ranks(visible, lambda row: (-row[2]["score"], -row[2]["total"]) if row[2]["total"] else None)
    budget_ranks = buyer_ranks(visible, lambda row: -row[1]["budget"] if "budget" in row[1] and car["body"] in (row[1]["body"] if isinstance(row[1].get("body"), list) else [row[1].get("body")]) else None)
    for row, fit_rank, budget_rank in zip(visible, fit_ranks, budget_ranks):
        row_start = f'<tr data-fit="{fit_rank}" data-budget="{budget_rank}"><td><span class="rank"></span>'
        label, profile, result, updated, kind, buyer_id, facts, *provenance = row
        inferred = provenance[0] if provenance else {}
        label = escape(label)
        actions = ""
        if buyer_id:
            structure = (f'<button type="button" data-structure="{buyer_id}">Structure saved facts</button>'
                         if facts and not profile else "")
            actions = (f'<details class="buyer-actions"><summary>Manage buyer</summary>'
                       f'<a href="/presenter/buyers/{buyer_id}/history">Message history</a>{structure}'
                       f'<button type="button" data-delete="{buyer_id}" data-label="{label}">Delete buyer</button></details>')
        created = escape(provenance[3] or "—") if len(provenance) > 3 else "—"
        if kind == "name_only":
            rows.append(f"{row_start}<span class='buyer-name'>{label}</span>{actions}</td><td class='context' colspan='8'>First name shared · profile details unavailable here</td><td>{created}</td></tr>")
            continue
        if kind == "demo":
            label += " · Fictional example"
        credit = escape(provenance[2]) if len(provenance) > 2 and provenance[2] else "—"
        stamp = updated.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if updated else "—"
        meter = fit_meter(result, bool(inferred))
        budget = f'${profile["budget"]:,}' if "budget" in profile else "Unknown"
        details = "".join(f"<li>{escape(FIELDS[k][2])}: {escape(', '.join(v) if isinstance(v, list) else str(v))}{' (inferred)' if k in inferred else ''}</li>" for k, v in profile.items())
        details += "".join(f"<li>{escape(key.replace('_', ' ').capitalize())}: {escape(str(value))}</li>"
                           for key, value in sorted(facts.items()))
        context = []
        for key, pattern in (("drive","{}"), ("fuel","{}"), ("body","{}"), ("transmission","{}"), ("seats","{}+ seats"),
                             ("cargo","{} cargo"), ("budget","${:,} cap"), ("max_miles","≤ {:,} mi"),
                             ("min_mpg","{}+ MPG"), ("cash","${:,} cash"), ("payment","{}")):
            if key in profile:
                context.append(escape(pattern.format(", ".join(profile[key]) if isinstance(profile[key], list) else profile[key])))
        for purchase in (provenance[1] if len(provenance) > 1 else []):
            receipt = f'Purchased {escape(purchase["name"])} · {escape(purchase["id"])} · ${purchase["price"]:,}'
            context.append(receipt)
        summary = " · ".join(context) or "Expand for saved details"
        rows.append(
            f'{row_start}<details><summary class="buyer-name">{label}</summary><ul>{details or "<li>No confirmed fields</li>"}</ul></details>{actions}</td>'
            f'<td class="context">{summary}<span class="phone-fit">{meter}</span></td><td>{meter}</td><td>{result["total"]} of {len(PREFERENCE_FIELDS)} known</td>'
            f'<td>{budget}</td><td>{result["financial"]}</td><td>{result["action"]}</td>'
            f'<td>{stamp}</td><td>{credit}</td><td>{created}</td></tr>'
        )
    options = "".join(f'<option value="{key}" {"selected" if key == sort else ""}>{text}</option>'
                      for key, text in [("fit", "Highest fit"), ("coverage", "Most known criteria"),
                                        ("credit", "Highest self-reported credit range"), ("readiness", "Financial readiness"), ("name", "First name A–Z")])
    by_year = sorted(enumerate(inventory, 1), key=lambda entry: int(entry[1]["name"][:4]))
    groups = {}
    for i, item in by_year:
        if item["id"] in sold or (style and item["body"] != style):
            continue
        body = item.get("body") or "Other"
        groups.setdefault(body, []).append(
            f'<option value="{i}" {"selected" if i == vehicle else ""}>{escape(item["name"])} · {item["id"]}</option>')
    vehicle_options = "".join(
        f'<optgroup label="{escape(body.upper())}">{"".join(groups[body])}</optgroup>'
        for body in sorted(groups, key=str.casefold))
    lookup_options = "".join(f'<option value="{escape(item["name"], quote=True)} · {escape(key)}" data-index="{i}"></option>'
                             for key,(i,item) in listings.items() if key not in sold)
    chips = []
    for value in ["", *FIELDS["body"][1]]:
        if value and value not in styles:
            label = value if value == "SUV" else value.capitalize()
            chips.append(f'<span aria-disabled="true" title="No available vehicles of this type in this lot">{label}</span>')
            continue
        params = urlencode(dict(lot=lot, deal=deal, vehicle=vehicle, first_name=first_name, sort=sort, style=value, recommendation=recommendation))
        current = ' aria-current="true"' if value == style else ""
        chips.append(f'<a href="?{escape(params)}#inventory"{current}>{escape(value.capitalize() if value and value != "SUV" else value or "All types")}</a>')
    if sold_out:
        vehicle_options = '<option>This lot is sold out</option>'
    inventory_section = (f'<details class="more"><summary>Best car per buyer · {lot:,} simulated cars</summary>'
                         '<div class="tablebox"><table><thead><tr><th>Buyer</th><th>Best inventory match</th></tr></thead>'
                         f'<tbody>{dealer_results(visible, remaining)}</tbody></table></div></details>')
    sale_form = ""
    if sale_options and not sold_out:
        sale_form = (f'<form id="sale-form" data-listing="{car["id"]}" data-name="{escape(car["name"], quote=True)}" '
                     f'data-price="${car["price"]:,}"><label>Sell to buyer<select required name="buyer">'
                     '<option value="">Choose buyer</option>' + "".join(sale_options) +
                     '</select></label><button>Confirm sale…</button></form>')
    return template.substitute(lookup_options=lookup_options, recommendation_options=recommendation_options, recommendation=escape(recommendation, quote=True), chips="".join(chips), style=escape(style), body=escape(car["body"]), sale_form=sale_form, listing_status="Sold · This lot is sold out" if sold_out else "Simulated vehicle listing", deal=deal, shuffle=escape(shuffle),
                               photo=photo["jpeg"], photo_source=escape(photo["source"]),
                               photographer=escape(photo["author"]), license=escape(photo["license"]),
                               license_url=escape(photo["url"] or photo["source"]),
                               view_label="Classroom" if public else "Manage saved records", sort=escape(sort), lot=lot, selected=vehicle, vehicle_options=vehicle_options, ranking=ranking,
                               inventory_section=inventory_section, vehicle=escape(car["name"]), price=f'{car["price"]:,}', miles=f'{car["miles"]:,}',
                               specs=f'{car["drive"]} · {car["transmission"]} · {car["seats"]} seats · {car["fuel"]} · {car["mpg"]} {"MPGe" if car["fuel"] == "electric" else "MPG"}',
                               filter_status=(f'<p>Showing names starting with <strong>{escape(first_name)}</strong> · '
                                              f'<a href="?lot={lot}&amp;vehicle={vehicle}&amp;deal={deal}">Show all buyers</a></p>'
                                              if first_name.strip() else ""),
                               show_all=f'<a href="?lot={lot}&amp;vehicle={vehicle}&amp;deal={deal}">Show all buyers</a>' if first_name.strip() else "",
                               total=len(saved_profiles), matched=sum(result["total"] > 0 and result["matches"] == result["total"]
                                                                    for _, _, result, *_ in saved_profiles),
                               budgeted=sum("budget" in p for _, p, *_ in saved_profiles),
                               refreshed=datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                               records_link='<a href="/presenter/records">Manage all saved buyers</a>' if manage else "",
                               manage_link='<a href="/manage-buyers">Manage buyers · delete a row</a>' if public and not manage else ('<a href="/presenter/records">Manage all saved records</a>' if manage else ""),
                               first_name=escape(first_name, quote=True), options=options, rows="".join(rows) or '<tr><td colspan="8">No matching buyers.</td></tr>',
                               capacity=len(dealer_inventory()), personal_match=personal_match)


async def dashboard_page(request, sort, first_name, *, public, lot, vehicle, manage=False, deal=0):
    try:
        records = await read_profiles(request.app.state.agent.store, public=public and not manage)
        if request.query_params.get("source") == "cargurus":
            cars, status = await read_feed()
            groups = await read_observations(request.app.state.agent.store)
            observed = [events[0] for events in groups.values() if events[0]["status"] == "Listed"]
            if groups and not os.getenv("CARGURUS_FEED_URL"):
                status = "Manually observed asking prices. Check the source for current availability."
            html = live_page(template.template, request.query_params, records, cars + observed, status, public)
            tools = '<p><a href="/presenter/observations">Record a listing or import a screenshot</a></p>' if manage or not public else ''
            html = html.replace("</main>", tools + history_table(groups, manage or not public) + "</main>", 1)
            return HTMLResponse(html, headers={"Cache-Control":"no-store"})
        sold = await sold_ids(request.app.state.agent.store)
        from starlette.concurrency import run_in_threadpool
        html = await run_in_threadpool(render, records, sort, first_name, public, lot, vehicle, manage, deal, sold, request.query_params.get("style", ""), request.query_params.get("recommendation", "")[:80])
        html = html.replace("</header>", "</header>" + source_switch(request.query_params, False), 1)
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(503, "Buyer profiles could not be loaded. Refresh to retry.") from None


@router.get("/presenter/observations", dependencies=[Depends(require_presenter)])
async def observation_form(request: Request):
    groups = await read_observations(request.app.state.agent.store)
    data = json.dumps({key: events[0] for key, events in groups.items()}).replace("<", "\\u003c")
    page = Path(__file__).with_name("observations.html").read_text()
    return HTMLResponse(page.replace("RECORDS_JSON", data))

@router.post("/presenter/observations", dependencies=[Depends(require_presenter)])
async def record_observation(entry: Observation, request: Request):
    return await save_observation(request.app.state.agent.store, entry)

@router.post("/presenter/observations/preview", dependencies=[Depends(require_presenter)])
async def preview_observation(request: Request):
    return await extract_screenshot(request)


@router.get("/presenter", response_class=HTMLResponse, dependencies=[Depends(require_presenter)])
async def dashboard(request: Request, sort: Sort = "fit", first_name: str = "", lot: int = Query(300, ge=1, le=len(dealer_inventory())), vehicle: int = Query(1, ge=1, le=len(dealer_inventory())), deal: int = Query(0, ge=0, le=len(dealer_inventory())-1)):
    return await dashboard_page(request, sort, first_name, public=True, lot=lot, deal=deal, vehicle=vehicle, manage=True)


@router.get("/presenter/records", response_class=HTMLResponse, dependencies=[Depends(require_presenter)])
async def manage_records(request: Request, sort: Sort = "fit", first_name: str = "", lot: int = Query(300, ge=1, le=len(dealer_inventory())), vehicle: int = Query(1, ge=1, le=len(dealer_inventory())), deal: int = Query(0, ge=0, le=len(dealer_inventory())-1)):
    return await dashboard_page(request, sort, first_name, public=False, lot=lot, deal=deal, vehicle=vehicle)


@router.get("/api/classroom", response_class=HTMLResponse)
async def classroom(request: Request, sort: Sort = "fit", first_name: str = "", lot: int = Query(300, ge=1, le=len(dealer_inventory())), vehicle: int = Query(1, ge=1, le=len(dealer_inventory())), deal: int = Query(0, ge=0, le=len(dealer_inventory())-1)):
    return await dashboard_page(request, sort, first_name, public=True, lot=lot, deal=deal, vehicle=vehicle)

@router.get("/presenter/buyers/{buyer_id}/history", dependencies=[Depends(require_presenter)])
async def message_history(buyer_id: UUID, request: Request):
    from psycopg.rows import tuple_row


    agent = request.app.state.agent
    async with agent.store._lakebase.connection() as connection:
        async with connection.cursor(row_factory=tuple_row) as cursor:
            await cursor.execute(
                "SELECT thread_id FROM unicorn_memory.checkpoints WHERE metadata ->> 'user_id' = %s "
                "GROUP BY thread_id ORDER BY min(checkpoint_id)", (str(buyer_id),))
            threads = await cursor.fetchall()
    conversations = []
    for (thread,) in threads:
        state = await agent.graph.aget_state({"configurable": {"thread_id": thread}})
        turns = []
        for msg in state.values.get("messages", []):
            if msg.type not in ("human", "ai") or getattr(msg, "tool_calls", None):
                continue
            content = msg.content
            if isinstance(content, list):
                content = "\n".join(part if isinstance(part, str) else part["text"] for part in content
                                    if isinstance(part, str) or isinstance(part, dict) and part.get("type") == "text")
            if content:
                speaker = "Buyer" if msg.type == "human" else "Unicorn Car Finder"
                side = "buyer" if msg.type == "human" else "assistant"
                turns.append(f'<li class="{side}"><b>{speaker}</b><p>{escape(content)}</p></li>')
        if turns:
            conversations.append(f'<section><h2>Conversation {len(conversations) + 1}</h2><ol>{"".join(turns)}</ol></section>')
    body = "".join(conversations) or "<p>No saved messages yet.</p>"
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Message history · Unicorn Car Finder</title><style>
    *{box-sizing:border-box}body{margin:0;background:#f6f7f4;color:#17352e;font:16px/1.45 system-ui}
    main{max-width:48rem;margin:auto;padding:1.25rem}a{color:#17604e}h1{font-size:1.65rem}h2{text-align:center;color:#52645e;font-size:.9rem}
    ol{display:grid;gap:.85rem;padding:0;list-style:none}li{width:fit-content;max-width:86%;padding:.65rem 1rem;background:#e2e9e4;border-radius:1.15rem 1.15rem 1.15rem .25rem}
    li.buyer{justify-self:end;background:#165a4a;color:white;border-radius:1.15rem 1.15rem .25rem 1.15rem}li b{font-size:.78rem}li p{white-space:pre-wrap;overflow-wrap:anywhere;margin:.2rem 0}
    </style><main><a href="/presenter/records">← Saved buyers</a><h1>Message history</h1>"""
    return HTMLResponse(page + body + "</main></html>", headers={"Cache-Control":"no-store"})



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


@router.post("/presenter/buyers/{buyer_id}/sales/{listing}", dependencies=[Depends(require_presenter)])
async def record_sale(buyer_id: UUID, listing: str, request: Request):
    if request.headers.get("x-classroom-action") != "sale":
        raise HTTPException(400, "Submit the sale from the presenter dashboard.")
    with buyer_write(str(buyer_id)):
        return await sell_listing(request.app.state.agent.store, str(buyer_id), listing)
