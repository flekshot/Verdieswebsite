"""Loopback-only UI demo. Synthetic state, no database, OAuth or saved commands.

Run ``python -B preview.py`` and open http://127.0.0.1:8057/.
The production application in server.py never imports this module.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
import mimetypes
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from wsgiref.simple_server import make_server, WSGIRequestHandler

import cadence
import commerce
import council
import engine
from local_http import LocalServer


STATIC = (Path(__file__).resolve().parent / "static").resolve()
ROLES = {
    "GUEST": ("guest", None, {}),
    "RT": ("member", "preview:RT", {"side": "republic", "repMember": True}),
    "RC": ("member", "preview:RC", {"side": "republic", "repMember": True, "repCommander": True}),
    "KT": ("member", "preview:KT", {"side": "cis", "cisMember": True}),
    "KC": ("member", "preview:KC", {"side": "cis", "cisMember": True, "cisCommander": True}),
    "GM": ("gm", "preview:GM", {}),
    "OWNER": ("owner", "preview:OWNER", {}),
}
PHASES = {"unconfigured", "scheduled", "awaiting", "active", "closed"}
READ_ONLY = "Это демонстрация. Можно изучать интерфейс и собирать план, но голосование и сохранение в игру отключены."


class PreviewError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def build_demo_state(phase="active"):
    """Build rule-valid examples entirely in memory; never load a campaign."""
    state = engine.initial_state()
    at = datetime.now(timezone.utc)
    if phase != "unconfigured":
        anchor = at + timedelta(days=1) if phase == "scheduled" else at - timedelta(hours=1)
        cadence.configure(state, {"anchor": anchor.isoformat(), "reason": "Демонстрация интерфейса"}, at)
        if phase in {"active", "closed"}:
            cadence.commit(state, {"kind": "activate", "index": 0, "at": at.isoformat()})
    if phase in {"active", "closed"}:
        for side in ("republic", "cis"):
            world = next(p for p in state["planets"] if p["owner"] == side and p["defense"] < 3)
            commerce.apply(state, {"type": "commerce_plan", "side": side,
                                   "items": [{"sku": "defense_" + str(world["defense"] + 1), "target": world["id"]}]},
                           "owner", "preview:OWNER", {}, at)
            plan = state["commerce"]["plans"][-1]
            commerce.apply(state, {"type": "commerce_poll", "side": side,
                                   "plans": [plan["id"]], "endsAt": (at + timedelta(hours=2)).isoformat()},
                           "owner", "preview:OWNER", {}, at)
    if phase == "active":
        units = state["council"]["units"]
        # Exercise a saved formation with no confirmed position in the demo.
        units["cis_army2"].update(planet=None, status="unplaced", at=None, available=False,
                                  supplied=False, readinessOverride=True)
        units["cis_army2"].pop("startingReadinessAt", None)
        departure = at - timedelta(minutes=45)
        units["cis_fleet2"].update(status="transit", planet=None, origin="geonosis", objective="hypori",
                                  route=["geonosis", "hypori"], departedAt=cadence.stamp(departure),
                                  travelHours=12, readyAt=cadence.stamp(departure + timedelta(hours=12)),
                                  action="move", available=True, supplied=True)
        units["rep_fleet5"].update(status="transit", planet=None, origin="orto-plutonia", objective="abafar",
                                  route=["orto-plutonia", "abafar"], readyAt=cadence.stamp(at - timedelta(minutes=15)),
                                  action="move", arrivalBlocked=council.ARRIVAL_DISCREET, available=True, supplied=True)
    if phase == "closed":
        state["ended"] = "Демонстрационный сценарий завершён"
        state["resultPublished"] = True
    return state


@lru_cache(maxsize=5)
def _demo_state(phase):
    # Stable IDs across refreshes. Every projection/quote receives its own copy.
    return build_demo_state(phase)


def snapshot(state, selected_role="RC"):
    role, actor, rights = ROLES[selected_role]
    projected = engine.public_state(state, role, actor=actor, rights=rights)
    profile = {"id": "demo", "title": "Демонстрация · данные примера", "archived": False}
    if selected_role != "GUEST":
        projected["campaignInfo"] = profile
    if selected_role in {"OWNER", "GM"}:
        projected["office"] = {"tasks": [], "revisions": [], "audit": [], "archived": False}
    if selected_role == "OWNER":
        projected["members"] = []
    return {"state": projected, "role": role, "username": actor, "csrf": None,
            "version": 1, "campaign": "demo", "campaigns": [profile],
            "access": "demo:" + selected_role,
            "discord": {"enabled": False, "connected": False, "demo": True,
                        "displayName": "Демонстрация · " + selected_role,
                        "side": rights.get("side"), "gameRole": projected["access"]["gameRole"]}}


def quote_snapshot(state, selected_role, action):
    if not isinstance(action, dict) or action.get("type") not in {"commerce_plan", "commerce_order"}:
        raise PreviewError(405, READ_ONLY)
    if selected_role == "GUEST":
        raise PreviewError(403, "Выберите командирскую роль для просмотра сметы.")
    role, actor, rights = ROLES[selected_role]
    trial = deepcopy(state)
    commerce.apply(trial, action, "admin" if role in engine.GM else role, actor, rights)
    return snapshot(trial, selected_role)


def _json(data):
    return [("Content-Type", "application/json; charset=utf-8")], json.dumps(data, ensure_ascii=False).encode("utf-8")


def _html():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    head = ('<script>window.RIM_DEMO=true;</script>'
            '<link rel="stylesheet" href="/static/preview-controls.css?v=responsive-2">'
            '<script defer src="/static/preview-controls.js?v=local-demo-1"></script>')
    controls = ('<aside class="preview-controls" aria-label="Демонстрационный просмотр">'
                '<div class="preview-description"><strong>Локальная демонстрация</strong>'
                '<p>Выбор в магазине сохраняется в этом браузере. Смету можно проверить. Публикация и голосование доступны в игровой кампании.</p></div>'
                '<label for="preview-role">Смотреть как<select id="preview-role">'
                '<option value="GUEST">Гость</option><option value="RT">Боец Республики</option>'
                '<option value="RC">Командир Республики</option><option value="KT">Боец КНС</option>'
                '<option value="KC">Командир КНС</option><option value="GM">Ведущий кампании</option>'
                '<option value="OWNER">Владелец</option></select></label>'
                '<label for="preview-phase">Фаза кампании<select id="preview-phase">'
                '<option value="unconfigured">Подготовка</option><option value="scheduled">Старт в будущем</option>'
                '<option value="awaiting">Дата прошла, активации нет</option><option value="active">Игра идёт</option>'
                '<option value="closed">Завершена</option></select></label></aside>')
    return html.replace('<head>', '<head>' + head, 1).replace('<body>', '<body>' + controls, 1).encode("utf-8")


def _route(env):
    if env.get("REMOTE_ADDR") not in {"127.0.0.1", "::1"}:
        raise PreviewError(403, "Предпросмотр доступен только на этом компьютере.")
    if urlsplit("//" + env.get("HTTP_HOST", "")).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise PreviewError(403, "Откройте предпросмотр по адресу 127.0.0.1.")
    path, method = env.get("PATH_INFO", "/"), env.get("REQUEST_METHOD", "GET")
    if method not in {"GET", "HEAD"} and not (method == "POST" and path == "/api/preview"):
        raise PreviewError(405, READ_ONLY)
    if not path.startswith("/api/"):
        if path == "/":
            return [("Content-Type", "text/html; charset=utf-8")], _html()
        if not path.startswith("/static/"):
            raise PreviewError(404, "Страница отсутствует в демонстрации.")
        target = (STATIC / path[len("/static/"):]).resolve()
        if STATIC not in target.parents or not target.is_file():
            raise PreviewError(404, "Файл не найден.")
        media = "image/webp" if target.suffix == ".webp" else mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        return [("Content-Type", media)], target.read_bytes()
    query = parse_qs(env.get("QUERY_STRING", ""))
    selected_role = query.get("preview_role", ["RC"])[0]
    phase = query.get("preview_phase", ["active"])[0]
    if selected_role not in ROLES or phase not in PHASES:
        raise PreviewError(422, "Выберите роль и фазу из списка демонстрации.")
    if path == "/api/health":
        return _json({"ok": True, "mode": "demo"})
    if path not in {"/api/state", "/api/version", "/api/admin/state", "/api/preview", "/api/forecast"}:
        raise PreviewError(404, "Этот запрос отсутствует в демонстрации.")
    state = _demo_state(phase)
    if path == "/api/state":
        return _json(snapshot(state, selected_role))
    if path == "/api/version":
        role, actor, _ = ROLES[selected_role]
        return _json({"version": 1, "username": actor, "role": role, "access": "demo:" + selected_role})
    if path == "/api/admin/state":
        if selected_role != "OWNER":
            raise PreviewError(403, "Архив примера доступен в режиме владельца.")
        return _json({"game": state, "office": {"tasks": [], "audit": [], "archived": False},
                      "members": [], "campaign": {"id": "demo", "title": "Демонстрация"}, "version": 1})
    if path == "/api/forecast":
        if selected_role not in {"OWNER", "GM"}:
            raise PreviewError(403, "Прогноз примера доступен ведущему и владельцу.")
        flips = [value for value in query.get("flip", [""])[0].split(",") if value]
        return _json({"income": engine.forecast_income(state, flips), "version": 1})
    if method != "POST":
        raise PreviewError(405, "Для расчёта нужна смета.")
    if env.get("CONTENT_TYPE", "").split(";", 1)[0] != "application/json":
        raise PreviewError(415, "Нужен JSON.")
    try:
        length = int(env.get("CONTENT_LENGTH", "0"))
        if not 0 < length <= 65536:
            raise ValueError()
        body = json.loads(env["wsgi.input"].read(length))
        if not isinstance(body, dict):
            raise ValueError()
    except (ValueError, TypeError):
        raise PreviewError(400, "Некорректная смета.") from None
    return _json(quote_snapshot(state, selected_role, body.get("action")))


def application(env, start_response):
    try:
        headers, payload = _route(env)
        code = 200
    except PreviewError as exc:
        code = exc.status
        headers, payload = _json({"error": exc.message})
    except ValueError as exc:
        code = 422
        headers, payload = _json({"error": str(exc)})
    from http import HTTPStatus
    start_response(str(code) + " " + HTTPStatus(code).phrase,
                   headers + [("Cache-Control", "no-store"), ("Content-Length", str(len(payload))),
                              ("X-Content-Type-Options", "nosniff")])
    return [] if env.get("REQUEST_METHOD") == "HEAD" else [payload]


class QuietHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        if str(code).startswith("5"):
            super().log_request(code, size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8057)
    args = parser.parse_args()
    with make_server("127.0.0.1", args.port, application, server_class=LocalServer, handler_class=QuietHandler) as server:
        print(f"Демонстрация без Discord: http://127.0.0.1:{args.port}/", flush=True)
        server.serve_forever()
