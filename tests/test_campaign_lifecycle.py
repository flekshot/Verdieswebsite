import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cadence
import council
import engine
import governance
import store


AT = datetime(2026, 12, 5, 10, tzinfo=timezone.utc)


class StartingScenarioTests(unittest.TestCase):
    def test_new_campaign_records_disposition_even_if_nobody_opens_the_map(self):
        state = engine.initial_state()
        self.assertEqual(Counter(p["owner"] for p in state["planets"]),
                         {"republic": 3, "cis": 7, "neutral": 4})
        units = state["council"]["units"]
        self.assertEqual(set(units), set(council.UNITS))
        for unit in units.values():
            with self.subTest(unit=unit["id"]):
                self.assertEqual(unit["planet"], council.STARTING_BASES[unit["side"]])
                self.assertEqual(unit["status"], "ready")
        self.assertFalse(state["council"]["actions"])

    def test_ukio_starts_at_three_and_played_defense_is_preserved(self):
        state = engine.initial_state()
        ukio = next(world for world in state["planets"] if world["id"] == "ukio")
        self.assertEqual(ukio["defense"], 3)
        ukio["defense"] = 1
        self.assertEqual(next(world for world in engine.upgrade_state(state)["planets"]
                              if world["id"] == "ukio")["defense"], 1)

    def test_a_saved_unit_without_a_position_stays_unplaced_in_the_roster(self):
        state = engine.initial_state()
        unit = state["council"]["units"]["cis_fleet1"]
        unit.update(planet=None, status="unplaced", at=None, available=False, supplied=False)
        unit.pop("startingReadinessAt", None)
        shown = council.project(state, "owner", now=AT)
        ship = shown["units"]["cis_fleet1"]
        self.assertIsNone(ship["planet"])
        self.assertEqual(ship["status"], "unplaced")

    def test_saved_move_and_its_history_survive_reload_and_projection(self):
        state = engine.initial_state()
        model = state["council"]
        route = ["geonosis", "hypori"]
        model["units"]["cis_fleet1"].update(planet=None, status="transit", origin=route[0],
                                           objective=route[1], route=route, readyAt=(AT + timedelta(hours=3)).isoformat())
        event = {"kind": "cycle", "at": AT.isoformat(), "side": "cis", "unit": "cis_fleet1",
                 "action": "saved-order", "slot": 0, "status": "confirmed"}
        model["autonomousHistory"].append(event.copy())
        saved = store.pack(state)
        reload = json.loads(saved)
        for role, rights in (("gm", {}), ("player", {"cisMember": True, "cisCommander": True})):
            with self.subTest(role=role):
                projected = engine.public_state(reload, role, "test-actor", rights)["council"]
                ship = projected["units"]["cis_fleet1"]
                self.assertEqual((ship["planet"], ship["status"], ship["origin"], ship["objective"], ship["route"]),
                                 (None, "transit", *route, route))
                self.assertIn(event, projected["autonomousHistory"])
        self.assertEqual(store.pack(reload), saved)

    def test_independent_boundaries_are_consumed_once_after_restart(self):
        state = engine.initial_state()
        cadence.configure(state, {"anchor": AT.isoformat(), "reason": "Тест"}, AT)
        cutoff = AT + timedelta(hours=24)
        self.assertEqual(cadence.events(state, AT - timedelta(seconds=1)), [])
        engine.settle(state, cutoff)
        self.assertEqual(state["cadence"]["processed"],
                         {"supply": 2, "cis": 2, "economy": 1, "republic": 1})
        ledger = list(state["ledger"])
        self.assertEqual(Counter(row["side"] for row in ledger if row["reason"] == "Суточный доход планет"),
                         {"republic": 1, "cis": 1})
        reloaded = json.loads(store.pack(state))
        engine.settle(reloaded, cutoff)
        self.assertEqual(reloaded["ledger"], ledger)
        self.assertEqual(reloaded["council"]["actions"], state["council"]["actions"])
        self.assertEqual(reloaded["logistics"]["waves"], state["logistics"]["waves"])

    def test_opposing_control_events_at_the_same_time_require_a_later_result(self):
        state = engine.initial_state()
        def occupy(worlds, side):
            for world in worlds:
                world["owner"] = side
                for stage in world["stages"]:
                    stage["owner"] = side
        occupy(state["planets"][:-1], "republic")
        governance.record_control(state, "thirteen", AT)
        self.assertFalse(state["endings"])
        occupy(state["planets"], "republic")
        governance.record_control(state, "fourteen", AT)
        self.assertEqual(state["endings"], [governance.RESULTS["republic"]])
        occupy(state["planets"], "cis")
        governance.record_control(state, "opposing", AT)
        self.assertFalse(state["endings"])
        self.assertTrue(state["victory"]["extension"])
        governance.record_control(state, "confirmation", AT + timedelta(minutes=1))
        self.assertEqual(state["endings"], [governance.RESULTS["cis"]])


class ClosedCampaignTests(unittest.TestCase):
    def test_worker_discards_old_deadlines_without_mutating_archived_or_ended_games(self):
        for archived, ended in ((True, False), (False, True)):
            with self.subTest(archived=archived), TemporaryDirectory() as tmp:
                with patch.object(store, "DB_PATH", Path(tmp) / "campaign.sqlite3"):
                    store.schema()
                    with store.db() as conn:
                        row = store.campaign_row(conn, store.DEFAULT)
                        game, office = json.loads(row["game"]), json.loads(row["office"])
                        cadence.configure(game, {"anchor": AT.isoformat(), "reason": "Тест"}, AT)
                        if ended:
                            game["ended"] = {"result": "Завершена"}
                        office["archived"] = archived
                        saved = store.pack(game)
                        conn.execute("UPDATE campaign SET game=?, office=? WHERE id=?",
                                     (saved, store.pack(office), store.DEFAULT))
                        conn.execute("INSERT INTO order_clock VALUES (?,?)", (store.DEFAULT, AT.isoformat()))
                        with patch("orders.clock", return_value=AT + timedelta(days=1)):
                            store.settle_deadline(conn, store.DEFAULT)
                        after = store.campaign_row(conn, store.DEFAULT)
                        self.assertEqual(after["version"], row["version"])
                        self.assertEqual(after["game"], saved)
                        self.assertIsNone(conn.execute("SELECT due FROM order_clock WHERE campaign=?",
                                                       (store.DEFAULT,)).fetchone())
