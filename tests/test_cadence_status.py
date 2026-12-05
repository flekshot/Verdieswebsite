import unittest

import cadence


class CampaignStatusTests(unittest.TestCase):
    def test_elapsed_start_without_activation_remains_scheduled(self):
        state = {"cadence": {"anchor": "2026-12-05T08:00:00+00:00",
                             "activationAt": "2026-12-05T08:00:00+00:00",
                             "activatedAt": None}}
        self.assertEqual(cadence.project(state, "RC", "2026-12-05T10:00:00+00:00")["status"], "scheduled")

    def test_confirmed_activation_is_active(self):
        state = {"cadence": {"anchor": "2026-12-05T08:00:00+00:00",
                             "activationAt": "2026-12-05T08:00:00+00:00",
                             "activatedAt": "2026-12-05T08:00:00+00:00",
                             "processed": {"supply": 0, "economy": 0, "cis": 0, "republic": 0}}}
        self.assertEqual(cadence.project(state, "RC", "2026-12-05T10:00:00+00:00")["status"], "active")

    def test_future_start_is_scheduled(self):
        state = {"cadence": {"anchor": "2026-12-06T08:00:00+00:00",
                             "activationAt": "2026-12-06T08:00:00+00:00",
                             "activatedAt": None}}
        self.assertEqual(cadence.project(state, "RC", "2026-12-05T10:00:00+00:00")["status"], "scheduled")


if __name__ == "__main__":
    unittest.main()
