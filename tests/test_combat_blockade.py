import unittest

import combat
import preview


class BlockadeTests(unittest.TestCase):
    def setUp(self):
        self.state = preview.build_demo_state()
        self.role = preview.ROLES["GM"][0]
        self.why = "Подтверждена фактическая обстановка на орбите"

    def command(self, active, planet="geonosis"):
        combat.apply(self.state, {"type": "combat_blockade", "unit": "cis_fleet1", "planet": planet,
                                  "active": active, "canBlock": active, "reason": self.why}, self.role)

    def can_establish(self):
        fleets = preview.snapshot(self.state, "GM")["state"]["combat"]["units"]
        return next(fleet["canEstablishBlockade"] for fleet in fleets if fleet["id"] == "cis_fleet1")

    def test_record_requires_actual_orbit_and_release_requires_matching_record(self):
        self.assertFalse(self.can_establish())
        with self.assertRaises(ValueError):
            self.command(True)
        with self.assertRaises(ValueError):
            self.command(False)
        self.assertEqual(self.state["combat"]["blockades"], {})
        combat.apply(self.state, {"type": "combat_position", "unit": "cis_fleet1", "planet": "geonosis",
                                  "stage": 0, "domain": "space", "available": True, "reason": self.why}, self.role)
        self.assertTrue(self.can_establish())
        self.command(True)
        self.assertFalse(self.can_establish())
        started = self.state["combat"]["blockades"]["cis_fleet1"]["startedAt"]
        with self.assertRaises(ValueError):
            self.command(True)
        with self.assertRaises(ValueError):
            self.command(False, "ord-cestus")
        self.assertTrue(combat.active_blockades(self.state, "geonosis", "republic"))
        self.command(False)
        with self.assertRaises(ValueError):
            self.command(False)
        self.assertTrue(self.can_establish())
        self.assertFalse(combat.active_blockades(self.state, "geonosis", "republic"))
        self.assertEqual(self.state["combat"]["blockades"]["cis_fleet1"]["startedAt"], started)
        events = [e["active"] for e in self.state["combat"]["events"] if e["kind"] == "blockade"]
        self.assertEqual(events, [True, False])
