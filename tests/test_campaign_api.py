import io
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import council
import engine
import orders
import server
import store


def request(path, query="", body=None, token=None, csrf=None):
    raw = b"" if body is None else json.dumps(body).encode()
    env = {"PATH_INFO": path, "QUERY_STRING": query,
           "REQUEST_METHOD": "GET" if body is None else "POST",
           "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(raw)),
           "wsgi.input": io.BytesIO(raw), "HTTP_HOST": "127.0.0.1"}
    if token:
        env.update(HTTP_COOKIE="rim_session=" + token, HTTP_X_CSRF_TOKEN=csrf or "")
    statuses = []
    result = b"".join(server.application(env, lambda code, headers: statuses.append(code)))
    return int(statuses[0][:3]), json.loads(result)


class CampaignApiTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(store, "DB_PATH", Path(temp) / "campaign.sqlite3"))
        store.schema()

    def session(self, name):
        with store.db() as conn:
            conn.execute("INSERT INTO account VALUES (?, ?, ?)", (name, b"", b""))
            conn.execute("INSERT INTO membership VALUES (?, ?, ?)", (store.DEFAULT, name, "player"))
            token = store.issue_session(conn, name, "loopback", int(time.time()))
            return {"token": token, "csrf": store.identity(conn, token)["csrf"]}

    def role_sessions(self, *, dual_commander=False):
        names = {role: "discord:" + str(i) * 18 for i, role in enumerate(("owner", "gm", "RT", "KT"), 1)}
        self.enterContext(patch.dict(os.environ, {"RIM_DISCORD_OWNER_ID": names["owner"][8:],
                    "RIM_DISCORD_CAMPAIGN_ADMIN_IDS": names["gm"][8:],
                    "RIM_DISCORD_CIS_COMMANDER_IDS": names["KT"][8:] if dual_commander else "",
                    "RIM_DISCORD_REPUBLIC_COMMANDER_IDS": ""}))
        def verify(session):
            return {**dict(session), "discordAuthenticated": True, "eligible": {
                "repMember": session["name"] == names["RT"] or dual_commander and session["name"] == names["KT"],
                "cis": session["name"] == names["KT"]}}
        self.enterContext(patch("discord_auth.verify", side_effect=verify))
        return {role: self.session(name) for role, name in names.items()}

    def submit(self, auth, action, *, campaign="", preview=False, expected=200):
        query = "campaign=" + campaign if campaign else ""
        status, current = request("/api/version", query, **auth)
        self.assertEqual(status, 200, current)
        body = {"version": current["version"], "request_id": "check-" + str(current["version"]),
                "action": action}
        status, response = request("/api/preview" if preview else "/api/action", query, body=body, **auth)
        self.assertEqual(status, expected, response.get("error"))
        return response

    def test_council_report_releases_and_own_defense_event(self):
        sessions = self.role_sessions()
        report = {"type": "council_intel", "scope": "staff", "certainty": "confirmed",
                  "status": "current", "reportKind": "summary", "source": "Наблюдатели",
                  "text": "Первичная сводка", "privateNote": "Служебная заметка"}
        posted = self.submit(sessions["gm"], report)
        report_id = posted["state"]["council"]["reports"][0]["id"]
        for side, message in (("republic", "Сообщение Республике"), ("cis", "Сообщение КНС")):
            self.submit(sessions["gm"], {**report, "report": report_id, "scope": side, "text": message})
        reason = "Гарнизон подтвердил местную оборону"
        self.submit(sessions["owner"], {"type": "set_defense", "planet": "orto-plutonia",
                                         "value": 3, "reason": reason})
        for role, message in (("RT", "Сообщение Республике"), ("KT", "Сообщение КНС")):
            with self.subTest(role=role):
                state = request("/api/state", **sessions[role])[1]["state"]
                item, = state["council"]["reports"]
                self.assertEqual([r["text"] for r in item["releases"]], [message])
                self.assertNotIn("privateNote", item)
                self.assertEqual(any(reason in r["text"] for r in state["history"]), role == "RT")
        self.assertNotIn("council", request("/api/state")[1]["state"])
        full = request("/api/admin/state", **sessions["owner"])[1]["game"]["council"]["reports"][0]
        self.assertEqual((len(full["releases"]), full["privateNote"]), (3, "Служебная заметка"))

    def test_gm_grant_in_another_campaign_requires_both_service_and_local_approval(self):
        sessions = self.role_sessions()
        owner, gm = sessions["owner"], sessions["gm"]
        default = request("/api/state", **owner)[1]
        gm_name = request("/api/state", **gm)[1]["username"]
        member_name = request("/api/state", **sessions["RT"])[1]["username"]
        roster = {r["name"]: r["role"] for r in default["state"]["members"]}
        self.assertEqual((roster[default["username"]], roster[gm_name]), ("owner", "gm"))
        created = self.submit(owner, {"type": "campaign_create", "title": "Отдельное назначение"})
        cid = next(c["id"] for c in created["campaigns"] if c["id"] != store.DEFAULT)
        query = "campaign=" + cid
        self.assertEqual(request("/api/state", query, **gm)[0], 403)
        grant = {"type": "member_grant", "role": "gm", "name": gm_name}
        self.submit(owner, {**grant, "name": member_name}, campaign=cid, expected=422)
        self.submit(owner, {**grant, "role": "owner", "name": member_name}, campaign=cid, expected=422)
        self.submit(owner, {**grant, "role": "player"}, campaign=cid)
        self.assertEqual(request("/api/state", query, **gm)[1]["role"], "player")
        self.submit(owner, grant, campaign=cid)
        assigned = request("/api/state", query, **gm)[1]
        self.assertEqual(assigned["role"], "gm")
        self.assertIn("office", assigned["state"])
        self.assertEqual(request("/api/admin/state", query, **gm)[0], 403)
        self.submit(owner, {**grant, "role": "player"}, campaign=cid)
        self.assertNotIn("office", request("/api/state", query, **gm)[1]["state"])
        self.assertEqual(request("/api/state", **gm)[1]["role"], "gm")

    def test_side_and_commander_grants_follow_campaign_and_refresh_forecast_rights(self):
        sessions = self.role_sessions(dual_commander=True)
        owner, member = sessions["owner"], sessions["KT"]
        first = request("/api/state", **member)[1]
        self.assertTrue(first["discord"]["needsSide"])
        self.assertIsNone(first["discord"]["gameRole"])
        self.assertEqual(request("/api/discord/side", body={"side": "cis"}, **member)[0], 403)
        target = first["username"]
        side = {"type": "member_side", "name": target, "side": "cis", "reason": "Решение штаба"}
        commander = {"type": "member_commander", "name": target, "reason": "Решение штаба"}
        assigned = self.submit(owner, side)
        self.assertTrue(next(r for r in assigned["state"]["members"] if r["name"] == target)["cisCommander"])
        self.assertEqual(request("/api/state", **member)[1]["discord"]["gameRole"], "KC")
        for enabled, role in ((False, "KT"), (True, "KC")):
            changed = self.submit(owner, {**commander, "enabled": enabled})
            roster = next(r for r in changed["state"]["members"] if r["name"] == target)
            self.assertEqual((roster["side"], roster["cisCommander"]), ("cis", enabled))
            self.assertEqual(request("/api/state", **member)[1]["discord"]["gameRole"], role)
        authorized = request("/api/forecast", "flip=ukio", **sessions["gm"])
        self.assertEqual(authorized[0], 200)
        self.assertEqual(set(authorized[1]["income"]), {"republic", "cis"})
        self.assertEqual(request("/api/forecast", "flip=ukio", **member)[0], 403)
        original_version = request("/api/version", **member)[1]["version"]
        created = self.submit(owner, {"type": "campaign_create", "title": "Кампания назначения"})
        child = next(c["id"] for c in created["campaigns"] if c["id"] != store.DEFAULT)
        self.submit(owner, {**side, "side": "republic"}, campaign=child, expected=400)
        self.submit(owner, {"type": "member_grant", "name": target, "role": "player"}, campaign=child)
        self.submit(owner, {**side, "side": "republic"}, campaign=child)
        self.assertEqual(request("/api/state", "campaign=" + child, **member)[1]["discord"]["gameRole"], "RT")
        self.assertEqual(request("/api/state", **member)[1]["discord"]["gameRole"], "KC")
        self.assertEqual(request("/api/version", **member)[1]["version"], original_version + 1)

    def test_scheduled_tariffs_apply_on_each_automatic_turn_once(self):
        sessions = self.role_sessions()
        owner = sessions["owner"]
        start = datetime(2026, 12, 5, 8, tzinfo=timezone.utc)
        clock = self.enterContext(patch.object(orders, "clock", return_value=start))
        for turn in (2, 3):
            self.submit(owner, {"type": "revision_queue", "field": "recon", "value": turn + 10,
                                "turn": turn, "title": "Редакция " + str(turn), "reason": "Тест хода"})
        started = self.submit(owner, {"type": "cadence_configure", "anchor": start.isoformat(), "reason": "Старт"})
        original = started["state"]["tariffs"]["recon"]
        clock.return_value = start + timedelta(days=2, seconds=1)
        status, updated = request("/api/state", **owner)
        self.assertEqual(status, 200)
        self.assertEqual(updated["state"]["turn"]["number"], 3)
        self.assertEqual(updated["state"]["tariffs"]["recon"], 13)
        self.assertEqual(updated["state"]["rulesVersion"], "Редакция 3")
        self.assertEqual([(r["status"], r["old"]) for r in updated["state"]["office"]["revisions"]],
                         [("active", original), ("active", 12)])
        self.assertEqual(request("/api/state", **owner)[1], updated)
        self.assertEqual(request("/api/state", **sessions["RT"])[1]["state"]["tariffs"]["recon"], 13)

    def test_campaign_creation_archive_office_transitions_and_member_closure(self):
        sessions = self.role_sessions()
        owner, gm = sessions["owner"], sessions["gm"]
        create = {"type": "campaign_create", "title": "Отдельная партия"}
        simulation = self.submit(owner, create, preview=True)
        self.assertEqual(len(simulation["campaigns"]), 2)
        self.assertEqual(len(request("/api/state", **owner)[1]["campaigns"]), 1)
        created = self.submit(owner, create)
        child = next(c["id"] for c in created["campaigns"] if c["id"] != store.DEFAULT)
        self.assertEqual(request("/api/state", "campaign=" + child, **sessions["RT"])[0], 403)
        task = self.submit(gm, {"type": "task_create", "title": "Сверка архива", "criteria": "Сверить записи"})
        tid = task["state"]["office"]["tasks"][0]["id"]
        for stage in ("IN_PROGRESS", "REVIEW", "ACCEPTED", "DONE"):
            self.submit(owner, {"type": "task_move", "id": tid, "status": stage, "report": "Выполнено"})
        self.submit(gm, {"type": "campaign_archive", "archived": True}, expected=403)
        self.submit(owner, {"type": "campaign_archive", "archived": True}, campaign=child)
        self.submit(owner, {"type": "task_create", "title": "Запись", "criteria": "Проверка"},
                    campaign=child, expected=409)
        self.submit(owner, {"type": "campaign_archive", "archived": False}, campaign=child)
        self.assertEqual(request("/api/admin/state", "campaign=" + child, **owner)[1]["office"]["tasks"], [])
        self.submit(owner, {"type": "cadence_configure", "anchor": orders.clock().isoformat(), "reason": "Начало партии"})
        reason = "Итоговая служебная оценка"
        self.submit(owner, {"type": "end_campaign", "result": "Затяжная война", "reason": reason})
        for role in ("RT", "KT"):
            state = request("/api/state", **sessions[role])[1]["state"]
            self.assertIs(state["ended"], True)
            self.assertEqual(state["cadence"]["status"], "closed")
            self.assertIsNone(state["cadence"]["nextAt"])
            self.assertNotIn(reason, json.dumps(state, ensure_ascii=False))
        self.assertEqual(request("/api/admin/state", **owner)[1]["game"]["ended"]["reason"], reason)

    def test_public_api_and_private_campaign(self):
        with store.db() as conn:
            store.create_campaign(conn, "local-test", "Тестовый штаб")
        self.assertEqual(request("/api/health"), (200, {"ok": True}))
        status, payload = request("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["state"]["publicHq"]["planets"]), 14)
        self.assertEqual(payload["state"]["publicHq"]["focus"], "orto-plutonia")
        self.assertNotIn("council", payload["state"])
        self.assertEqual(request("/api/version")[1]["version"], payload["version"])
        self.assertEqual(request("/api/admin/state")[0], 401)
        self.assertEqual(request("/api/state", "campaign=local-test")[0], 403)

    def test_member_vote_preview_retry_and_private_reports(self):
        # Only the external identity provider is replaced. The API, sessions,
        # permission checks, transaction, receipt and reload use actual SQLite.
        def verify(session):
            return {**dict(session), "discordAuthenticated": True,
                    "eligible": {"repMember": True, "republic": session["name"] == "discord:fixture-rc"}}
        self.enterContext(patch("discord_auth.verify", side_effect=verify))
        auth = {role: self.session("discord:fixture-" + role) for role in ("rc", "rt")}
        with store.db() as conn:
            row = store.campaign_row(conn, store.DEFAULT)
            state = json.loads(row["game"])
            at = orders.clock()
            model = council.ensure(state)
            model["councilAnchor"] = at.isoformat()
            world = "orto-plutonia"
            council.publish_poll(state, model, {"unit": "rep_army5", "options": [
                {"planet": world, "action": "hold", "task": "Удерживать позицию"},
                {"planet": world, "action": "prepare", "task": "Подготовить смену"}]}, at)
            council.intelligence(state, model, {"scope": "staff", "certainty": "confirmed",
                                 "status": "current", "reportKind": "summary", "source": "Тестовый источник",
                                 "text": "Служебное сообщение для проверки", "unknown": "", "impact": ""}, at)
            poll = model["polls"][0]
            conn.execute("UPDATE campaign SET game=? WHERE id=?", (store.pack(state), store.DEFAULT))
        body = {"version": row["version"], "request_id": "test-vote",
                "action": {"type": "council_vote", "poll": poll["id"], "option": poll["options"][0]["id"]}}
        for role in auth:
            status, payload = request("/api/state", **auth[role])
            self.assertEqual((status, payload["state"]["access"]["gameRole"]), (200, role.upper()))
            self.assertNotIn("Служебное сообщение для проверки", json.dumps(payload, ensure_ascii=False))
        self.assertEqual(request("/api/action", body=body, **auth["rt"])[0], 403)
        self.assertEqual(request("/api/preview", body=body, **auth["rc"])[0], 200)
        self.assertEqual(request("/api/version", **auth["rc"])[1]["version"], body["version"])
        invalid = {**body, "action": {**body["action"], "option": "missing"}}
        self.assertEqual(request("/api/action", body=invalid, **auth["rc"])[0], 422)
        self.assertEqual(request("/api/action", body=body, **auth["rc"])[0], 200)
        self.assertEqual(request("/api/action", body=body, **auth["rc"])[0], 200)
        self.assertEqual(request("/api/action", body={**body, "request_id": "stale"}, **auth["rc"])[0], 409)
        with store.db() as conn:
            saved = store.campaign_row(conn, store.DEFAULT)
            self.assertEqual(saved["version"], body["version"] + 1)
            stored = json.loads(saved["game"])["council"]["polls"][0]["ballots"]
            self.assertEqual(stored, {"discord:fixture-rc": body["action"]["option"]})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 1)

    def test_republic_proposal_is_advisory_and_visible_after_reload(self):
        auth = self.session("discord:fixture-rc")
        self.enterContext(patch("discord_auth.verify", side_effect=lambda session: {
            **dict(session), "discordAuthenticated": True, "eligible": {"repMember": True, "republic": True}}))
        _, payload = request("/api/state", **auth)
        council_view = payload["state"]["council"]
        self.assertTrue(council_view["canSubmitProposal"])
        action = {"type": "council_proposal", "unit": council_view["proposalUnit"],
                  "text": "Подготовка плацдарма\nПредлагаю проверить снабжение перед вылетом."}
        body = {"version": payload["version"], "request_id": "proposal", "action": action}
        self.assertEqual(request("/api/action", body=body, **auth)[0], 200)
        self.assertEqual(request("/api/action", body=body, **auth)[0], 200)
        _, reloaded = request("/api/state", **auth)
        proposal, = reloaded["state"]["council"]["proposals"]
        self.assertEqual((proposal["title"], proposal["status"]), ("Подготовка плацдарма", "pending"))
        with store.db() as conn:
            saved = json.loads(store.campaign_row(conn, store.DEFAULT)["game"])
        self.assertEqual(saved["council"]["polls"], [])
        self.assertEqual(saved["council"]["actions"], [])
        self.assertEqual(saved["council"]["standingOrders"], {})
        for other in ({"repMember": True}, {"cisMember": True, "cisCommander": True}, {"cisMember": True}):
            with self.subTest(rights=other):
                other_view = engine.public_state(saved, "player", "discord:fixture-other", other)["council"]
                self.assertFalse(other_view.get("canSubmitProposal"))
                self.assertNotIn("proposals", other_view)
                with self.assertRaises(ValueError):
                    engine.apply_action(saved, action, "player", "discord:fixture-other", other)

    def test_gm_can_manage_own_campaign_but_only_owner_gets_archive(self):
        gm_id, owner_id = "1" * 18, "2" * 18
        self.enterContext(patch.dict(os.environ, {"RIM_DISCORD_CAMPAIGN_ADMIN_IDS": gm_id,
                                                  "RIM_DISCORD_OWNER_ID": owner_id}))
        self.enterContext(patch("discord_auth.verify", side_effect=lambda session: {
            **dict(session), "discordAuthenticated": True, "eligible": {"repMember": False, "cis": False}}))
        for ident, role in ((gm_id, "gm"), (owner_id, "owner")):
            with self.subTest(role=role):
                auth = self.session("discord:" + ident)
                _, payload = request("/api/state", **auth)
                self.assertEqual(payload["role"], role)
                self.assertTrue(payload["state"]["access"]["admin"])
                self.assertIsNone(payload["state"]["access"]["gameRole"])
                self.assertIn("office", payload["state"])
                self.assertEqual("members" in payload["state"], role == "owner")
                status, _ = request("/api/admin/state", **auth)
                self.assertEqual(status, 200 if role == "owner" else 403)
