import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "native"), str(root / "gateway")]
os.environ.setdefault("UNICORN_APP_URL", "https://unicorn-test.aws.databricksapps.com")
import gateway
import presenter
import server

NOW = datetime.now(timezone.utc)
NAMES = [f"buyers.00000000-0000-4000-8000-{i:012}" for i in range(4)]
RECORDS = [
    (NAMES[0], json.dumps({"drive": "AWD", "seats": 4, "budget": 12000, "cash": 11000, "payment": "cash"}), NOW),
    (NAMES[1], '{"drive":"AWD","note":"private text"}', NOW),
    (NAMES[2], '{"body":"sedan","budget":8000}', NOW),
    (NAMES[3], '{}', NOW),
]


class PresenterTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(presenter, "sold_ids", AsyncMock(return_value=set()))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_sales_inventory_and_permissions(self):
        records = [(*RECORDS[0], {"name":"Sam","share_profile":True})]
        public = presenter.render(records, "fit", public=True)
        self.assertNotIn('<form id="sale-form"', public)
        admin = presenter.render(records, "fit", public=True, manage=True, lot=1)
        self.assertIn('data-listing="LOT-0001"', admin)
        empty = presenter.render(records, "fit", public=True, manage=True, lot=1, sold={"LOT-0001"})
        self.assertIn("This lot is sold out", empty)
        self.assertNotIn('<form id="sale-form"', empty)
        page = presenter.render(records, "fit", manage=True, lot=1000, sold={"LOT-0001"})
        self.assertIn('<optgroup label="SUV">', page)
        self.assertIn('LOT-1000</option>', page)
        self.assertNotIn('LOT-0001</option>', page)
        endpoint = "/presenter/buyers/" + NAMES[0].split(".")[1] + "/sales/LOT-0001"
        self.assertEqual(TestClient(server.app).post(endpoint, json={}).status_code, 403)

    def test_sorting_and_counts(self):
        buyers, counts = presenter.build_view(RECORDS, "fit")
        self.assertEqual([row[2]["score"] for row in buyers], [100, 100, 0, None])
        self.assertEqual([row[2]["total"] for row in buyers], [2, 1, 1, 0])
        self.assertEqual(counts["drive"], {"AWD": 2, "Unknown": 2})
        self.assertEqual(presenter.build_view(RECORDS, "coverage")[0][0][1]["seats"], 4)
        readiness, _ = presenter.build_view(RECORDS, "readiness")
        self.assertEqual(readiness[0][2]["financial"], "Cash covers asking price")
        self.assertEqual(readiness[-1][2]["budget"], "Over cap")

    def test_refresh_only_reads_store(self):
        client = TestClient(server.app)
        reader = AsyncMock(side_effect=[RECORDS, []])
        agent = SimpleNamespace(store=object())  # No model, graph or snapshot API.
        with patch.dict(os.environ, {"UNICORN_PRESENTER_IDS": "demo-presenter"}), \
             patch.object(server.app.state, "agent", agent, create=True), \
             patch.object(presenter, "read_profiles", reader):
            headers = {"X-Forwarded-User": "demo-presenter"}
            page = client.get("/presenter/records", headers=headers)
            self.assertEqual(page.status_code, 200)
            self.assertEqual(page.headers["cache-control"], "no-store")
            for fragment in ["<b>4</b>", "<b>2</b>", "$12,000", "2 of 8 known", "Shortlist / verify", "Clarify context"]:
                self.assertIn(fragment, page.text)
            for private in [*NAMES, "private text"]:
                self.assertNotIn(private, page.text)
            refreshed = client.get("/api/classroom?sort=coverage")
            self.assertNotIn("Fictional example", refreshed.text)
            self.assertEqual(reader.await_count, 2)

    def test_access_and_gateway_isolation(self):
        client = TestClient(server.app)
        with patch.dict(os.environ, {"UNICORN_PRESENTER_IDS": "presenter"}), \
             patch.object(presenter, "read_profiles", new_callable=AsyncMock) as reader:
            for headers in [{}, {"X-Forwarded-User": "student"}, {"X-Forwarded-User": "gateway"}]:
                self.assertEqual(client.get("/presenter", headers=headers).status_code, 403)
            with patch.dict(os.environ, {"UNICORN_PRESENTER_IDS": ""}):
                self.assertEqual(client.get("/presenter", headers={"X-Forwarded-User":"presenter"}).status_code, 403)
            reader.assert_not_awaited()
        public = TestClient(gateway.app)
        with patch.object(gateway, "auth_headers") as auth:
            for path in ["/presenter", "/api/presenter"]:
                self.assertEqual(public.get(path, headers={"X-Forwarded-User":"presenter"}).status_code, 404)
            sign_in = public.get("/presenter-sign-in", follow_redirects=False)
            self.assertEqual(sign_in.status_code, 303)
            self.assertEqual(sign_in.headers["location"], "/dashboard")
            self.assertNotIn("set-cookie", sign_in.headers)
            auth.assert_not_called()

    def test_public_dashboard(self):
        public = TestClient(gateway.app)
        upstream = AsyncMock()
        upstream.get.return_value = httpx.Response(200, text="<h1>Vehicle Dashboard</h1>",
                                                   headers={"content-type": "text/html"})
        with patch.object(gateway, "auth_headers", return_value={"Authorization": "Bearer service"}), \
             patch.object(gateway.httpx, "AsyncClient") as factory:
            factory.return_value.__aenter__.return_value = upstream
            page = public.get("/dashboard?sort=coverage")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Vehicle Dashboard", page.text)
            upstream.get.assert_awaited_once_with(gateway.APP_URL + "/api/classroom",
                                                  params={"sort": "coverage", "first_name": "", "lot": 300, "vehicle": 1, "deal": 0},
                                                  headers={"Authorization": "Bearer service"})
            upstream.get.return_value = httpx.Response(302)
            self.assertEqual(public.get("/dashboard").status_code, 503)
            self.assertEqual(public.get("/dashboard?sort=other").status_code, 422)

    def test_public_sharing_and_first_name_search(self):
        untouched, name_only, opted_in, _ = RECORDS
        records = [(*untouched, None), (*name_only, {"name":"Zoe", "share_profile":False}),
                   (*opted_in, {"name":"Anne-Marie", "share_profile":True})]
        public = presenter.render(records, "name", public=True)
        self.assertNotIn(presenter.hashlib.sha256(untouched[0].encode()).hexdigest()[:10], public)
        self.assertIn("<b>1</b>Buyers with saved profiles", public)
        self.assertIn("<b>1</b>Buyers with a budget", public)
        for prefix in ("Zoe", "missing"):
            page = presenter.render(records, "fit", prefix, public=True)
            for label in ("Buyers with saved profiles", "Buyers with a budget", "Buyers matching all known preferences"):
                self.assertIn("<b>0</b>" + label, page)
        self.assertIn("First name shared", public)
        self.assertLess(public.index(">Anne-Marie<"), public.index(">Zoe<"))
        filtered = presenter.render(records, "name", "aNn", public=True)
        self.assertIn("Anne-Marie", filtered)
        self.assertIn("$8,000", filtered)
        self.assertNotIn("Zoe", filtered)
        self.assertNotIn("Fictional example</summary>", filtered)
        self.assertIn("No matching buyers", presenter.render(records, "fit", "missing", public=True))
        self.assertIn("Anne-Marie", presenter.render(records, "name", "ann", public=False))

    def test_presenter_actions_and_private_facts(self):
        buyer_id = NAMES[0].split(".")[1]
        record = (NAMES[0], None, None, {"name":"Demo"}, {"lifestyle":"Weekends hiking"})
        private = presenter.render([record], "name")
        self.assertIn(f'data-delete="{buyer_id}"', private)
        self.assertIn("Weekends hiking", private)
        public = presenter.render([record], "name", public=True)
        self.assertNotIn(buyer_id, public)
        self.assertNotIn("Weekends hiking", public)
        self.assertNotIn('data-delete="', public)

        client = TestClient(server.app)
        from unittest.mock import MagicMock
        connection = MagicMock()
        db = connection.__aenter__.return_value
        db.transaction = MagicMock()
        db.cursor = MagicMock()
        cursor = db.cursor.return_value.__aenter__.return_value
        cursor.fetchall.return_value = [("old-thread",), ("new-thread",)]
        pool = SimpleNamespace(connection=lambda: connection)
        store = SimpleNamespace(_lakebase=pool)
        path = "/presenter/buyers/" + buyer_id
        with patch.dict(os.environ, {"UNICORN_PRESENTER_IDS":"instructor"}), \
             patch.object(server.app.state, "agent", SimpleNamespace(store=store), create=True):
            self.assertEqual(client.delete(path).status_code, 403)
            self.assertEqual(client.delete(path, headers={"X-Forwarded-User":"gateway"}).status_code, 403)
            self.assertEqual(client.delete(path, headers={"X-Forwarded-User":"instructor"}).status_code, 200)
            calls = cursor.execute.await_args_list
            self.assertEqual(calls[0].args[1], (buyer_id,))
            for call, table in zip(calls[1:4], ("checkpoint_writes", "checkpoint_blobs", "checkpoints")):
                self.assertIn("unicorn_memory." + table + " WHERE thread_id", call.args[0])
                self.assertEqual(call.args[1], (["old-thread", "new-thread"],))
            self.assertEqual(calls[-1].args[1], (NAMES[0], "classroom." + buyer_id))
            self.assertEqual(TestClient(gateway.app).delete(path).status_code, 404)

    def test_dealer_lot(self):
        small = presenter.dealer_inventory(5)
        large = presenter.dealer_inventory(100)
        self.assertEqual(small, large[:5])
        self.assertEqual(len({car["id"] for car in large}), 100)
        page = presenter.render(RECORDS, "fit", public=True, lot="100")
        self.assertIn("100 simulated cars", page)
        self.assertIn("LOT-", page)
        self.assertNotIn("Fictional example", page)
        self.assertNotIn(NAMES[0], page)
        blocked = presenter.dealer_results([("Test", {"budget":1, "drive":"AWD"}, {}, None, "buyer")], large)
        self.assertIn("No listing meets", blocked)

    def test_demo_lot_has_distinct_years_and_models(self):
        photos = presenter.model_photos()
        for deal in (0, 17, 802, 999):
            cars = presenter.dealer_inventory(300, deal)
            self.assertEqual(len({car["name"] for car in cars}), 300)
            self.assertEqual(cars[:100], presenter.dealer_inventory(100, deal))
            self.assertTrue(all(car["photo"] in photos for car in cars))
        self.assertEqual({car["body"] for car in cars}, set(presenter.FIELDS["body"][1]))
        default = presenter.dealer_inventory(300)
        self.assertEqual(default[0]["name"], "2014 Subaru Outback")
        self.assertEqual(sum("Lamborghini" in car["name"] for car in default), 1)

    def test_selected_vehicle_matches_whole_class(self):
        import json
        records = [(NAMES[i], json.dumps({"drive": drive}), None, {"name": name, "share_profile": True})
                   for i, (drive, name) in enumerate([("AWD", "Sam"), ("RWD", "Lee")])]
        for vehicle, winner in [(1, "Sam"), (3, "Lee")]:
            page = presenter.render(records, "name", "Sam", public=True, lot=5, vehicle=vehicle)
            self.assertIn(f"#1 {winner}", page)
            self.assertLess(page.index('class="roster"'), page.index('id="inventory"'))
        self.assertEqual(presenter.dealer_inventory(5), presenter.dealer_inventory(100)[:5])
        self.assertIn("2014 Subaru Outback", presenter.render([], "fit", lot=1, vehicle=999))
        public = TestClient(gateway.app)
        for query in ["lot=0", "lot=1002", "vehicle=1002", "vehicle=-1"]:
            self.assertEqual(public.get("/dashboard?" + query).status_code, 422)

    def test_dashboard_rosters_are_identical(self):
        import re
        records = [(*row, {"name":name,"share_profile":shared}) for row,name,shared in
                   zip(RECORDS, ["Frank","Barbie","","Sam"], [False,True,False,True])]
        client = TestClient(server.app)
        with patch.object(server.app.state, "agent", SimpleNamespace(store=object()), create=True), patch.dict(os.environ, {"UNICORN_PRESENTER_IDS":"demo"}), patch.object(
                presenter, "read_profiles", AsyncMock(return_value=records)):
            public = client.get("/api/classroom").text
            admin = client.get("/presenter", headers={"X-Forwarded-User":"demo"}).text
            self.assertIn("data-delete=", admin)
            self.assertIn('Message history', admin)
            self.assertNotIn('Message history', public)
            self.assertIn('Manage all saved buyers', admin)
            admin = re.sub(r'<details class="buyer-actions">.*?</details>', '', admin)
            for pattern in [r'<tbody>.*?</tbody>', r'<ol class="ranking">.*?</ol>']:
                self.assertEqual(re.findall(pattern, public), re.findall(pattern, admin))

    def test_budget_rank_only_for_selected_body(self):
        import re
        records = [(user, json.dumps(profile), NOW, {"name":name, "share_profile":True})
                   for user, (name, profile) in zip(NAMES, [
                       ("A", {"budget":80000, "body":"SUV"}), ("B", {"budget":20000, "body":["sedan","SUV"]}),
                       ("C", {"budget":30000, "body":"sedan"}), ("D", {"budget":40000})])]
        page = presenter.render(records, "name", public=True, vehicle=2)
        self.assertIn('class="body-pill">sedan', page)
        self.assertIn("Highest budget for sedan", page)
        self.assertEqual(re.findall(r'<tr data-fit="[^"]*" data-budget="([^"]*)"', page), ["", "2", "1", ""])

    def test_mobile_and_dashboard_body_styles(self):
        import re
        from engine import FIELDS
        styles = FIELDS["body"][1]
        mobile = (root / "gateway" / "mobile.html").read_text().split('<fieldset id="styles">')[1].split('</fieldset>')[0]
        self.assertEqual(re.findall(r'aria-pressed="false" value="([^"]+)"', mobile), styles)
        for size in (1, 100):
            page = presenter.render([], "fit", lot=size, style="truck")
            chips = page.split('aria-label="Filter vehicles by body style">')[1].split('</nav>')[0]
            self.assertEqual([x.lower() for x in re.findall(r'>([^<>]+)</(?:a|span)>', chips)], ["all types", *[v.lower() for v in styles]])
            if size == 100:
                self.assertIn('class="body-pill">truck', page)
                self.assertNotIn('aria-disabled', chips)
            else:
                self.assertIn('in this lot">Truck</span>', chips)

    def test_rank_all_buyers(self):
        values = [50, None, 100, 50, 0]
        self.assertEqual(presenter.buyer_ranks(values, lambda n: -n if n is not None else None),
                         [2, "", 1, 2, 4])

    def test_personal_and_selected_vehicle_fit(self):
        inventory = presenter.dealer_inventory()
        self.assertEqual(len({row["id"] for row in inventory}), 1001)
        card = presenter.best_match_card("Demo", {"fuel":"electric", "seats":7, "budget":55000})
        self.assertIn("Kia EV9", card)
        self.assertIn('value="100" aria-label="Preference match"', card)
        self.assertIn("No listing", presenter.best_match_card("Demo", {"seats":15,"budget":100}))
        records = [(NAMES[0], '{"drive":"RWD"}', None, {"name":"Demo","share_profile":True})]
        for vehicle, count in [(1,0),(3,1)]:
            page = presenter.render(records, "fit", public=True, vehicle=vehicle)
            self.assertIn(f"<b>{count}</b>Buyers matching all known preferences for the {inventory[vehicle-1]['name']}", page)

    def test_read_failure_has_no_sensitive_detail(self):
        with patch.dict(os.environ, {"UNICORN_PRESENTER_IDS": "presenter"}), \
             patch.object(server.app.state, "agent", SimpleNamespace(store=object()), create=True), \
             patch.object(presenter, "read_profiles", AsyncMock(side_effect=RuntimeError("private database details"))):
            response = TestClient(server.app).get("/presenter", headers={"X-Forwarded-User": "presenter"})
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private database details", response.text)
