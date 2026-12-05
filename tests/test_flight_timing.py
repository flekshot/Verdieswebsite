from datetime import datetime, timedelta, timezone
import unittest

import cadence
import commerce
import council
import engine


class FlightTimingTests(unittest.TestCase):
    def test_twelve_hour_transfer_and_historical_departure_before_and_after_arrival(self):
        start = datetime(2026, 12, 5, 9, tzinfo=timezone.utc)
        depart, arrive = start + timedelta(hours=12), start + timedelta(hours=24)
        state = engine.initial_state()
        path, uid = ["geonosis", "hypori"], "cis_fleet1"
        cadence.configure(state, {"anchor": start.isoformat(), "reason": "Старт кампании"}, start)
        engine.settle(state, start)
        commerce.apply(state, {"type": "commerce_config", "kind": "route", "record": {
            "id": "flight-12", "side": "cis", "source": path[0], "destination": path[1], "path": path,
            "available": True, "durationHours": 12, "transport": "fixture-carrier", "title": "Длинный рейс"}},
            "owner", "fixture", {}, start)
        council.apply(state, {"type": "council_map_transfer", "unit": uid, "planet": path[1]},
                      "owner", "fixture", {}, start)
        unit = state["council"]["units"][uid]
        self.assertEqual(unit["status"], "ready")
        self.assertNotIn("departedAt", unit)
        engine.settle(state, depart + timedelta(hours=6))
        self.assertEqual((unit["status"], unit["departedAt"], unit["readyAt"]),
                         ("transit", depart.isoformat(), arrive.isoformat()))
        def view(role, rights):
            return engine.public_state(state, role, "fixture", rights)["council"]["units"]
        for rights in ({"cisMember": True}, {"cisMember": True, "cisCommander": True}):
            self.assertEqual(view("player", rights)[uid]["departedAt"], depart.isoformat())
        self.assertNotIn(uid, view("player", {"repMember": True}))

        # Older games omit the explicit departure. A readiness edit can change
        # the general timestamp while the movement receipt remains authoritative.
        del unit["departedAt"]
        unit["at"] = (depart + timedelta(hours=3)).isoformat()
        duration = unit.pop("travelHours")
        del unit["readyAt"]
        restored = view("gm", {})[uid]
        self.assertEqual((restored["departedAt"], restored["readyAt"]), (depart.isoformat(), arrive.isoformat()))
        unit["readyAt"] = arrive.isoformat()
        receipt = unit.pop("activeAction")
        self.assertNotIn("departedAt", view("gm", {})[uid])
        unit["travelHours"] = duration
        self.assertEqual(view("gm", {})[uid]["departedAt"], depart.isoformat())
        unit["activeAction"] = receipt

        engine.settle(state, arrive)
        self.assertEqual((unit["status"], unit["planet"]), ("ready", path[1]))
        self.assertNotIn("departedAt", view("gm", {})[uid])
        movement = next(a for a in state["council"]["actions"] if a["id"] == receipt)
        self.assertEqual((movement["at"], movement["arrivedAt"]), (depart.isoformat(), arrive.isoformat()))
