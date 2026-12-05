from datetime import timedelta
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import commerce
import defense
import engine
import orders
import store
from test_campaign_api import request


class ShopSelectionApiTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(store, "DB_PATH", Path(folder) / "selection.sqlite3"))
        self.identities = {role: "discord:" + (str(i) * 18)
                           for i, role in enumerate(("RT", "RC", "KT", "KC", "GM", "OWNER"), 1)}
        self.enterContext(patch.dict(os.environ, {
            "RIM_DISCORD_OWNER_ID": self.identities["OWNER"][8:],
            "RIM_DISCORD_CAMPAIGN_ADMIN_IDS": self.identities["GM"][8:],
            "RIM_DISCORD_CIS_COMMANDER_IDS": self.identities["KC"][8:],
            "RIM_DISCORD_REPUBLIC_COMMANDER_IDS": ""}))
        def verified(session):
            who = session["name"]
            return {**dict(session), "discordAuthenticated": True,
                    "eligible": {"repMember": who in (self.identities["RC"], self.identities["RT"]),
                                 "republic": who == self.identities["RC"],
                                 "cis": who in (self.identities["KT"], self.identities["KC"])}}
        self.enterContext(patch("discord_auth.verify", side_effect=verified))
        store.schema()
        with store.db() as conn:
            store.create_campaign(conn, "second", "Ещё одна кампания")
            for name in self.identities.values():
                conn.execute("INSERT INTO account VALUES (?, ?, ?)", (name, b"", b""))
                for campaign in (store.DEFAULT, "second"):
                    conn.execute("INSERT INTO membership VALUES (?, ?, ?)", (campaign, name, "player"))

    def login(self, role):
        with store.db() as conn:
            name = self.identities[role]
            token = store.issue_session(conn, name, "unit-test", int(time.time()))
            return {"token": token, "csrf": store.identity(conn, token)["csrf"]}

    def test_shops_return_role_catalogues_and_named_recipients(self):
        expected = {
            "RT": set(), "RC": {"republic_commander"}, "KT": {"cis_common"},
            "KC": {"cis_commander", "cis_common"},
            "GM": {"republic_commander", "cis_commander", "cis_common"},
            "OWNER": {"republic_commander", "cis_commander", "cis_common"}}
        self.assertNotIn("commerce", request("/api/state")[1]["state"])
        for role, shops in expected.items():
            with self.subTest(role=role):
                status, snapshot = request("/api/state", **self.login(role))
                self.assertEqual(status, 200)
                model = snapshot["state"]["commerce"]
                self.assertEqual({s["id"] for s in model["shops"]}, shops)
                for shop in model["shops"]:
                    self.assertTrue(shop["catalog"])
                    self.assertTrue(all(i["category"] and i["id"] and i["title"] for i in shop["catalog"]))
                if role == "KT":
                    common, = model["shops"]
                    self.assertEqual({i["id"] for i in common["catalog"]}, commerce.FIELD_CONSUMABLES)
                    self.assertFalse(common["canPurchase"])
                if role in {"RC", "KC"}:
                    side = "republic" if role == "RC" else "cis"
                    actual = {r["id"] for r in model["recipients"] if r["kind"] == "planet" and r["name"]}
                    visible = {p["id"] for p in snapshot["state"]["planets"] if p["owner"] == side}
                    self.assertEqual(actual, visible)

    def test_selected_world_survives_save_sign_in_and_campaign_switch(self):
        auth = self.login("RC")
        _, original = request("/api/state", **auth)
        shop, = original["state"]["commerce"]["shops"]
        world = next(p for p in original["state"]["planets"] if p["id"] == "orto-plutonia")
        sku = "defense_" + str(world["defense"] + 1)
        self.assertTrue(any(i["id"] == sku for i in shop["catalog"]))
        body = {"version": original["version"], "request_id": "saved-world", "action": {
            "type": "commerce_plan", "side": "republic", "items": [{"sku": sku, "target": world["id"]}]}}
        status, calculated = request("/api/preview", body=body, **auth)
        self.assertEqual(status, 200)
        self.assertEqual(calculated["state"]["commerce"]["plans"][0]["items"][0]["planet"], world["id"])
        self.assertFalse(request("/api/state", **auth)[1]["state"]["commerce"]["plans"])
        status, response = request("/api/action", body=body, **auth)
        self.assertEqual(status, 200)
        expected, = response["state"]["commerce"]["plans"]
        self.assertEqual(expected["items"][0]["recipient"], world["id"])
        self.assertEqual(expected["items"][0]["target"], world["id"])
        self.assertEqual(expected["total"], 8)
        self.assertIsNone(expected["day"])
        self.assertEqual(response["state"]["treasury"]["republic"], 50)
        self.assertEqual(response["state"]["commerce"]["orders"], [])
        self.assertEqual(request("/api/logout", body={}, **auth)[0], 200)
        auth = self.login("RC")
        self.assertFalse(request("/api/state", "campaign=second", **auth)[1]["state"]["commerce"]["plans"])
        after, = request("/api/state", **auth)[1]["state"]["commerce"]["plans"]
        self.assertEqual(after, expected)
        self.assertFalse(request("/api/state", **self.login("KC"))[1]["state"]["commerce"]["plans"])

    def test_closed_or_archived_campaign_rejects_draft_writes(self):
        auth = self.login("RC")
        with store.db() as conn:
            row = store.campaign_row(conn, store.DEFAULT)
            state, office = json.loads(row["game"]), json.loads(row["office"])
            for archived, ended in ((True, False), (False, True)):
                with self.subTest(archived=archived):
                    office["archived"], state["ended"] = archived, ended
                    conn.execute("UPDATE campaign SET game=?,office=? WHERE id=?",
                                 (store.pack(state), store.pack(office), store.DEFAULT))
                    status, _ = request("/api/action", body={"action": {
                        "type": "commerce_plan", "side": "republic",
                        "items": [{"sku": "defense_3", "target": "orto-plutonia"}]},
                        "version": row["version"], "request_id": "closed"}, **auth)
                    self.assertEqual(status, 409 if archived else 422)
                    self.assertEqual(store.campaign_row(conn, store.DEFAULT)["game"], store.pack(state))


class PublishedWorldSelectionTests(unittest.TestCase):
    def test_a_proposed_start_date_allows_drafts_but_a_poll_requires_activation(self):
        import cadence
        now = orders.clock()
        rights = {"repMember": True, "republic": True}
        action = {"type": "commerce_plan", "side": "republic",
                  "items": [{"sku": "defense_3", "target": "orto-plutonia"}]}
        for anchor in (None, now + timedelta(hours=12), now - timedelta(hours=12)):
            with self.subTest(anchor=anchor):
                state = engine.initial_state()
                if anchor:
                    cadence.configure(state, {"anchor": anchor.isoformat(), "reason": "Тест"}, now)
                commerce.apply(state, action, "player", "discord:fixture", rights, now)
                saved, = state["commerce"]["plans"]
                self.assertIsNone(saved["day"])
                before = store.pack(state)
                with self.assertRaisesRegex(ValueError, "старта"):
                    commerce.apply(state, {**action, "pollEndsAt": (now + timedelta(hours=1)).isoformat()},
                                   "player", "discord:fixture", rights, now)
                self.assertEqual(store.pack(state), before)

    def test_existing_published_map_objects_remain_targets_until_the_observation_expires(self):
        now = orders.clock()
        state = engine.initial_state()
        record = defense.observe(state, "ukio", "republic", "Проверенный материал", now)
        # An existing observation can carry the published map but lack the
        # newer machine-readable version of the same object readings.
        record.pop("controlSnapshot")
        rights = {"repMember": True, "republic": True}
        def targets(at):
            return commerce.project(state, "player", "discord:fixture", rights, at)
        before = json.dumps(record, sort_keys=True)
        for key in ("groupTargets", "sabotageTargets"):
            target, = targets(now)[key]["republic"]
            self.assertEqual(target["planet"], "ukio")
            self.assertEqual(target["stages"][0], {"index": 0, "name": record["map"]["objects"][0]["name"]})
            self.assertEqual(targets(now + timedelta(hours=72))[key]["republic"], [])
        self.assertEqual(json.dumps(record, sort_keys=True), before)
        self.assertEqual(commerce._sabotage_target(state, {"target": "ukio", "stage": 0}, "republic", now), "ukio")
        next(p for p in state["planets"] if p["id"] == "ukio")["stages"][0]["working"] = False
        with self.assertRaises(ValueError):
            commerce._sabotage_target(state, {"target": "ukio", "stage": 0}, "republic", now)
        record["publications"][0]["scope"] = "staff"
        self.assertEqual(targets(now)["groupTargets"]["republic"], [])
        self.assertEqual(targets(now)["sabotageTargets"]["republic"], [])
