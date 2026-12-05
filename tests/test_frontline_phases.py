from datetime import timedelta
import unittest

import frontline
import orders
import preview


class FrontlinePhaseTests(unittest.TestCase):
    def test_response_keeps_begun_attack_and_only_disclosed_phase_is_visible(self):
        state = preview.build_demo_state()
        at = orders.clock()
        state["council"]["actions"].append({"id": "confirmed", "side": "cis", "action": "attack",
            "status": "confirmed", "unit": "cis_army2", "planet": "orto-plutonia", "stage": 1, "slot": "first"})
        def command(kind, **fields):
            frontline.apply(state, {"type": "front_" + kind, **fields}, "admin", "gm", {}, at)
        command("register", actions=["confirmed"], stage=1, title="Высадка", warnings="Угроза гарнизону",
                deadline=(at + timedelta(hours=5)).isoformat())
        threat, = state["frontline"]["threats"]
        key = threat["id"]
        rights = {"republic": True, "repMember": True}
        def visible_status():
            return frontline.project(state, "player", "commander", rights, at)["threats"][0]["status"]
        command("notice", id=key, scope="republic", notice="Замечено наступление")
        command("response", id=key, response="Командование направило резерв")
        command("begin", id=key)
        self.assertEqual(visible_status(), "response")
        command("notice", id=key, scope="republic", notice="Высадка началась")
        command("response", id=key, response="Уточнено решение об обороне")
        self.assertEqual(threat["status"], "attack")
        self.assertEqual(visible_status(), "attack")
        # Legacy saves may have a later response that overwrote the phase.
        threat["status"] = "response"
        self.assertEqual(frontline.project(state, "admin", "gm", {}, at)["threats"][0]["status"], "attack")
        command("notice", id=key, scope="cis", notice="Высадка продолжается")
        self.assertEqual(threat["disclosed"]["cis"]["status"], "attack")
