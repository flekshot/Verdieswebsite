from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import commerce
import cadence
import engine
import access
import store


class CommanderPlanLimitTests(unittest.TestCase):
    rights = {"side": "republic", "repMember": True, "repCommander": True}
    at = datetime(2026, 12, 5, 10, tzinfo=timezone.utc)

    def state(self):
        state = engine.initial_state()
        cadence.configure(state, {"anchor": "2026-12-05T09:00:00+00:00", "reason": "Синтетическая проверка закупки"}, self.at)
        cadence.commit(state, {"kind": "activate", "index": 0, "at": self.at.isoformat()})
        for world in state["planets"]:
            if world["owner"] == "republic":
                world["defense"] = 0
        return state

    def test_three_positions_can_be_quoted_without_spending(self):
        state = self.state()
        treasury = deepcopy(state["treasury"])
        items = [{"sku": "defense_1", "target": target} for target in ("ord-cestus", "orto-plutonia", "abafar")]
        commerce.apply(state, {"type": "commerce_plan", "side": "republic", "items": items},
                       "member", "preview:RC", self.rights, self.at)
        self.assertEqual(len(state["commerce"]["plans"][-1]["items"]), 3)
        self.assertEqual(state["treasury"], treasury)

    def test_fourth_position_is_rejected_without_mutation(self):
        state = self.state()
        original = deepcopy(state)
        items = [{"sku": "defense_1", "target": target} for target in ("ord-cestus", "orto-plutonia", "abafar", "ord-cestus")]
        with self.assertRaisesRegex(ValueError, "не более 3"):
            commerce.apply(state, {"type": "commerce_plan", "side": "republic", "items": items},
                           "member", "preview:RC", self.rights, self.at)
        self.assertEqual(state, original)

    def test_open_from_quote_is_atomic_and_does_not_spend(self):
        state = self.state()
        original_treasury = deepcopy(state["treasury"])
        action = {"type": "commerce_plan", "side": "republic", "items": [
            {"sku": "defense_1", "target": target} for target in ("abafar", "orto-plutonia", "ord-cestus")
        ], "pollEndsAt": (self.at + timedelta(hours=2)).isoformat()}
        access.command_guard(state, action, "member", "preview:RC", self.rights, self.at)
        commerce.apply(state, action, "member", "preview:RC", self.rights, self.at)
        plan, = state["commerce"]["plans"]
        poll, = state["commerce"]["polls"]
        self.assertEqual((plan["status"], plan["poll"]), ("voting", poll["id"]))
        self.assertEqual(poll["plans"], [plan["id"], "save"])
        self.assertEqual(poll["endsAt"], action["pollEndsAt"])
        self.assertEqual(state["treasury"], original_treasury)
        self.assertEqual(state["commerce"]["orders"], [])

        after_open = deepcopy(state)
        with self.assertRaisesRegex(ValueError, "уже открыт"):
            commerce.apply(state, action, "member", "preview:RC", self.rights, self.at)
        self.assertEqual(state, after_open)
        draft = {k: v for k, v in action.items() if k != "pollEndsAt"}
        commerce.apply(state, draft, "member", "preview:RC", self.rights, self.at)
        self.assertEqual([p["status"] for p in state["commerce"]["plans"]], ["voting", "draft"])
        self.assertEqual(state["commerce"]["polls"], after_open["commerce"]["polls"])

    def test_invalid_deadline_and_wrong_side_cannot_leave_a_plan(self):
        state = self.state()
        action = {"type": "commerce_plan", "side": "republic", "items": [{"sku": "defense_1", "target": "abafar"}],
                  "pollEndsAt": self.at.isoformat()}
        original = deepcopy(state)
        with self.assertRaisesRegex(ValueError, "будущем"):
            commerce.apply(state, action, "member", "preview:RC", self.rights, self.at)
        for rights in ({"side": "republic", "repMember": True}, {"side": "cis", "cisMember": True, "cisCommander": True}):
            with self.assertRaises((PermissionError, ValueError)):
                commerce.apply(state, action, "member", "test-player", rights, self.at)
        self.assertEqual(state, original)

    def test_storage_preview_rollback_and_receipt_replay(self):
        session = {"name": "discord:test-rc", "eligible": {"repMember": True, "republic": True}, "csrf": "demo"}
        request = {"version": 1, "request_id": "test-quick-poll", "action": {
            "type": "commerce_plan", "side": "republic", "items": [{"sku": "defense_1", "target": "abafar"}],
            "pollEndsAt": (self.at + timedelta(hours=2)).isoformat()}}
        with TemporaryDirectory() as folder, patch.object(store, "DB_PATH", Path(folder) / "test.sqlite3"), patch("orders.clock", return_value=self.at):
            store.schema()
            with store.db() as connection:
                connection.execute("UPDATE campaign SET game=? WHERE id=?", (store.pack(self.state()), store.DEFAULT))
                connection.execute("INSERT INTO account VALUES(?,?,?)", (session["name"], b"", b""))
                connection.execute("INSERT INTO membership VALUES(?,?,?)", (store.DEFAULT, session["name"], "player"))
                preview = store.command(connection, store.DEFAULT, session, request, preview=True)
                self.assertEqual(len(preview["state"]["commerce"]["polls"]), 1)
                before = store.view(connection, store.DEFAULT, session)
                self.assertEqual(before["state"]["commerce"]["polls"], [])
                created = store.command(connection, store.DEFAULT, session, request)
                again = store.command(connection, store.DEFAULT, session, request)
                self.assertEqual(created["version"], 2)
                self.assertEqual(again["version"], 2)
                shop = again["state"]["commerce"]
                self.assertEqual(len(shop["polls"]), 1)
                self.assertEqual(len(shop["plans"]), 1)
                self.assertEqual(shop["treasury"], before["state"]["commerce"]["treasury"])

    def test_winning_quick_plan_pays_once_and_waits_for_delivery(self):
        state = self.state()
        end = self.at + timedelta(hours=1)
        items = [{"sku": "defense_1", "target": world} for world in ("abafar", "ord-cestus")]
        action = {"type": "commerce_plan", "side": "republic", "items": items, "pollEndsAt": end.isoformat()}
        commander = "preview:RC"
        commerce.apply(state, action, "member", commander, self.rights, self.at)
        plan_id = state["commerce"]["plans"][0]["id"]
        poll_id = state["commerce"]["polls"][0]["id"]
        balance = state["treasury"]["republic"]
        commerce.apply(state, {"type": "commerce_vote", "id": poll_id, "plan": plan_id}, "member", commander, self.rights, self.at)
        commerce.apply(state, {"type": "commerce_close", "id": poll_id}, "owner", "staff",
                       {"voters": {commander: {"role": "member", "rights": self.rights}}}, end)
        self.assertEqual(state["commerce"]["plans"][0]["status"], "accepted")
        self.assertEqual(state["treasury"]["republic"], balance)
        confirm = {"type": "commerce_confirm", "id": plan_id}
        changed = deepcopy(state)
        next(w for w in changed["planets"] if w["id"] == "ord-cestus")["defense"] = 1
        commerce.apply(changed, confirm, "owner", "staff", {}, end)
        self.assertEqual(changed["commerce"]["plans"][0]["status"], "needs_review")
        self.assertTrue(changed["commerce"]["plans"][0]["reason"])
        self.assertEqual(changed["treasury"]["republic"], balance)
        self.assertEqual(changed["commerce"]["orders"], [])
        commerce.apply(state, confirm, "owner", "staff", {}, end)
        orders = state["commerce"]["orders"]
        self.assertEqual([o["status"] for o in orders], ["paid", "paid"])
        self.assertEqual(state["treasury"]["republic"], balance - sum(o["price"] for o in orders))
        self.assertEqual(next(w for w in state["planets"] if w["id"] == "abafar")["defense"], 0)
        before_retry = deepcopy(state)
        commerce.apply(state, confirm, "owner", "staff", {}, end)
        self.assertEqual(state, before_retry)

        # Planetary defense is fulfilled by confirmed work on the site.
        # A payment or supply shipment alone cannot raise the level.
        order_id = orders[0]["id"]
        prepare = {"type": "commerce_prepare", "id": order_id, "reason": "Тест: работы на Абафаре подтверждены"}
        complete = {"type": "commerce_complete", "id": order_id, "reason": "Тест: рубеж обороны принят"}
        with patch("orders.clock", return_value=end):
            state = engine.apply_action(state, prepare, "owner", actor="staff")
            self.assertEqual(next(w for w in state["planets"] if w["id"] == "abafar")["defense"], 0)
            state = engine.apply_action(state, complete, "owner", actor="staff")
            state = engine.apply_action(state, complete, "owner", actor="staff")
        self.assertEqual(next(w for w in state["planets"] if w["id"] == "abafar")["defense"], 1)
        self.assertEqual(next(w for w in state["planets"] if w["id"] == "ord-cestus")["defense"], 0)
        self.assertEqual([o["status"] for o in state["commerce"]["orders"]], ["completed", "paid"])
        self.assertEqual(state["treasury"], before_retry["treasury"])
        effects = [f for f in state["commerce"]["fulfillments"] if f["id"] == order_id]
        self.assertEqual(len(effects), 1)
        self.assertTrue(effects[0]["consumed"])

    def test_quick_poll_without_votes_creates_no_orders(self):
        state = self.state()
        end = self.at + timedelta(hours=1)
        treasury = deepcopy(state["treasury"])
        action = {"type": "commerce_plan", "side": "republic", "items": [{"sku": "defense_1", "target": "abafar"}],
                  "pollEndsAt": end.isoformat()}
        commerce.apply(state, action, "member", "preview:RC", self.rights, self.at)
        poll_id = state["commerce"]["polls"][0]["id"]
        commerce.apply(state, {"type": "commerce_close", "id": poll_id}, "owner", "staff", {}, end)
        self.assertEqual(state["commerce"]["plans"][0]["status"], "not_accepted")
        self.assertEqual(state["commerce"]["polls"][0]["status"], "no_votes")
        self.assertEqual(state["commerce"]["orders"], [])
        self.assertEqual(state["treasury"], treasury)


if __name__ == "__main__":
    unittest.main()
