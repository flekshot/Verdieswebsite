import io
import json
import unittest

import preview


def request(path="/api/state", query="", method="GET", body=None):
    payload = json.dumps(body).encode() if body is not None else b""
    env = {"PATH_INFO": path, "QUERY_STRING": query, "REQUEST_METHOD": method,
           "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(payload)),
           "wsgi.input": io.BytesIO(payload), "REMOTE_ADDR": "127.0.0.1",
           "HTTP_HOST": "127.0.0.1:8057"}
    status = []
    headers = []
    response = b"".join(preview.application(env, lambda code, values: (status.append(code), headers.extend(values))))
    return int(status[0].split()[0]), headers, response


class PreviewTests(unittest.TestCase):
    def test_roles_use_real_projection_boundaries(self):
        for role, side in (("RC", "republic"), ("RT", "republic"), ("KC", "cis"), ("KT", "cis")):
            with self.subTest(role=role):
                status, headers, body = request(query="preview_role=" + role)
                self.assertEqual(status, 200)
                payload = json.loads(body)
                self.assertEqual(payload["state"]["access"]["gameRole"], role)
                self.assertEqual(payload["state"]["access"]["side"], side)
                self.assertFalse(payload["state"]["access"]["admin"])
                self.assertFalse(any(name.lower() == "set-cookie" for name, value in headers))

    def test_guest_has_only_public_starting_map(self):
        status, _, body = request(query="preview_role=GUEST")
        self.assertEqual(status, 200)
        state = json.loads(body)["state"]
        self.assertEqual(len(state["publicHq"]["planets"]), 14)
        self.assertNotIn("commerce", state)
        self.assertNotIn("council", state)

    def test_action_and_oauth_routes_are_unavailable(self):
        for route, method in (("/api/action", "POST"), ("/api/login", "POST"),
                              ("/api/discord/start", "GET"), ("/api/discord/callback", "GET")):
            with self.subTest(route=route):
                status, _, _ = request(route, method=method, body={"action": {"type": "commerce_vote"}})
                self.assertIn(status, (404, 405))

    def test_invalid_role_is_rejected(self):
        status, _, _ = request(query="preview_role=administrator")
        self.assertEqual(status, 422)

    def test_start_date_without_activation_remains_scheduled(self):
        status, _, body = request(query="preview_role=RC&preview_phase=awaiting")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["state"]["cadence"]["status"], "scheduled")

    def test_closed_example_has_a_published_result_for_members(self):
        status, _, body = request(query="preview_role=RC&preview_phase=closed")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["state"]["ended"])

    def test_quote_changes_only_the_returned_copy(self):
        state = preview.build_demo_state()
        frozen = json.dumps(state, sort_keys=True)
        action = {"type": "commerce_plan", "side": "republic",
                  "items": [{"sku": "defense_3", "target": "orto-plutonia"}]}
        result = preview.quote_snapshot(state, "RC", action)
        self.assertEqual(json.dumps(state, sort_keys=True), frozen)
        self.assertTrue(any(plan.get("items") and plan["items"][0].get("sku") == "defense_3"
                            for plan in result["state"]["commerce"]["plans"]))

    def test_non_quote_commands_are_rejected_from_preview_endpoint(self):
        status, _, _ = request("/api/preview", query="preview_role=OWNER", method="POST",
                               body={"action": {"type": "commerce_vote"}})
        self.assertEqual(status, 405)

    def test_owner_forecast_uses_the_selected_world(self):
        status, _, body = request("/api/forecast", query="preview_role=OWNER&flip=ord-cestus")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["income"], {"republic": 5, "cis": 16})

    def test_demo_game_master_uses_service_permissions_without_owner_archive(self):
        status, _, body = request(query="preview_role=GM")
        self.assertEqual(status, 200)
        session = json.loads(body)
        self.assertEqual(session["role"], "gm")
        self.assertIn("office", session["state"])
        self.assertNotIn("members", session["state"])
        self.assertTrue(session["state"]["access"]["admin"])
        self.assertFalse(session["discord"]["connected"])
        self.assertEqual(request("/api/forecast", query="preview_role=GM")[0], 200)
        self.assertEqual(request("/api/admin/state", query="preview_role=GM")[0], 403)

    def test_ordinary_server_has_no_demo_route(self):
        import server
        with self.assertRaises(Exception) as caught:
            server.file_response("/preview")
        self.assertEqual(caught.exception.status, 404)


if __name__ == "__main__":
    unittest.main()
