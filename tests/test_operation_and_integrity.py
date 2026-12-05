import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import engine
import integrity
import orders
import store


class CampaignResultTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(store, "DB_PATH", Path(temp) / "campaign.sqlite3"))
        store.schema()
        self.conn = self.enterContext(store.db())
        self.session = {"name": "gm-fixture", "csrf": "local"}
        self.conn.execute("INSERT INTO account VALUES (?, ?, ?)", ("gm-fixture", b"", b""))
        self.conn.execute("INSERT INTO membership VALUES (?, ?, ?)", (store.DEFAULT, "gm-fixture", "gm"))

    def row(self):
        return store.campaign_row(self.conn, store.DEFAULT)

    def saved(self):
        return json.loads(self.row()["game"])

    def command(self, command, **fields):
        body = {"version": self.row()["version"], "request_id": uuid4().hex,
                "action": {"type": command, **fields}}
        store.command(self.conn, store.DEFAULT, self.session, body)
        return body

    def test_ukio_sortie_records_actual_result_and_single_charge(self):
        self.command("cadence_configure", anchor=orders.clock().isoformat(), reason="Тестовый старт")
        self.command("feature_transit", planet="mandalore", side="republic", enabled=True,
                     reason="Подтверждённый проход в тестовом сценарии")
        self.command("create_operation", kind="recon", planet="ukio", group="g1", army="5",
                     title="Разведка Укио", primaryGoal="Обследовать район", extraGoal="")
        op_id = self.saved()["operations"][0]["id"]
        self.command("publish_operation", id=op_id)
        self.assertEqual(self.saved()["treasury"]["republic"], 50)
        self.command("start_operation", id=op_id)
        report = "Группа обследовала район и вернулась."
        finish = self.command("finish_operation", id=op_id, outcome="success", report=report,
                              achieved=True, additionalAchieved=True)
        store.command(self.conn, store.DEFAULT, self.session, finish)
        saved = self.saved()
        self.assertEqual(saved["treasury"]["republic"], 45)
        self.assertEqual(saved["rotation"]["flights"], 1)
        self.assertEqual(saved["operations"][0]["additionalAchieved"], False)
        side = engine.public_state(saved, "player", "discord:fixture",
                                   {"repMember": True, "side": "republic"})
        op, = side["operations"]
        self.assertEqual((op["status"], op["cost"], op["report"]), ("done", 5, report))
        self.assertFalse(op["additionalAchieved"])
        self.assertEqual(op["finished"], saved["operations"][0]["finished"])
        event, = [row for row in side["history"] if row["kind"] == "result" and row["operationId"] == op_id]
        self.assertEqual((event["report"], event["cost"], event["outcome"]), (report, 5, "success"))
        expense, = [row for row in side["ledger"] if row.get("operationId") == op_id]
        self.assertEqual((expense["amount"], expense["balance"]), (-5, 45))
        opponent = engine.public_state(saved, "player", "discord:fixture-cis", {"cisMember": True})
        self.assertNotIn(report, json.dumps(opponent, ensure_ascii=False))

    def test_recon_does_not_inherit_defense_template_or_implicit_optional_goal(self):
        state = self.saved()
        template = next(item for item in state["catalog"] if item["kind"] == "defense")
        args = {"planet": "ukio", "group": template["group"], "army": "5",
                "template": template["id"], "title": "Проверить наблюдение"}
        with self.assertRaises(ValueError):
            engine.create_operation(state, {**args, "kind": "recon"})
        engine.create_operation(state, args)
        op = state["operations"][0]
        self.assertEqual(op["extraGoal"], "")
        self.assertEqual(op["briefing"], template["outcome"])
        op.update(briefing="Ранее согласованный брифинг", extraGoal="Ранее поставленная цель")
        engine.edit_operation(state, op, {"title": "Изменилось только название"})
        self.assertEqual((op["briefing"], op["extraGoal"]), ("Ранее согласованный брифинг", "Ранее поставленная цель"))
        engine.edit_operation(state, op, {"extraGoal": "", "briefing": ""})
        self.assertEqual((op["extraGoal"], op["briefing"]), ("", ""))
        engine.edit_operation(state, op, {"kind": "recon"})
        self.assertIsNone(op["template"])
        engine.edit_operation(state, op, {"kind": "assault", "stage": 1, "landingCorridor": "тестовый коридор"})
        self.assertEqual(op["landingCorridor"], "тестовый коридор")
        engine.edit_operation(state, op, {"kind": "recon", "stage": None})
        self.assertIsNone(op["landingCorridor"])
        for suggestion in state["suggestions"]:
            with self.subTest(suggestion=suggestion["id"]):
                engine.create_operation(state, suggestion)

    def test_verified_repair_and_reorganization_preserve_health_and_roster(self):
        uid = "cis_army1"
        roster = [{"id": ident, "power": 1} for ident in ("repair-a", "repair-b")]
        self.command("formation_configure", unit=uid, reason="Подтверждённый урон по составу",
                     health=70, maxPower=2, power=2, roster=roster)

        def displayed(ident, hp, max_hp):
            saved = self.saved()
            actual = integrity.describe(saved, ident)
            self.assertEqual((actual["health"], actual["maxHealth"]), (hp, max_hp))
            projection = engine.public_state(saved, "player", "discord:fixture",
                                             {"cisMember": True, "cisCommander": True})
            for module in ("formations", "combat"):
                card = next(row for row in projection[module]["units"] if row["id"] == ident)
                self.assertEqual((card["health"], card["maxHealth"]), (hp, max_hp))

        displayed(uid, 70, 100)
        recovery = {"unit": uid, "service": "completed-service", "asset": "repair-a", "health": 10,
                    "reason": "Подтверждённый ремонт"}
        with self.assertRaises(store.Problem):
            self.command("formation_recover", **recovery)
        saved = self.saved()
        # Isolate the consumer of an actual completion record from the production
        # workflow being simulated by the test fixture.
        saved["features"]["assets"]["repair-a"] = {
            "id": "repair-a", "side": "cis", "recipient": uid, "alive": True,
            "location": "geonosis", "planet": "geonosis", "recoverableHealth": 10}
        saved["features"]["tasks"].append({"id": "completed-service", "asset": "repair-a", "side": "cis",
                                           "planet": "geonosis", "effect": "repair", "status": "done",
                                           "finishedAt": orders.clock().isoformat()})
        self.conn.execute("UPDATE campaign SET game=? WHERE id=?", (store.pack(saved), store.DEFAULT))
        self.command("formation_recover", **recovery)
        self.command("formation_recover", **recovery)
        displayed(uid, 80, 100)
        self.command("formation_split_request", unit=uid, reason="Подтверждённое разделение")
        split = self.saved()["formations"]["requests"][-1]["id"]
        self.command("formation_confirm", id=split, allocations=[["repair-a"], ["repair-b"]],
                     reason="Подтверждены две равные половины")
        for child in self.saved()["formations"]["families"][uid]["children"]:
            displayed(child, 40, 50)
        self.command("formation_merge_request", unit=uid, reason="Подтверждённое объединение")
        merge = self.saved()["formations"]["requests"][-1]["id"]
        self.command("formation_confirm", id=merge, reason="Оба подразделения вернулись")
        displayed(uid, 80, 100)
        saved = self.saved()
        self.assertEqual(saved["formations"]["units"][uid]["roster"], roster)
        self.assertEqual(len(saved["formations"]["healthRecoveries"]), 1)
