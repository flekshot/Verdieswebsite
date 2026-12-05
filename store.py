"""SQLite persistence, local accounts and versioned campaign commands."""
import discord_auth
from access import ActionForbidden
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path

import orders
from engine import initial_state, apply_action, public_state, upgrade_state

DB_PATH = Path(os.environ.get("RIM_DB", str(Path(__file__).parent / "var" / "campaign.sqlite3")))
DEFAULT = "sector"
ROLES = {"owner", "gm", "lead", "reviewer", "player"}
STAFF = {"owner", "gm", "lead", "reviewer"}
SESSION_AGE = 12 * 60 * 60

class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message

def pack(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

def text(value, size=256, label="Значение"):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > size:
        raise Problem(400, f"{label}: требуется текст до {size} символов.")
    return value.strip()

def schema():
    DB_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as c:
        journal = "DELETE" if os.environ.get("RIM_SQLITE_ROLLBACK_JOURNAL") == "1" else "WAL"
        c.execute(f"PRAGMA journal_mode={journal}")
        c.executescript("""
CREATE TABLE IF NOT EXISTS campaign (id TEXT PRIMARY KEY, title TEXT NOT NULL, version INTEGER NOT NULL, game TEXT NOT NULL, office TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS order_clock (campaign TEXT PRIMARY KEY REFERENCES campaign(id), due TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS account (name TEXT PRIMARY KEY COLLATE NOCASE, salt BLOB NOT NULL, digest BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS membership (campaign TEXT NOT NULL REFERENCES campaign(id), name TEXT NOT NULL REFERENCES account(name), role TEXT NOT NULL, PRIMARY KEY(campaign,name));
CREATE TABLE IF NOT EXISTS admin_access (campaign TEXT PRIMARY KEY REFERENCES campaign(id), name TEXT NOT NULL REFERENCES account(name), salt BLOB NOT NULL, digest BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, name TEXT NOT NULL REFERENCES account(name), csrf TEXT NOT NULL, expiry INTEGER NOT NULL, admin_campaign TEXT REFERENCES campaign(id));
CREATE TABLE IF NOT EXISTS discord_side (campaign TEXT NOT NULL REFERENCES campaign(id), name TEXT NOT NULL REFERENCES account(name), side TEXT NOT NULL CHECK(side IN ('republic','cis')), PRIMARY KEY(campaign,name));
CREATE TABLE IF NOT EXISTS discord_side_approval (campaign TEXT NOT NULL REFERENCES campaign(id), name TEXT NOT NULL REFERENCES account(name), approved_by TEXT NOT NULL, approved_at TEXT NOT NULL, PRIMARY KEY(campaign,name));
CREATE TABLE IF NOT EXISTS discord_commander (campaign TEXT NOT NULL REFERENCES campaign(id), name TEXT NOT NULL REFERENCES account(name), enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), approved_by TEXT NOT NULL, approved_at TEXT NOT NULL, PRIMARY KEY(campaign,name));
CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expiry);
CREATE TABLE IF NOT EXISTS receipts (campaign TEXT NOT NULL, name TEXT NOT NULL, request_id TEXT NOT NULL, payload TEXT NOT NULL, version INTEGER NOT NULL, PRIMARY KEY(campaign,name,request_id));
CREATE TABLE IF NOT EXISTS auth_attempt (peer TEXT PRIMARY KEY, started INTEGER NOT NULL, count INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS storage_version (version INTEGER PRIMARY KEY);
INSERT OR IGNORE INTO storage_version VALUES(1);
""")
        # Older code sessions did not record which campaign issued the credential.
        if "admin_campaign" not in {row["name"] for row in c.execute("PRAGMA table_info(sessions)")}:
            c.execute("BEGIN IMMEDIATE")
            if "admin_campaign" not in {row["name"] for row in c.execute("PRAGMA table_info(sessions)")}:
                c.execute("ALTER TABLE sessions ADD COLUMN admin_campaign TEXT REFERENCES campaign(id)")
                c.execute("DELETE FROM sessions WHERE name IN (SELECT name FROM admin_access)")
            c.execute("COMMIT")
        if not c.execute("SELECT 1 FROM campaign WHERE id=?", (DEFAULT,)).fetchone():
            create_campaign(c, DEFAULT, "Война за Внешнее Кольцо", first=True)

@contextlib.contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
    finally:
        conn.close()

def create_campaign(c, cid, title, first=False):
    game = initial_state()
    office = {"tasks":[],"revisions":[],"audit":[],"archived":False}
    c.execute("INSERT OR IGNORE INTO campaign VALUES(?,?,1,?,?)" if first else "INSERT INTO campaign VALUES(?,?,1,?,?)",
              (cid,title,pack(game),pack(office)))

def pwd_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 400000)

def account(c, name, password, *, new=True):
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-zА-Яа-яЁё0-9_.-]{2,48}", name):
        raise Problem(400,"Логин должен содержать от 2 до 48 букв, цифр или символов _.-.")
    if not isinstance(password,str) or not 12<=len(password)<=160:
        raise Problem(400,"Длина пароля — от 12 до 160 символов.")
    salt=secrets.token_bytes(16)
    if new:
        try:
            c.execute("INSERT INTO account VALUES(?,?,?)",(name,salt,pwd_hash(password,salt)))
        except sqlite3.IntegrityError:
            raise Problem(409,"Такой логин уже существует.")
    else:
        if not c.execute("UPDATE account SET salt=?, digest=? WHERE name=?",(salt,pwd_hash(password,salt),name)).rowcount:
            raise Problem(404,"Учётная запись не найдена.")
        c.execute("DELETE FROM sessions WHERE name=?",(name,))

def login_attempt(c, peer, now):
    """Limit one credential bucket; callers keep code and password budgets separate."""
    c.execute("BEGIN IMMEDIATE")
    try:
        c.execute("DELETE FROM auth_attempt WHERE started < ?",(now-300,))
        recent=c.execute("SELECT count FROM auth_attempt WHERE peer=?",(peer,)).fetchone()
        if recent and recent["count"]>=10:
            raise Problem(429,"Слишком много попыток входа. Повтори через пять минут.")
        c.execute("INSERT INTO auth_attempt VALUES(?,?,1) ON CONFLICT(peer) DO UPDATE SET count=count+1",(peer,now))
        c.execute("COMMIT")
    except BaseException:
        if c.in_transaction:c.execute("ROLLBACK")
        raise


def issue_session(c, name, peer, now, admin=None):
    token,csrf=secrets.token_urlsafe(32),secrets.token_urlsafe(24)
    c.execute("BEGIN IMMEDIATE")
    try:
        if admin:
            # Rotation, revocation or demotion between verification and issuance wins.
            cid, expected = admin
            current = c.execute("SELECT a.digest FROM admin_access a JOIN membership m ON m.campaign=a.campaign AND m.name=a.name WHERE a.campaign=? AND a.name=? AND m.role='owner'",
                                (cid, name)).fetchone()
            if not current or not hmac.compare_digest(current["digest"], expected):
                raise Problem(401,"Код администратора не подошёл.")
        c.execute("DELETE FROM sessions WHERE expiry<=?",(now,))
        c.execute("INSERT INTO sessions(token,name,csrf,expiry,admin_campaign) VALUES(?,?,?,?,?)",
                  (hashlib.sha256(token.encode()).hexdigest(),name,csrf,now+SESSION_AGE,admin[0] if admin else None))
        c.execute("DELETE FROM auth_attempt WHERE peer=?",(peer,))
        c.execute("COMMIT")
    except BaseException:
        if c.in_transaction:c.execute("ROLLBACK")
        raise
    return token


def login(c,name,password,peer):
    now=int(time.time())
    login_attempt(c,peer,now)
    row=c.execute("SELECT * FROM account WHERE name=?",(name,)).fetchone()
    digest=pwd_hash(password,row["salt"] if row else bytes(16))
    if not row or not hmac.compare_digest(digest,row["digest"]):
        raise Problem(401,"Логин или пароль не подошёл.")
    return issue_session(c,row["name"],peer,now)


def configure_admin_code(c, cid, code, *, name=None, reset=False):
    """Local operator setup. The code is a separate salted credential, never game data."""
    if not isinstance(code,str) or not 12<=len(code)<=160 or not code.strip():
        raise Problem(400,"Длина кода администратора — от 12 до 160 символов.")
    try:code.encode("utf-8")
    except UnicodeError:raise Problem(400,"Проверьте символы кода администратора.") from None
    if name is not None and (not isinstance(name,str) or not re.fullmatch(r"[A-Za-zА-Яа-яЁё0-9_.-]{2,48}",name)):
        raise Problem(400,"Укажите допустимое имя локальной учётной записи.")
    salt=secrets.token_bytes(16)
    digest=pwd_hash(code,salt)
    c.execute("BEGIN IMMEDIATE")
    try:
        campaign_row(c,cid)
        previous=c.execute("SELECT name FROM admin_access WHERE campaign=?",(cid,)).fetchone()
        if previous and not reset:
            raise Problem(409,"Код уже настроен. Для замены используйте --reset.")
        name=name or (previous["name"] if previous else "admin_"+hashlib.sha256(cid.encode()).hexdigest()[:16])
        existing=c.execute("SELECT name FROM account WHERE name=?",(name,)).fetchone()
        if existing:
            name=existing["name"]
        else:
            # This ordinary password is not disclosed; the separate code is the entry method.
            account(c,name,secrets.token_urlsafe(40))
        c.execute("INSERT INTO membership VALUES(?,?,?) ON CONFLICT(campaign,name) DO UPDATE SET role=excluded.role",
                  (cid,name,"owner"))
        c.execute("INSERT INTO admin_access VALUES(?,?,?,?) ON CONFLICT(campaign) DO UPDATE SET name=excluded.name,salt=excluded.salt,digest=excluded.digest",
                  (cid,name,salt,digest))
        c.execute("DELETE FROM sessions WHERE name=?",(name,))
        if previous and previous["name"]!=name:
            c.execute("DELETE FROM sessions WHERE name=?",(previous["name"],))
        c.execute("COMMIT")
        return name
    except BaseException:
        if c.in_transaction:c.execute("ROLLBACK")
        raise


def disable_admin_code(c, cid):
    c.execute("BEGIN IMMEDIATE")
    try:
        campaign_row(c,cid)
        row=c.execute("SELECT name FROM admin_access WHERE campaign=?",(cid,)).fetchone()
        if row:
            c.execute("DELETE FROM admin_access WHERE campaign=?",(cid,))
            c.execute("DELETE FROM sessions WHERE name=?",(row["name"],))
        c.execute("COMMIT")
        return bool(row)
    except BaseException:
        if c.in_transaction:c.execute("ROLLBACK")
        raise


def admin_login(c, cid, code, peer):
    now=int(time.time())
    # Neither a member password nor another campaign's code resets this budget.
    peer="admin-code:"+hashlib.sha256(cid.encode()).hexdigest()+":"+peer
    login_attempt(c,peer,now)
    if not isinstance(code,str) or len(code)>160:
        raise Problem(401,"Код администратора не подошёл.")
    try:code.encode("utf-8")
    except UnicodeError:raise Problem(401,"Код администратора не подошёл.") from None
    row=c.execute("SELECT a.name,a.salt,a.digest,m.role FROM admin_access a LEFT JOIN membership m ON m.campaign=a.campaign AND m.name=a.name WHERE a.campaign=?",(cid,)).fetchone()
    digest=pwd_hash(code,row["salt"] if row else bytes(16))
    valid=hmac.compare_digest(digest,row["digest"] if row else bytes(32))
    if not row or not valid or row["role"]!="owner":
        raise Problem(401,"Код администратора не подошёл.")
    return issue_session(c,row["name"],peer,now,admin=(cid,row["digest"]))

def identity(c, token):
    if token and len(token)<=128:
        return c.execute("SELECT * FROM sessions WHERE token=? AND expiry>?",(hashlib.sha256(token.encode()).hexdigest(),int(time.time()))).fetchone()

def campaign_row(c,cid):
    row=c.execute("SELECT * FROM campaign WHERE id=?",(cid,)).fetchone()
    if not row: raise Problem(404,"Кампания не найдена.")
    return row

def _discord_env_ids(key):
    raw = os.environ.get(key, "")
    items = tuple(item.strip() for item in raw.split(","))
    return frozenset(items) if all(discord_auth.snowflake(item) for item in items) else frozenset()


def configured_discord_cis_commander_ids():
    # The old four-account CIS list was stored under the admin key.
    # An explicit commander list overrides the migration, even when empty.
    if "RIM_DISCORD_CIS_COMMANDER_IDS" in os.environ:
        ids = _discord_env_ids("RIM_DISCORD_CIS_COMMANDER_IDS")
        return ids if len(ids) <= 4 else frozenset()
    legacy = _discord_env_ids("RIM_DISCORD_ADMIN_IDS")
    return legacy if len(legacy) == 4 else frozenset()


def configured_discord_admin_ids():
    owner = _discord_env_ids("RIM_DISCORD_OWNER_ID")
    if len(owner) != 1:
        owner = frozenset()
    explicit = "RIM_DISCORD_CAMPAIGN_ADMIN_IDS"
    if explicit in os.environ:
        # A separate, deliberate game-admin grant is not a faction promotion.
        return owner | _discord_env_ids(explicit)
    # The legacy list may only grant CIS command; it never elevates these IDs.
    return owner | (_discord_env_ids("RIM_DISCORD_ADMIN_IDS") - configured_discord_cis_commander_ids())

def discord_campaign_role(name, cid, assigned):
    """Resolve the Discord configuration and the role saved for this campaign."""
    ident = name[8:]
    if ident in configured_discord_admin_ids():
        owner = _discord_env_ids("RIM_DISCORD_OWNER_ID")
        if len(owner) == 1 and ident in owner:
            return "owner"
        if "RIM_DISCORD_CAMPAIGN_ADMIN_IDS" not in os.environ:
            return "owner"  # Preserve legacy non-commander administrators.
        if cid == DEFAULT or assigned == "gm":
            return "gm"
    return "player" if assigned in STAFF else assigned


def authority(c, session, cid):
    if session:
        if "admin_campaign" in session.keys() and session["admin_campaign"] is not None and session["admin_campaign"] != cid:
            raise Problem(403,"Код администратора действует только в выбранной кампании.")
        row=c.execute("SELECT role FROM membership WHERE campaign=? AND name=?",(cid,session["name"])).fetchone()
        role=row["role"] if row else None
        if session["name"].startswith("discord:"):
            if not isinstance(session,dict) or not session.get("eligible"):
                if cid==DEFAULT:return "guest"
                raise Problem(403,"Discord session could not be verified.")
            role=discord_campaign_role(session["name"],cid,role)
        if role:
            return role
    if cid!=DEFAULT: raise Problem(403,"Нет доступа к этой кампании.")
    return "guest"

def view(c,cid,session):
    role=authority(c,session,cid)
    row=campaign_row(c,cid)
    office=json.loads(row["office"])
    discord=discord_auth.context(c,cid,session)
    actor=session["name"] if session else None
    state=public_state(json.loads(row["game"]),role,actor=actor,rights=discord["rights"])
    profile={"id":cid, "title":row["title"], "archived":office["archived"]}
    state["campaignInfo"]=profile
    if role in STAFF:
        state["office"]=office
    if role=="owner":
        state["members"]=campaign_members(c,cid)
    campaigns=[profile]
    if session and not ("admin_campaign" in session.keys() and session["admin_campaign"]):
        campaigns=[dict(r) for r in c.execute("SELECT c.id,c.title FROM membership m JOIN campaign c ON c.id=m.campaign WHERE m.name=? ORDER BY c.title",(session["name"],))]
        if cid==DEFAULT and not any(k["id"]==DEFAULT for k in campaigns): campaigns.insert(0,profile)
    return {"discord":discord,"access":discord_auth.access_key(discord,role),"state":state,"role":role,"username":session["name"] if session else None,"csrf":session["csrf"] if session else None,"version":row["version"],"campaigns":campaigns,"campaign":cid}

def admin_state(c, cid, session):
    """Complete campaign archive, intentionally excluding all authentication tables."""
    if not session:
        raise Problem(401,"Войдите как администратор кампании.")
    role_check(authority(c,session,cid),{"owner"})
    row=campaign_row(c,cid)
    office=json.loads(row["office"])
    return {"game":json.loads(row["game"]),"office":office,
            "members":campaign_members(c,cid),
            "campaign":{"id":cid,"title":row["title"],"archived":office["archived"]},"version":row["version"]}


def campaign_members(c,cid):
    commanders = configured_discord_cis_commander_ids()
    rows = [dict(row) for row in c.execute("""SELECT m.name,m.role,
        CASE WHEN a.name IS NOT NULL THEN s.side END AS side,COALESCE(g.enabled,1) AS cisCommander
        FROM membership m LEFT JOIN discord_side s ON s.campaign=m.campaign AND s.name=m.name
        LEFT JOIN discord_side_approval a ON a.campaign=s.campaign AND a.name=s.name
        LEFT JOIN discord_commander g ON g.campaign=m.campaign AND g.name=m.name
        WHERE m.campaign=? ORDER BY m.name""",(cid,))]
    return [{**row, "role":discord_campaign_role(row["name"],cid,row["role"]),
             "cisCommander":bool(row["cisCommander"] and row["name"][8:] in commanders)}
            if row["name"].startswith("discord:") else {"name":row["name"],"role":row["role"]} for row in rows]


def index_deadline(c, cid, game, *, archived=False):
    from engine import next_deadline
    deadline=None if archived else next_deadline(game)
    if deadline:
        c.execute("INSERT INTO order_clock VALUES (?,?) ON CONFLICT(campaign) DO UPDATE SET due=excluded.due", (cid, orders.stamp(deadline)))
    else:
        c.execute("DELETE FROM order_clock WHERE campaign=?", (cid,))


def settle_deadline(c, cid):
    """One short write only if a deadline is due; simultaneous readers recheck under lock."""
    at = orders.clock()
    due = (cid, orders.stamp(at))
    sql = "SELECT 1 FROM order_clock WHERE campaign=? AND due<=?"
    if not c.execute(sql, due).fetchone():
        return
    c.execute("BEGIN IMMEDIATE")
    try:
        if c.execute(sql, due).fetchone():
            row = campaign_row(c, cid)
            from engine import settle
            game = json.loads(row["game"])
            office = json.loads(row["office"])
            if office.get("archived") or game.get("ended"):
                c.execute("DELETE FROM order_clock WHERE campaign=?", (cid,))
            else:
                upgrade_state(game)
                settle(game, at, turn_opened=lambda state, when:
                       apply_turn_revisions(state, office, num_turn(state), "Календарь", when))
                index_deadline(c, cid, game)
                c.execute("UPDATE campaign SET game=?, office=?, version=version+1 WHERE id=?", (pack(game), pack(office), cid))
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


def num_turn(game):
    return game.get("turn",{}).get("number",0)

def apply_turn_revisions(game, office, turn, author, when):
    for revision in office["revisions"]:
        if revision["status"] != "queued" or revision["turn"] != turn:
            continue
        field = revision["field"]
        if field not in game["tariffs"]:
            revision.update(status="obsolete", skippedTurn=turn,
                            outcome="Тариф удалён из текущих правил; изменение не применено.")
            office["audit"].append({"type": "revision_obsolete", "field": field, "author": author,
                                   "time": when.isoformat(timespec="seconds")})
            continue
        revision.update(old=game["tariffs"][field], status="active")
        game["tariffs"][field] = revision["value"]
        game["rulesVersion"] = revision["title"]

def role_check(role, allowed):
    if role not in allowed:raise Problem(403,"У этой роли нет права на действие.")

def office_action(c, kind, a, game, office, role, name, cid):
    from datetime import datetime, timezone
    if kind=="campaign_create":
        role_check(role,{"owner"})
        title=text(a.get("title"),90,"Название")
        new_id=secrets.token_hex(6)
        create_campaign(c,new_id,title)
        c.execute("INSERT INTO membership VALUES(?,?,?)",(new_id,name,"owner"))
    elif kind=="member_grant":
        role_check(role,{"owner"})
        target=text(a.get("name"),48,"Логин")
        target_role=a.get("role")
        if not isinstance(target_role,str) or target_role not in ROLES:raise Problem(400,"Неизвестная роль.")
        if not target.startswith("discord:") or not discord_auth.snowflake(target[8:]):
            raise Problem(400,"A Discord identity is required.")
        existing=c.execute("SELECT name FROM account WHERE name=?", (target,)).fetchone()
        if existing:
            target=existing["name"]
        else:
            raise Problem(400,"The member must first sign in with Discord.")
        if name.casefold()==target.casefold() and target_role!="owner":raise Problem(400,"Владелец не может снять собственные полномочия.")
        if discord_campaign_role(target,cid,target_role) != target_role:
            raise Problem(422,"Для этого назначения требуется соответствующий служебный допуск в конфигурации Discord.")
        c.execute("INSERT INTO membership VALUES(?,?,?) ON CONFLICT(campaign,name) DO UPDATE SET role=excluded.role",(cid,target,target_role))
    elif kind=="member_side":
        role_check(role,{"owner","gm","lead"})
        reason=text(a.get("reason"),500,"Основание назначения стороны")
        target=text(a.get("name"),48,"Discord-участник")
        discord_auth.assign_side(c,cid,target,a.get("side"),name)
        office["audit"].append({"type":"side_assignment","name":target,"side":a.get("side"),"reason":reason,"author":name})
    elif kind=="member_commander":
        role_check(role,{"owner","gm","lead"})
        reason=text(a.get("reason"),500,"Основание назначения CIS_COMMANDER")
        target=text(a.get("name"),48,"Discord-участник")
        discord_auth.assign_commander(c,cid,target,a.get("enabled"),name)
        office["audit"].append({"type":"commander_assignment","name":target,"enabled":a.get("enabled"),"reason":reason,"author":name})
    elif kind=="campaign_archive":
        role_check(role,{"owner"})
        if type(a.get("archived")) is not bool:raise Problem(400,"Укажите состояние архива.")
        office["archived"]=a["archived"]
    elif kind=="task_create":
        role_check(role,{"owner","lead","gm"})
        office["tasks"].append({"id":"T-"+str(1+len(office["tasks"])),"title":text(a.get("title"),180,"Задача"),"criteria":text(a.get("criteria"),1200,"Критерии"),"assignee":text(a.get("assignee") or name,48),"version":str(game.get("rulesVersion","v2.0")),"author":name,"status":"OPEN","report":"","history":[]})
    elif kind=="task_move":
        role_check(role,STAFF)
        item=next((v for v in office["tasks"] if v["id"]==a.get("id")),None)
        if item is None:raise Problem(404,"Поручение отсутствует.")
        status=a.get("status"); old=item["status"]
        allowed={"OPEN":["IN_PROGRESS"],"IN_PROGRESS":["REVIEW"],"REVIEW":["ACCEPTED","REVISION"],"ACCEPTED":["DONE"],"REVISION":["IN_PROGRESS"]}
        options=allowed.get(old,[])+(["BLOCKED"] if old not in ("DONE","BLOCKED") else [])
        if old=="BLOCKED":options=[item.get("previous","IN_PROGRESS")]
        if status not in options:raise Problem(409,"Этот переход статуса недоступен.")
        if status in ("ACCEPTED","REVISION","DONE") and role not in ("owner","lead"):
            raise Problem(403,"Согласование выполняет координатор или владелец.")
        if role=="reviewer" and item["assignee"].casefold()!=name.casefold():raise Problem(403,"Поручение назначено другому исполнителю.")
        report=text(a.get("report"),2000,"Комментарий")
        item.update(status=status,report=report,previous=old)
        item["history"].append({"from":old,"to":status,"author":name,"report":report})
    elif kind=="revision_queue":
        role_check(role,{"owner"})
        title=text(a.get("title"),90,"Редакция"); reason=text(a.get("reason"),1400,"Основание")
        field=text(a.get("field"),80,"Параметр")
        prices=game.get("tariffs",{})
        if not isinstance(prices,dict) or field not in prices or not isinstance(prices[field],int):raise Problem(400,"Выбери тариф текущей редакции.")
        value=a.get("value"); turn=a.get("turn")
        if type(value) is not int or not 0<=value<=1000 or type(turn) is not int or turn<=num_turn(game):raise Problem(400,"Нужны действительный тариф и будущий ход.")
        if any(i["turn"]==turn and i["field"]==field and i["status"]=="queued" for i in office["revisions"]):raise Problem(409,"На этот ход уже есть изменение данного тарифа.")
        office["revisions"].append(dict(title=title,reason=reason,field=field,value=value,turn=turn,status="queued",author=name))
    else:
        return False
    office["audit"].append({"type":kind,"author":name,"time":datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return True

def command(c,cid,session,body,preview=False):
    if not session:raise Problem(401,"Войдите в штаб.")
    action=body.get("action")
    if not isinstance(action,dict):raise Problem(400,"Требуется объект действия.")
    kind=text(action.get("type"),70,"Действие")
    version=body.get("version")
    if type(version) is not int:raise Problem(400,"Отсутствует версия данных.")
    name=session["name"]
    key=None if preview else text(body.get("request_id"),100,"Идентификатор запроса")
    # Receipts record a digest; credentials supplied for account creation never enter game data.
    from engine import player_action
    for_players=player_action(kind)
    voters={}
    if kind in ("commerce_close","commerce_confirm","commerce_pay"):
        # Read the membership granted at login from the live server-side
        # session; never accept privileges from browser JSON.
        raw=json.loads(campaign_row(c,cid)["game"])
        names=set()
        for poll in raw.get("commerce",{}).get("polls",[]):
            votes=poll.get("ballots",{})
            if isinstance(votes,dict):names.update(votes)
            elif isinstance(votes,list):names.update(v.get("actor") for v in votes if v.get("actor"))
        for voter in names:
            current=c.execute("SELECT * FROM sessions WHERE name=? AND expiry>? ORDER BY expiry DESC LIMIT 1",(voter,int(time.time()))).fetchone()
            if not current:continue
            verified=discord_auth.verify(dict(current))
            voter_role=authority(c,verified,cid)
            voters[voter]={"role":"admin" if voter_role in ("gm","lead") else voter_role,"rights":discord_auth.context(c,cid,verified)["rights"]}
    signature=hashlib.sha256(json.dumps(action,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    c.execute("BEGIN IMMEDIATE")
    try:
        role=authority(c,session,cid)
        rights=discord_auth.context(c,cid,session)["rights"]
        if voters:rights["voters"]=voters
        elif kind in ("commerce_close","commerce_confirm","commerce_pay"):rights["voters"]={}
        if for_players and role not in STAFF:
            if not any(rights.values()): raise Problem(403,"Для действия нужен подтверждённый допуск Discord выбранной стороны.")
        elif role not in STAFF:
            raise Problem(403,"Действие доступно штабу кампании.")
        if key:
            old=c.execute("SELECT payload FROM receipts WHERE campaign=? AND name=? AND request_id=?",(cid,name,key)).fetchone()
            if old:
                if old["payload"]!=signature:raise Problem(409,"Этот идентификатор уже использован.")
                result=view(c,cid,session);c.execute("ROLLBACK");return result
        row=campaign_row(c,cid)
        if row["version"]!=version:raise Problem(409,"Штаб уже обновил данные. Обнови страницу и проверь изменения.")
        game,office=upgrade_state(json.loads(row["game"])),json.loads(row["office"])
        if office["archived"] and kind!="campaign_archive":raise Problem(409,"Кампания в архиве.")
        if not office_action(c,kind,action,game,office,role,name,cid):
            if role=="reviewer" and not for_players:raise Problem(403,"Проверяющий может менять только назначенные ему поручения.")
            if kind=="end_campaign":role_check(role,{"owner"})
            if kind=="correction":role_check(role,{"owner","gm"})
            if kind=="open_turn":
                turn = num_turn(game) + int(game["turn"]["status"] == "closed")
                apply_turn_revisions(game, office, turn, name, orders.clock())
            action=dict(action, actor=name)
            try:
                game=apply_action(game,action,role,actor=name,rights=rights,turn_opened=lambda state, when:
                                  apply_turn_revisions(state, office, num_turn(state), "Календарь", when))
            except ActionForbidden as exc:raise Problem(403,str(exc))
            except ValueError as exc:raise Problem(422,str(exc))
        c.execute("UPDATE campaign SET game=?,office=?,version=version+1 WHERE id=?",(pack(game),pack(office),cid))
        index_deadline(c, cid, game, archived=office["archived"])
        if key:c.execute("INSERT INTO receipts VALUES(?,?,?,?,?)",(cid,name,key,signature,version+1))
        result=view(c,cid,session)
        c.execute("ROLLBACK" if preview else "COMMIT")
        return result
    except BaseException:
        if c.in_transaction:c.execute("ROLLBACK")
        raise
