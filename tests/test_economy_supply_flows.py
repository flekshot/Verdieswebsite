from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import unittest

import cadence
import commerce
import engine
import governance
import industry
import installations
import logistics
import strategy


class EconomySupplyFlows(unittest.TestCase):
    start = datetime(2026, 12, 5, 9, tzinfo=timezone.utc)
    rc = {"side": "republic", "repMember": True, "repCommander": True}
    kc = {"side": "cis", "cisMember": True, "cisCommander": True}
    kt = {"side": "cis", "cisMember": True}

    def setUp(self):
        self.game = engine.initial_state()
        cadence.configure(self.game, {"anchor": self.start.isoformat(), "reason": "Тестовый календарь"}, self.start)
        cadence.commit(self.game, {"kind": "activate", "index": 0, "at": self.start.isoformat()})

    def commerce(self, action, at, rights=None):
        return commerce.apply(self.game, action, "member" if rights else "owner",
                              "fixture:commander" if rights else "fixture:staff", rights or {}, at)

    def route(self, side, source, destination):
        self.commerce({"type": "commerce_config", "kind": "route", "record": {
            "id": "test-route", "side": side, "source": source, "destination": destination,
            "path": [source, destination], "available": True, "durationHours": 2,
            "transport": "fixture-freighter", "title": "Тестовый маршрут"}}, self.start)

    def approve(self, plan, rights):
        end = self.start + timedelta(minutes=15)
        self.commerce({"type": "commerce_plan", **plan, "pollEndsAt": end.isoformat()}, self.start, rights)
        purchase = self.game["commerce"]["plans"][-1]["id"]
        ballot = self.game["commerce"]["polls"][-1]["id"]
        self.commerce({"type": "commerce_vote", "id": ballot, "plan": purchase}, self.start, rights)
        commerce.apply(
            self.game, {"type": "commerce_close", "id": ballot}, "owner", "fixture:staff",
            {"voters": {"fixture:commander": {"role": "member", "rights": rights}}}, end)
        self.commerce({"type": "commerce_confirm", "id": purchase}, end)
        self.assertEqual(self.game["commerce"]["plans"][-1]["status"], "confirmed")
        return end

    def test_budget_vote_order_arrival_and_field_use(self):
        self.check_field_purchase("fixture-cis-group", "ammo")

    def test_droid_can_receive_its_own_field_repair_kit(self):
        self.commerce({"type": "commerce_config", "kind": "asset", "record": {
            "id": "fixture-droid", "title": "Повреждённый дроид", "kind": "droid", "side": "cis",
            "location": "geonosis", "alive": True, "damaged": True, "recipient": "fixture-cis-group"}}, self.start)
        self.check_field_purchase("fixture-droid", "droid_repair")

    def check_field_purchase(self, recipient, sku):
        group = "fixture-cis-group"
        strategy.ensure(self.game)["groups"].append({"id": group, "title": "Тестовая полевая группа", "side": "cis",
                                                "planet": "geonosis", "status": "active"})
        self.route("cis", "hypori", "geonosis")
        self.commerce({"type": "commerce_config", "kind": "template", "record": {
            "id": "field-template", "side": "cis", "sku": sku, "approved": True, "powerDelta": 0,
            "composition": {}}}, self.start)
        start_balance = self.game["treasury"]["cis"]
        approved = self.approve({"side": "cis", "items": [], "budget": {"amount": 6, "startsAt": self.start.isoformat(),
            "endsAt": (self.start + timedelta(days=1)).isoformat(), "categories": ["consumable"],
            "recipients": [recipient]}}, self.kc)
        budget_id = self.game["commerce"]["budgets"][0]["id"]
        self.assertEqual(self.game["treasury"]["cis"], start_balance)
        close = approved + timedelta(minutes=15)
        ask = {"type": "advisory_open", "id": "field-choice", "options": [sku, "energy"],
               "budget": budget_id, "recipient": recipient, "endsAt": close.isoformat()}
        governance.apply(self.game, ask, "member", "fixture:kc", self.kc, approved)
        governance.apply(self.game, {"type": "advisory_vote", "id": "field-choice", "sku": sku},
                         "member", "fixture:kt", self.kt, approved)
        self.assertEqual(self.game["treasury"]["cis"], start_balance)
        self.assertEqual(self.game["commerce"]["orders"], [])
        buy = {"type": "advisory_execute", "id": "field-choice", "sku": sku,
               "operation": group, "maxPrice": 2}
        if sku == "droid_repair":
            buy["asset"] = recipient
            self.commerce({"type": "commerce_config", "kind": "asset", "record": {
                "id": "other-droid", "kind": "droid", "side": "cis", "location": "geonosis",
                "alive": True, "damaged": True, "recipient": group}}, close)
            with self.assertRaisesRegex(ValueError, "чужой объект"):
                governance.apply(self.game, {**buy, "asset": "other-droid"}, "member", "fixture:kc", self.kc, close)
            self.assertEqual(self.game["treasury"]["cis"], start_balance)
        with self.assertRaises(ValueError):
            governance.apply(self.game, buy, "member", "fixture:kt", self.kt, close)
        governance.apply(self.game, buy, "member", "fixture:kc", self.kc, close)
        self.game = json.loads(json.dumps(self.game))
        governance.apply(self.game, buy, "member", "fixture:kc", self.kc, close)
        order, = self.game["commerce"]["orders"]
        order_id = order["id"]
        self.assertEqual((order["status"], self.game["treasury"]["cis"]), ("paid", start_balance - 2))
        self.assertEqual(self.game["commerce"]["budgets"][0]["remaining"], 4)
        for kind in ("prepare", "dispatch"):
            self.commerce({"type": "commerce_" + kind, "id": order_id, "reason": "Тестовая поставка"}, close)
        with self.assertRaises(ValueError):
            self.commerce({"type": "commerce_arrive", "id": order_id}, close)
        arrival = close + timedelta(hours=2)
        if sku == "droid_repair":
            wrong_world = deepcopy(self.game)
            wrong_world["commerce"]["assets"][recipient]["location"] = "hypori"
            with self.assertRaisesRegex(ValueError, "другом месте"):
                commerce.apply(wrong_world, {"type": "commerce_arrive", "id": order_id}, "owner", "fixture:staff", {}, arrival)
            self.assertNotIn("arrivedAt", wrong_world["commerce"]["orders"][0])
        self.commerce({"type": "commerce_arrive", "id": order_id}, arrival)
        use = {"type": "commerce_use", "id": order_id, "operation": group, "reason": "Расход боекомплекта подтверждён"}
        self.commerce(use, arrival, self.kc)
        self.assertEqual(self.game["commerce"]["orders"][0]["status"], "completed")
        self.assertEqual(len(self.game["commerce"]["fulfillments"]), 1)
        self.assertEqual(self.game["treasury"]["cis"], start_balance - 2)

    def test_scheduled_cargo_is_delivered_or_lost_once_across_reload(self):
        wave = logistics.plan_wave(self.game, "republic", self.start + timedelta(hours=12), self.start)
        data = self.game["logistics"]
        voyages = [data["voyages"][key] for key in wave["voyages"]]
        self.assertEqual({v["target"] for v in voyages}, {"ord-cestus", "orto-plutonia"})
        ship_a, ship_b = sorted(voyages, key=lambda v: v["target"])
        dest_before = {v["target"]: logistics.stock(self.game, v["target"])["free"] for v in voyages}
        self.assertTrue(all(v["loaded"] == v["delivered"] == 0 for v in voyages))
        depart = max(logistics.clock(v["departAt"]) for v in voyages)
        logistics.settle(self.game, depart)
        self.assertEqual(data["ships"][ship_b["ship"]]["cargo"], ship_b["amount"])
        damage = {"type": "logistics_damage", "ship": ship_b["ship"], "amount": 20, "eventId": "test-one-loss",
                  "reason": "Подтверждённая потеря тестового транспорта"}
        logistics.apply(self.game, damage, "owner", "fixture:staff", {}, depart)
        self.game = json.loads(json.dumps(self.game))
        logistics.apply(self.game, damage, "owner", "fixture:staff", {}, depart)
        end = self.start + timedelta(hours=20)
        logistics.settle(self.game, end)
        data = self.game["logistics"]
        survived = data["voyages"][ship_a["id"]]
        lost = data["voyages"][ship_b["id"]]
        self.assertEqual(survived["delivered"], survived["amount"])
        self.assertEqual(lost["delivered"], 0)
        self.assertEqual(logistics.stock(self.game, survived["target"])["free"], dest_before[survived["target"]] + survived["amount"])
        self.assertEqual(logistics.stock(self.game, lost["target"])["free"], dest_before[lost["target"]])
        self.assertEqual(data["ships"][ship_b["ship"]]["cargo"], 0)
        self.assertFalse(logistics.stock(self.game, lost["target"])["incoming"])
        before = deepcopy(data)
        logistics.settle(self.game, end)
        self.assertEqual(data, before)

    def test_economic_project_needs_delivered_material_and_completed_work(self):
        self.route("republic", "abafar", "orto-plutonia")
        installations.apply(self.game, {"type": "installations_configure", "kind": "crew",
            "reason": "Тестовое назначение существующих строителей", "record": {
                "id": "fixture-builders", "kind": "builders", "side": "republic", "location": "orto-plutonia",
                "physicalIds": ["fixture-builder-1"], "available": True}}, "owner", "fixture:staff", {}, self.start)
        start_income = industry.income_addition(self.game, "orto-plutonia")
        start_balance = self.game["treasury"]["republic"]
        paid = self.approve({"side": "republic", "items": [{"sku": "economy_e1", "planet": "orto-plutonia"}]}, self.rc)
        order, = self.game["commerce"]["orders"]
        self.assertEqual(self.game["treasury"]["republic"], start_balance - 12)
        self.assertEqual(industry.income_addition(self.game, "orto-plutonia"), start_income)
        ident = order["id"]
        prepare = {"type": "commerce_prepare", "id": ident, "reason": "Комплект для E1"}
        with self.assertRaises(ValueError):
            self.commerce(prepare, paid)
        prepare["physicalIds"] = {part["id"]: ["fixture-economic-module"] for part in order["components"]}
        self.commerce(prepare, paid)
        self.commerce({"type": "commerce_dispatch", "id": ident}, paid)
        arrival = paid + timedelta(hours=2)
        engine.settle(self.game, arrival)
        self.commerce({"type": "commerce_arrive", "id": ident}, arrival)
        self.assertEqual(industry.income_addition(self.game, "orto-plutonia"), start_income)
        engine.settle(self.game, arrival + timedelta(hours=24))
        self.game = json.loads(json.dumps(self.game))
        finish = arrival + timedelta(hours=48)
        engine.settle(self.game, finish)
        self.assertEqual(self.game["industry"]["jobs"][ident]["status"], "completed")
        self.assertEqual(industry.income_addition(self.game, "orto-plutonia"), start_income + 1)
        module = industry.economy(self.game, "orto-plutonia")["modules"]["E1"]
        self.assertEqual(len(module["workHistory"]), 1)
        engine.settle(self.game, finish)
        self.assertEqual(len(module["workHistory"]), 1)
        self.assertEqual([row["amount"] for row in self.game["ledger"] if row.get("ref") == ident], [-12])
