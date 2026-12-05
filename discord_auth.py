"""OAuth2 authorization-code login and current-member checks for the two campaign guilds."""
import base64
import contextlib
import hashlib
import json
import math
import os
import re
import secrets
import sqlite3
import sys
import time
from dataclasses import dataclass
from http.cookies import SimpleCookie, CookieError
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

import store
import access

SIDES = ("republic", "cis")
AUTHORIZE = "https://discord.com/oauth2/authorize"
TOKEN = "https://discord.com/api/oauth2/token"
API = "https://discord.com/api/v10"
SCOPES = "identify guilds.members.read"


def snowflake(value):
    return isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{15,19}", value) is not None and int(value) < 2**64


@dataclass(frozen=True)
class Config:
    client: str
    secret: str
    redirect: str
    republic_guild: str
    cis_guild: str
    roles: frozenset


def config():
    env = os.environ
    role_ids = env.get("RIM_DISCORD_REPUBLIC_ROLE_IDS", "").strip()
    roles = frozenset(r.strip() for r in role_ids.split(",")) if role_ids else frozenset()
    cfg = Config(env.get("RIM_DISCORD_CLIENT_ID", ""), env.get("RIM_DISCORD_CLIENT_SECRET", ""),
                 env.get("RIM_DISCORD_REDIRECT_URI", ""), env.get("RIM_DISCORD_REPUBLIC_GUILD_ID", ""),
                 env.get("RIM_DISCORD_CIS_GUILD_ID", ""), roles)
    try:
        uri = urlsplit(cfg.redirect)
        tls = uri.scheme == "https" or uri.scheme == "http" and uri.hostname in ("localhost", "127.0.0.1", "::1")
        if (not cfg.secret or not tls or not uri.hostname or uri.username or uri.password or uri.query or uri.fragment or
            uri.path != "/api/discord/callback" or len(roles) not in (0, 4) or cfg.republic_guild == cfg.cis_guild or
            not all(snowflake(i) for i in (*roles, cfg.republic_guild, cfg.cis_guild, cfg.client))):
            return None
    except ValueError:
        return None
    return cfg


def need_config():
    cfg = config()
    if not cfg:
        raise store.Problem(503, "Вход через Discord ещё не настроен владельцем сайта.")
    return cfg


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


@contextlib.contextmanager
def grants_db():
    # SQLite online backups copy only the campaign DB. Short-lived OAuth secrets live separately.
    path = Path(str(store.DB_PATH) + ".discord-sessions")
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    os.close(fd)
    c = sqlite3.connect(path, timeout=5, isolation_level=None)
    c.row_factory = sqlite3.Row
    try:
        c.executescript("""CREATE TABLE IF NOT EXISTS flows(
          state TEXT PRIMARY KEY, nonce TEXT NOT NULL, verifier TEXT NOT NULL, campaign TEXT NOT NULL, expiry INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS grants(
          session TEXT PRIMARY KEY, bearer TEXT NOT NULL, expires INTEGER NOT NULL, display TEXT NOT NULL,
          rep INTEGER NOT NULL, cis INTEGER NOT NULL, rep_member INTEGER NOT NULL, checked INTEGER NOT NULL,
          retry INTEGER NOT NULL DEFAULT 0, problem TEXT NOT NULL DEFAULT '', cis_commander INTEGER NOT NULL DEFAULT 0);""")
        if "cis_commander" not in {r[1] for r in c.execute("PRAGMA table_info(grants)")}:
            c.execute("BEGIN IMMEDIATE")
            if "cis_commander" not in {r[1] for r in c.execute("PRAGMA table_info(grants)")}:
                c.execute("ALTER TABLE grants ADD COLUMN cis_commander INTEGER NOT NULL DEFAULT 0")
            c.execute("COMMIT")
        # The old schema retained a bearer for refresh. Keep compatibility with
        # active, verified grants but erase their no-longer-needed credentials.
        if c.execute("PRAGMA user_version").fetchone()[0] < 1:
            c.execute("PRAGMA secure_delete=ON")
            c.execute("BEGIN IMMEDIATE")
            if c.execute("PRAGMA user_version").fetchone()[0] < 1:
                c.execute("UPDATE grants SET bearer='' WHERE bearer<>''")
                c.execute("PRAGMA user_version=1")
            c.execute("COMMIT")
        yield c
    finally:
        c.close()


def clean(c, now):
    c.execute("DELETE FROM grants WHERE expires<=?", (now,))
    c.execute("DELETE FROM flows WHERE expiry<=?", (now,))


def cookie(value, cfg, ttl):
    secure = "; Secure" if cfg.redirect.startswith("https://") else ""
    return ("Set-Cookie", f"rim_discord_state={value}; Max-Age={ttl}; Path=/api/discord/callback; HttpOnly; SameSite=Lax{secure}")


def start(campaign):
    cfg = need_config()
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    now = int(time.time())
    with grants_db() as c:
        clean(c, now)
        c.execute("INSERT INTO flows VALUES(?,?,?,?,?)", (digest(state), digest(nonce), verifier, campaign, now + 600))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    args = {"client_id": cfg.client, "response_type":"code", "redirect_uri":cfg.redirect, "scope":SCOPES,
            "state":state, "code_challenge":challenge, "code_challenge_method":"S256"}
    return 302, [("Location", AUTHORIZE+"?"+urlencode(args)), ("Cache-Control","no-store"), cookie(nonce, cfg, 600)], b""


class ProviderError(Exception):
    def __init__(self, status, retry=10):
        self.status = status
        self.retry = retry


def request_json(url, *, form=None, bearer=None):
    headers = {"Accept":"application/json", "User-Agent":"OrbitalCommand/1.0"}
    body = None
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(form).encode()
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    try:
        with urlopen(Request(url, data=body, headers=headers), timeout=7) as resp:
            result = json.loads(resp.read(128*1024))
            if not isinstance(result, dict):
                raise ValueError
            return result
    except HTTPError as exc:
        waits = []
        values = [exc.headers.get("Retry-After")]
        if exc.code == 429:
            try:
                payload = json.loads(exc.read(4096))
                if isinstance(payload, dict):
                    values.append(payload.get("retry_after"))
            except (OSError, ValueError):
                pass
        for value in values:
            try:
                waits.append(min(86400, max(1, math.ceil(float(value)))))
            except (TypeError, ValueError, OverflowError):
                continue
        raise ProviderError(exc.code, max(waits, default=10)) from None
    except (URLError, OSError, ValueError):
        raise ProviderError(503) from None


def membership(cfg, bearer):
    allowed = {"repMember": False,"cisCommander":False}
    for side, guild in (("republic", cfg.republic_guild), ("cis", cfg.cis_guild)):
        try:
            member = request_json(f"{API}/users/@me/guilds/{guild}/member", bearer=bearer)
        except ProviderError as exc:
            if exc.status in (403,404):
                allowed[side] = False
                continue
            raise
        roles = member.get("roles")
        if not isinstance(roles, list) or not all(isinstance(role,str) for role in roles):
            raise ProviderError(502)
        if side == "republic":
            allowed["repMember"] = True
        # KC is a campaign-local CIS_COMMANDER grant from A. A matching guild
        # label/role, even a configured old mapping, is not that service grant.
        allowed[side] = (side == "cis" or bool(cfg.roles.intersection(roles)))
    return allowed


def complete(c, env, query):
    cfg = need_config()
    state = query.get("state", [""])[0]
    jar = SimpleCookie()
    try:
        jar.load(env.get("HTTP_COOKIE", ""))
    except CookieError:
        pass
    nonce = jar["rim_discord_state"].value if "rim_discord_state" in jar else ""
    if not state or not nonce or len(state)>128 or len(nonce)>128:
        raise store.Problem(400, "Запрос входа устарел. Начните вход через Discord ещё раз.")
    now = int(time.time())
    with grants_db() as grants:
        flow = grants.execute("DELETE FROM flows WHERE state=? AND nonce=? AND expiry>? RETURNING *",
                              (digest(state), digest(nonce), now)).fetchone()
    if not flow:
        raise store.Problem(400, "Запрос входа уже использован или устарел.")
    if query.get("error"):
        raise store.Problem(403, "Вход через Discord отменён.")
    code = query.get("code", [""])[0]
    if not code or len(code)>1024 or query.get("iss",["https://discord.com"])[0] != "https://discord.com":
        raise store.Problem(400, "Некорректный ответ на запрос входа.")
    stage="token"
    try:
        result = request_json(TOKEN, form={"client_id":cfg.client,"client_secret":cfg.secret,
                                "code":code, "code_verifier":flow["verifier"], "grant_type":"authorization_code",
                                "redirect_uri":cfg.redirect})
        bearer = result.get("access_token")
        if (not isinstance(bearer,str) or not bearer or len(bearer)>4096 or
            str(result.get("token_type")).lower()!="bearer" or
            not set(SCOPES.split()) <= set(str(result.get("scope", "")).split()) or
            type(result.get("expires_in")) is not int or result["expires_in"]<=0):
            raise ProviderError(401)
        stage="identity"
        user = request_json(API+"/users/@me", bearer=bearer)
        if not snowflake(user.get("id")) or user.get("bot"):
            raise ProviderError(401)
    except ProviderError as exc:
        print(f"Discord OAuth {stage}: {exc.status}",file=sys.stderr)
        if exc.status in (400,401,403):
            raise store.Problem(403, "Discord не подтвердил вход или разрешения. Повторите авторизацию.") from None
        raise store.Problem(503, "Discord временно недоступен для проверки членства. Попробуйте позже.") from None
    try:
        allowed=membership(cfg,bearer)
    except ProviderError as exc:
        print(f"Discord OAuth membership: {exc.status}",file=sys.stderr)
        if exc.status!=429 and exc.status<500:
            raise store.Problem(403,"Discord не подтвердил разрешение. Войдите заново.") from None
        raise store.Problem(503,"Discord временно не подтвердил членство. Попробуйте войти снова позже.") from None
    name = "discord:"+user["id"]
    display = str(user.get("global_name") or user.get("username") or name)[:80]
    session, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    expires = now + min(store.SESSION_AGE, result["expires_in"])
    token_hash = digest(session)
    with grants_db() as grants:
        clean(grants,now)
        grants.execute("INSERT INTO grants(session,bearer,expires,display,rep,cis,rep_member,checked,cis_commander) VALUES(?,?,?,?,?,?,?,?,?)",
                       (token_hash,"",expires,display,allowed["republic"],allowed["cis"],allowed["repMember"],now,False))
    c.execute("BEGIN IMMEDIATE")
    try:
        c.execute("DELETE FROM sessions WHERE expiry<=?",(now,))
        # Reserved ':' cannot be registered or reset through local-password account management.
        c.execute("INSERT OR IGNORE INTO account VALUES(?,?,?)", (name, b"", b""))
        c.execute("INSERT OR IGNORE INTO membership VALUES(?,?,?)",(store.DEFAULT,name,"player"))
        c.execute("INSERT INTO sessions(token,name,csrf,expiry) VALUES(?,?,?,?)", (token_hash,name,csrf,expires))
        campaign = flow["campaign"]
        try:
            store.authority(c, {"name":name,"eligible":allowed}, campaign)
        except store.Problem:
            campaign = store.DEFAULT
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        with grants_db() as grants:
            grants.execute("DELETE FROM grants WHERE session=?", (token_hash,))
        raise
    secure = "; Secure" if cfg.redirect.startswith("https://") else ""
    session_cookie = ("Set-Cookie",f"rim_session={session}; Max-Age={expires-now}; Path=/; HttpOnly; SameSite=Lax{secure}")
    return 303, [("Location","/?"+urlencode({"campaign":campaign})+"#hq"),("Cache-Control","no-store"),
                 cookie("",cfg,0), session_cookie], b""


def verify(session):
    """Use only the server-side Discord snapshot obtained during login."""
    if not session or not session["name"].startswith("discord:"):
        return session
    session = dict(session)
    session["eligible"] = {}
    session["discordAuthenticated"] = False
    now = int(time.time())
    if not config():
        session["discordError"]="Вход через Discord не настроен."
        return session
    with grants_db() as c:
        row = c.execute("SELECT * FROM grants WHERE session=? AND expires>? AND checked>0 AND retry=0",
                        (session["token"],now)).fetchone()
    if not row:
        session["discordError"]="Войдите через Discord."
        return session
    session["discordDisplay"] = row["display"]
    session["discordAuthenticated"] = True
    session["eligible"] = {"republic":bool(row["rep"]), "cis":bool(row["cis"]),
                           "repMember":bool(row["rep_member"]), "cisCommander":False}
    return session


def context(c,cid,session):
    connected = bool(session and session["name"].startswith("discord:"))
    eligible = session.get("eligible",{}) if connected and isinstance(session,dict) else {}
    cis_authorized=bool(connected and session["name"][8:] in store.configured_discord_cis_commander_ids())
    member = {"republic":bool(eligible.get("repMember")),"cis":bool(eligible.get("cis"))}
    assigned_republic = bool(connected and cid == store.DEFAULT and
                              session["name"][8:] in store._discord_env_ids("RIM_DISCORD_REPUBLIC_COMMANDER_IDS"))
    verified_republic = bool(assigned_republic and session.get("discordAuthenticated") and member["republic"])
    # A specific transfer requested by the campaign owner supersedes any saved
    # CIS side. It never substitutes for a verified Republic guild membership.
    available = (["republic"] if verified_republic else []) if assigned_republic else [side for side in SIDES if member[side]]
    selected = None
    if connected:
        row = c.execute("SELECT d.side FROM discord_side d JOIN discord_side_approval a ON a.campaign=d.campaign AND a.name=d.name WHERE d.campaign=? AND d.name=?", (cid,session["name"])).fetchone()
        if row:
            selected = row[0]
    if selected not in available:
        selected = None
    effective = selected or (available[0] if len(available)==1 else None)
    commander = False
    if cis_authorized and effective == "cis":
        grant = c.execute("SELECT enabled FROM discord_commander WHERE campaign=? AND name=?", (cid,session["name"])).fetchone()
        commander = grant is None or bool(grant[0])
    rights = {s:s==effective and bool(eligible.get(s) or s=="republic" and verified_republic) for s in SIDES}
    local = bool(session and not connected and store.authority(c,session,cid)!="guest")
    rights.update(repMember=effective=="republic",cisMember=effective=="cis",cisCommander=commander,CIS_COMMANDER=commander,member=bool(effective) or local)
    rights=access.scoped_rights("player",session["name"] if session else None,rights)
    return {"enabled":config() is not None,"connected":connected,"side":effective,
            "rights":rights,"gameRole":rights.get("gameRole"),"needsSide":not selected and len(available)==2,
            "displayName":session.get("discordDisplay") if connected and isinstance(session,dict) else None,
            "message":(session.get("discordError","") or ("Для доступа КМД вступите в Discord Республики и войдите на сайт заново." if assigned_republic and not verified_republic else "")) if connected and isinstance(session,dict) else ""}


def select_side(c,cid,session,side):
    raise store.Problem(403,"При двойном членстве сторону кампании назначает администратор.")


def assign_side(c,cid,name,side,administrator):
    """Called only from authenticated administrative action or local server CLI."""
    if not isinstance(name,str) or not name.startswith("discord:") or not snowflake(name[8:]) or side not in SIDES:
        raise store.Problem(400,"Укажите зарегистрированный Discord-аккаунт и сторону.")
    store.campaign_row(c,cid)
    if not c.execute("SELECT 1 FROM membership WHERE campaign=? AND name=?",(cid,name)).fetchone():
        raise store.Problem(400,"Сначала добавьте зарегистрированного участника в эту кампанию.")
    c.execute("INSERT INTO discord_side VALUES(?,?,?) ON CONFLICT(campaign,name) DO UPDATE SET side=excluded.side",(cid,name,side))
    from datetime import datetime,timezone
    c.execute("INSERT INTO discord_side_approval VALUES(?,?,?,?) ON CONFLICT(campaign,name) DO UPDATE SET approved_by=excluded.approved_by,approved_at=excluded.approved_at",
        (cid,name,administrator,datetime.now(timezone.utc).isoformat()))


def assign_commander(c,cid,name,enabled,administrator):
    """Campaign server right; current CIS membership is still required on use."""
    if not isinstance(name,str) or not name.startswith("discord:") or not snowflake(name[8:]) or type(enabled) is not bool:
        raise store.Problem(400,"Укажите зарегистрированный Discord-аккаунт и включение CIS_COMMANDER.")
    store.campaign_row(c,cid)
    if enabled and name[8:] not in store.configured_discord_cis_commander_ids():
        raise store.Problem(400,"Командование КНС доступно только назначенным Discord-аккаунтам.")
    if not c.execute("SELECT 1 FROM membership WHERE campaign=? AND name=?",(cid,name)).fetchone():
        raise store.Problem(400,"Участник должен сначала войти и быть привязан к этой кампании.")
    from datetime import datetime,timezone
    c.execute("INSERT INTO discord_commander VALUES(?,?,?,?,?) ON CONFLICT(campaign,name) DO UPDATE SET enabled=excluded.enabled,approved_by=excluded.approved_by,approved_at=excluded.approved_at",
              (cid,name,int(enabled),administrator,datetime.now(timezone.utc).isoformat()))


def forget(session):
    if session and session["name"].startswith("discord:"):
        with grants_db() as c:
            c.execute("DELETE FROM grants WHERE session=?", (session["token"],))


def access_key(view,role):
    # Role/side revocation changes the cache key on the next read, regardless of
    # the campaign version or a still-fresh Discord membership cache.
    return digest(json.dumps([role,view["side"],view["needsSide"],view["rights"],view.get("message","")],sort_keys=True))
