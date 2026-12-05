"""Small WSGI application. Production entry point: server:application."""
import argparse
import contextlib
import getpass
import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import sqlite3
import sys
from http import HTTPStatus
from http.cookies import SimpleCookie, CookieError
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from wsgiref.simple_server import WSGIRequestHandler, make_server

import store
import discord_auth
from local_http import LocalServer

ROOT=Path(__file__).resolve().parent
STATIC=(ROOT/"static").resolve()
MAX_REQUEST=65536

class LocalRequestHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        if self.path.split("?", 1)[0] not in ("/api/discord/callback", "/api/admin/login"):
            super().log_request(code, size)


def json_response(data,status=200,headers=()):
    payload=store.pack(data).encode()
    return status,[("Content-Type","application/json; charset=utf-8"),("Cache-Control","no-store"),*headers],payload

def read_body(env):
    if env.get("CONTENT_TYPE","").split(";")[0].strip()!="application/json":
        raise store.Problem(415,"Требуется JSON.")
    try: size=int(env.get("CONTENT_LENGTH") or "0")
    except ValueError:raise store.Problem(400,"Некорректная длина запроса.")
    if not 0<size<=MAX_REQUEST:raise store.Problem(413,"Некорректный размер запроса.")
    try: obj=json.loads(env["wsgi.input"].read(size))
    except (ValueError,UnicodeError,RecursionError):raise store.Problem(400,"Некорректные данные.")
    if not isinstance(obj,dict):raise store.Problem(400,"Ожидается объект данных.")
    return obj

def session_token(env):
    jar=SimpleCookie()
    try:jar.load(env.get("HTTP_COOKIE",""))
    except CookieError:return None
    return jar["rim_session"].value if "rim_session" in jar else None

def session_cookie(token,env,clear=False):
    tls=env.get("wsgi.url_scheme")=="https" or (os.environ.get("RIM_TRUST_PROXY")=="1" and env.get("HTTP_X_FORWARDED_PROTO")=="https")
    secure="; Secure" if tls else ""
    return ("Set-Cookie",f"rim_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={0 if clear else store.SESSION_AGE}{secure}")

def file_response(path):
    if path=="/":target=STATIC/"index.html"
    elif path.startswith("/static/"):target=(STATIC/path[8:]).resolve()
    elif path=="/favicon.ico" and (STATIC/"favicon.svg").exists():target=STATIC/"favicon.svg"
    else:raise store.Problem(404,"Страница не найдена.")
    if STATIC not in target.parents or not target.is_file():raise store.Problem(404,"Файл не найден.")
    media="image/webp" if target.suffix.lower()==".webp" else (mimetypes.guess_type(str(target))[0] or "application/octet-stream")
    return 200,[("Content-Type",media+("; charset=utf-8" if media.startswith("text/") else "")),("Cache-Control","no-cache")],target.read_bytes()

def route(env):
    path,method=env["PATH_INFO"],env["REQUEST_METHOD"]
    if method not in ("GET","HEAD","POST"):raise store.Problem(405,"Метод не поддерживается.")
    if not path.startswith("/api/"):
        if method not in ("GET","HEAD"):raise store.Problem(405,"Метод не поддерживается.")
        return file_response(path)
    if path=="/api/health" and method in ("GET","HEAD"):
        with store.db() as c:c.execute("SELECT 1 FROM campaign LIMIT 1").fetchone()
        return json_response({"ok":True})
    if path in ("/api/login", "/api/admin/login"):
        raise store.Problem(404,"Only Discord sign-in is available.")
    if path=="/api/admin/state" and method not in ("GET","HEAD"):
        raise store.Problem(405,"Архив кампании доступен только для чтения.")
    c_id=parse_qs(env.get("QUERY_STRING","")).get("campaign",[store.DEFAULT])[0]
    if len(c_id)>100:raise store.Problem(400,"Некорректная кампания.")
    with store.db() as c:
        query=parse_qs(env.get("QUERY_STRING",""))
        if path in ("/api/discord/start","/api/discord/callback"):
            if method!="GET":raise store.Problem(405,"Для входа нужен переход в браузере.")
            if path.endswith("start"):return discord_auth.start(c_id)
            return discord_auth.complete(c,env,query)
        session=store.identity(c,session_token(env))
        if session and not session["name"].startswith("discord:"):
            session=None
        if session and path!="/api/logout":
            session=discord_auth.verify(session)
            if not session.get("discordAuthenticated"):
                session=None
        if path in ("/api/state", "/api/version", "/api/forecast", "/api/action", "/api/preview"):
            store.authority(c,session,c_id)
            store.settle_deadline(c,c_id)
        if method in ("GET","HEAD"):
            if path=="/api/admin/state":
                # Check owner access before any deadline write, then again in the read snapshot.
                if not session:raise store.Problem(401,"Войдите как администратор кампании.")
                store.role_check(store.authority(c,session,c_id),{"owner"})
                store.settle_deadline(c,c_id)
                c.execute("BEGIN")
                return json_response(store.admin_state(c,c_id,session))
            if path=="/api/state":
                # Consistent snapshot of campaign, role and associated records.
                c.execute("BEGIN");return json_response(store.view(c,c_id,session))
            if path=="/api/forecast":
                from engine import forecast_income
                store.role_check(store.authority(c,session,c_id),{"owner","gm","lead"})
                row=store.campaign_row(c,c_id)
                flips=parse_qs(env.get("QUERY_STRING","")).get("flip",[""])[0]
                try: income=forecast_income(json.loads(row["game"]),flips.split(",") if flips else [])
                except ValueError as exc:raise store.Problem(400,str(exc))
                return json_response({"income":income,"version":row["version"]})
            if path=="/api/version":
                store.authority(c,session,c_id)
                row=c.execute("SELECT version FROM campaign WHERE id=?",(c_id,)).fetchone()
                if not row:raise store.Problem(404,"Кампания не найдена.")
                access=discord_auth.access_key(discord_auth.context(c,c_id,session),store.authority(c,session,c_id))
                return json_response({"version":row["version"],"username":session["name"] if session else None,"access":access})
            raise store.Problem(404,"Раздел отсутствует.")
        origin=env.get("HTTP_ORIGIN")
        if origin and urlsplit(origin).netloc!=env.get("HTTP_HOST"):raise store.Problem(403,"Проверь адрес страницы.")
        body=read_body(env)
        if not session:raise store.Problem(401,"Войдите в штаб.")
        if not hmac.compare_digest(env.get("HTTP_X_CSRF_TOKEN","").encode(),session["csrf"].encode()):raise store.Problem(403,"Сессия обновилась. Перезагрузи страницу.")
        if path=="/api/discord/side":
            discord_auth.select_side(c,c_id,session,body.get("side"))
            return json_response(store.view(c,c_id,session))
        if path=="/api/logout":
            discord_auth.forget(session)
            c.execute("DELETE FROM sessions WHERE token=?",(session["token"],))
            return json_response(store.view(c,store.DEFAULT,None),headers=[session_cookie("",env,True)])
        if path in ("/api/action","/api/preview"):
            return json_response(store.command(c,c_id,session,body,preview=path=="/api/preview"))
        raise store.Problem(404,"Метод не найден.")

def application(env,start_response):
    try: status,headers,payload=route(env)
    except store.Problem as exc:status,headers,payload=json_response({"error":exc.message,"message":exc.message},exc.status)
    except sqlite3.OperationalError as exc:
        print("database:",type(exc).__name__,file=sys.stderr)
        status,headers,payload=json_response({"error":"Хранилище временно недоступно."},503)
    except Exception:
        import traceback
        traceback.print_exc()
        status,headers,payload=json_response({"error":"Не удалось обработать запрос."},500)
    headers.extend([("Content-Length",str(len(payload))),("X-Content-Type-Options","nosniff"),("Referrer-Policy","no-referrer" if env.get("PATH_INFO")=="/api/discord/callback" else "same-origin"),("X-Frame-Options","DENY"),
                    ("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")])
    start_response(f"{status} {HTTPStatus(status).phrase}",headers)
    return [b"" if env["REQUEST_METHOD"]=="HEAD" else payload]

def backup_db(target):
    source=store.DB_PATH.resolve()
    if not source.is_file():
        raise ValueError("Исходный файл базы кампании не найден.")
    out=Path(target)
    out.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(out,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        with contextlib.closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as src,contextlib.closing(sqlite3.connect(out)) as dest:
            src.execute("SELECT 1 FROM campaign LIMIT 1").fetchone()
            src.backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("Ошибка проверки копии")
    except BaseException:
        out.unlink(missing_ok=True);raise

def cli():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="cmd",required=True)
    dev=sub.add_parser("serve")
    dev.add_argument("--port",type=int,default=int(os.getenv("PORT","8057")));dev.add_argument("--host",default="127.0.0.1")
    sub.add_parser("init")
    sub.add_parser("tick",help="Обработать реальные календарные границы всех кампаний один раз")
    u=sub.add_parser("owner");u.add_argument("name");u.add_argument("--reset",action="store_true");u.add_argument("--stdin",action="store_true")
    admin=sub.add_parser("admin-code",help="Создать, заменить или отключить код администратора кампании")
    admin.add_argument("--campaign",default=store.DEFAULT)
    admin.add_argument("--name",help="Существующая локальная учётная запись; по умолчанию отдельная запись кампании")
    admin.add_argument("--reset",action="store_true",help="Заменить настроенный код и завершить сессии учётной записи")
    mode=admin.add_mutually_exclusive_group()
    mode.add_argument("--generate",action="store_true",help="Сгенерировать случайный код и показать один раз (по умолчанию)")
    mode.add_argument("--prompt",action="store_true",help="Ввести код скрыто через терминал")
    mode.add_argument("--stdin",action="store_true",help="Прочитать код из стандартного ввода, не выводя его")
    mode.add_argument("--disable",action="store_true",help="Отключить код и завершить сессии учётной записи")
    side=sub.add_parser("discord-side",help="Уточнить выбранную сторону участника с двойным допуском")
    side.add_argument("campaign");side.add_argument("discord_id");side.add_argument("side",choices=["republic","cis"])
    commander=sub.add_parser("discord-commander",help="Назначить или отозвать отдельное право CIS_COMMANDER кампании")
    commander.add_argument("campaign");commander.add_argument("discord_id");commander.add_argument("grant",choices=["on","off"])
    b=sub.add_parser("backup");b.add_argument("destination")
    ar=parser.parse_args()
    if ar.cmd=="backup":
        backup_db(ar.destination)
        print("Проверенная резервная копия сохранена.")
        return
    store.schema()
    if ar.cmd=="tick":
        with store.db() as c:
            campaigns=[r[0] for r in c.execute("SELECT id FROM campaign")]
            for cid in campaigns:store.settle_deadline(c,cid)
        print("Календарные границы обработаны.")
    if ar.cmd=="serve":
        with make_server(ar.host,ar.port,application,server_class=LocalServer,handler_class=LocalRequestHandler) as server:
            print(f"Штаб запущен на {ar.host}:{ar.port}",flush=True);server.serve_forever()
    if ar.cmd=="owner":
        pwd=sys.stdin.readline().rstrip("\r\n") if ar.stdin else getpass.getpass("Пароль (от 12 символов): ")
        with store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            store.account(c,ar.name,pwd,new=not ar.reset)
            c.execute("INSERT INTO membership VALUES(?,?,?) ON CONFLICT(campaign,name) DO UPDATE SET role=excluded.role",(store.DEFAULT,ar.name,"owner"))
            c.execute("COMMIT")
        print("Учётная запись владельца готова.")
    if ar.cmd=="admin-code":
        with store.db() as c:
            if ar.disable:
                store.disable_admin_code(c,ar.campaign)
                print("Вход по коду отключён. Сессии связанной учётной записи завершены.")
            else:
                generated=not ar.stdin and not ar.prompt
                code=(sys.stdin.readline().rstrip("\r\n") if ar.stdin else
                      getpass.getpass("Код администратора (от 12 символов): ") if ar.prompt else
                      secrets.token_urlsafe(24))
                name=store.configure_admin_code(c,ar.campaign,code,name=ar.name,reset=ar.reset)
                print("Код администратора настроен для кампании "+ar.campaign+". Учётная запись: "+name)
                if generated:
                    print("Сохраните код: он показан только сейчас.")
                    print(code)
                else:
                    print("Введённый код сохранён в виде хеша; сам код не выводится.")
    if ar.cmd=="discord-side":
        if not discord_auth.snowflake(ar.discord_id):raise ValueError("Нужен числовой Discord ID участника.")
        with store.db() as c:
            store.campaign_row(c,ar.campaign)
            name="discord:"+ar.discord_id
            if not c.execute("SELECT 1 FROM account WHERE name=?",(name,)).fetchone():
                raise ValueError("Участник должен сначала войти через Discord.")
            c.execute("BEGIN IMMEDIATE")
            discord_auth.assign_side(c,ar.campaign,name,ar.side,"server-cli")
            c.execute("COMMIT")
            print("Привязка обновлена. Членство и полномочия Discord проверяются отдельно.")
    if ar.cmd=="discord-commander":
        if not discord_auth.snowflake(ar.discord_id):raise ValueError("Нужен числовой Discord ID участника.")
        with store.db() as c:
            discord_auth.assign_commander(c,ar.campaign,"discord:"+ar.discord_id,ar.grant=="on","server-cli")
            print("Право CIS_COMMANDER обновлено; для применения требуются действующее членство КНС и выбранная сторона.")

if __name__=="__main__":
    try:cli()
    except (store.Problem,ValueError,FileExistsError) as exc:sys.exit(str(exc))
