"""Dashboard for a separately authorized CarGurus inventory export."""
import json
import os
from datetime import datetime, timezone, timedelta
from html import escape
from urllib.parse import urlencode, urlsplit

import httpx

from context_profile import effective
from engine import assess, FIELDS


def source_switch(params, live):
    items = []
    for active, label in ((False, "Synthetic dataset"), (True, "CarGurus listings")):
        query = dict(params)
        query.pop("source", None)
        if active:
            query["source"] = "cargurus"
        href = "?" + urlencode(query)
        current = ' aria-current="page"' if active == live else ''
        items.append(f'<a href="{escape(href)}"{current}>{label}</a>')
    return '<nav class="type-chips" aria-label="Inventory source">' + "".join(items) + '</nav>'


async def read_feed():
    url = os.getenv("CARGURUS_FEED_URL")
    if not url:
        return [], "A licensed CarGurus feed has not been connected."
    if urlsplit(url).scheme != "https":
        return [], "The CarGurus feed configuration needs attention."
    token = os.getenv("CARGURUS_FEED_TOKEN")
    headers = {"Authorization": "Bearer " + token} if token else {}
    try:
        async with httpx.AsyncClient(timeout=10) as client, client.stream("GET", url, headers=headers) as res:
            res.raise_for_status()
            data = bytearray()
            async for chunk in res.aiter_bytes():
                data.extend(chunk)
                if len(data) > 8_000_000:
                    raise ValueError("Feed size")
        feed = json.loads(data)
        stamp = datetime.fromisoformat(feed["updated_at"].replace("Z", "+00:00"))
        age = datetime.now(timezone.utc) - stamp
        if not timedelta(minutes=-5) <= age <= timedelta(hours=48):
            return [], "The feed is awaiting a current inventory update."
        cars = feed["listings"]
        if not isinstance(cars, list):
            raise ValueError("Expected listings")
        return cars, "Inventory updated " + stamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (httpx.HTTPError, TypeError, ValueError, KeyError, AttributeError):
        return [], "CarGurus inventory is temporarily unavailable."


def listing_row(car, profile):
    if not isinstance(car, dict) or not isinstance(car.get("name"), str):
        return None
    url = car.get("url")
    if not isinstance(url, str) or not url.startswith(("https://www.cargurus.com/", "https://cargurus.com/")):
        return None
    price = car.get("price")
    if type(price) is not int or price <= 0:
        return None
    # Unknown listing specifications cannot count as a confirmed match.
    usable = dict(profile)
    for field, key in (("drive","drive"), ("body","body"), ("fuel","fuel"), ("transmission","transmission"),
                       ("cargo","cargo"), ("seats","seats"), ("max_miles","miles"), ("min_mpg","mpg")):
        spec = car.get(key)
        valid = type(spec) is int and spec >= 0 if field in ("seats","max_miles","min_mpg") else spec in FIELDS[field][1]
        if not valid:
            usable.pop(field, None)
    result = assess(car, usable)
    if result["blocked"]:
        return None
    miles = car.get("miles")
    mileage = f"{miles:,}" if type(miles) is int and miles >= 0 else "Unknown"
    evidence = " · ".join(escape(c["criterion"]) for c in result["checks"] if c["match"])
    fit = f'{result["matches"]}/{result["total"]} verified criteria' if result["total"] else 'No comparable criteria'
    unknown = len(profile.keys() - usable.keys())
    if unknown:
        fit += f" · {unknown} unverified"
    observed = f'<br><small>Observed {escape(car["observed"])} · {escape(car["location"])}</small>' if "observed" in car and "status" in car and "location" in car else ""
    row = (f'<tr><td><a href="{escape(url)}" target="_blank" rel="noopener">{escape(car["name"])}</a>{observed}</td>'
           f'<td>${price:,}</td><td>{mileage}</td><td>{fit}<br>{evidence}</td></tr>')
    return (-result["matches"], result["total"]-result["matches"], -price if profile.get("budget") else price), row


def live_page(template, params, records, cars, status, public):
    name = params.get("first_name", "").strip()
    profiles = [effective(json.loads(content)) for _, content, _, settings, *_ in records
                if content and settings and name and settings.get("name","").casefold()==name.casefold()
                and (not public or settings.get("share_profile") is True)]
    profile = profiles[0] if len(profiles)==1 else {}
    rows = sorted(filter(None, (listing_row(car, profile) for car in cars)))
    header = template.split("<header>",1)[1].split("<form",1)[0].replace("$view_label","Live inventory")
    form = ('<form method="get"><input type="hidden" name="source" value="cargurus">'
            f'<label>Find by first name<input name="first_name" value="{escape(name)}"></label><button>Find matches</button></form>')
    note = f'Matching listings for {escape(name)}.' if profile else ('Choose a unique shared buyer profile to see personalized matches.' if name else '')
    table = ('<div class="tablebox"><table><thead><tr><th>Vehicle</th><th>Asking price</th><th>Miles</th><th>Buyer fit</th></tr></thead>'
             + '<tbody>' + ''.join(row for _,row in rows) + '</tbody></table></div>') if rows else ''
    if not rows and status.startswith("Inventory updated"):
        status += " · No eligible listings."
    return (template.split("<header>",1)[0] + "<header>" + header + form + "</header>" + source_switch(params, True)
            + '<h2>CarGurus listings</h2><p>' + escape(status) + '</p><p>' + note + '</p>' + table
            + """</main><script>document.querySelector('.brand-refresh').onclick=()=>location.reload();
            if(location.pathname==='/dashboard')document.querySelector('#home-link').href='/join';</script></body></html>""")
