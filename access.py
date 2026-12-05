"""LEAD-024/030: four trusted game roles, physical command and field projections.

Only the server may supply ``rights``. Neither request JSON nor a Discord role
name is a credential. An ordinary projection is a whitelist, not an admin
snapshot with a few UI buttons hidden.
"""
from copy import deepcopy
from datetime import datetime, timezone

ADMIN_ROLES = {"owner", "admin"}
SIDES = ("republic", "cis")
GAME_ROLES = {"RC": "republic", "RT": "republic", "KT": "cis", "KC": "cis"}
AUTONOMOUS_ROOTS = {"rep_army4", "rep_battalion_a", "rep_battalion_b", "rep_fleet5"}

_ROWS = [
    ("Вход и профиль", "public", "self", "own profile", "admin"),
    ("Главная панель", "member", "side publication", "published summary", "admin"),
    ("Правила и справочник", "public", "published reference", "rules, prices, topology", "admin"),
    ("Стратегическая карта", "member", "OWN or INTEL", "known control, positions, blockade", "admin"),
    ("Планеты и объекты", "member", "OWN or INTEL", "own fields or observed snapshot", "commander"),
    ("Операции и этапы захвата", "member", "side publication", "published operations", "commander"),
    ("Угрозы и срок реакции", "member", "known notice", "published warning and deadline", "commander"),
    ("Результаты боёв", "member", "side publication", "own confirmed losses, disclosed enemy facts", "admin"),
    ("История, уведомления, поиск, экспорт", "member", "source access at publication", "accessible source fields", "admin"),
    ("Главные приказы Республики", "republic", "published REPUBLIC", "published goals, rewards, progress", "rep_commander"),
    ("Вылеты и ротация пяти групп", "republic", "published REPUBLIC", "published schedule and briefing", "rep_commander"),
    ("Военный совет Республики", "republic", "RC options; R published results", "own ballot or published result", "rep_commander"),
    ("Силы Республики", "republic", "own publication", "own forces, power, maximum", "rep_commander"),
    ("Силы КНС", "cis", "own publication", "own forces, power, maximum", "cis_commander"),
    ("Приказы и направления КНС", "cis", "KC decision; KT published result", "own published actions", "cis_commander"),
    ("Разведывательная лента", "member", "side publication", "disclosed snapshot fields", "admin"),
    ("Перехваты и расшифровка", "member", "side publication", "released fragments and original observation time", "admin"),
    ("Казна, доход, расходы", "member", "own side", "own treasury and permitted ledger", "commander"),
    ("Снабжение, конвои, маршруты", "member", "OWN or INTEL", "own routes or observed segment", "commander"),
    ("Распределение партий дроидов", "cis", "KC decision", "own batches and recipients", "cis_commander"),
    ("Производство и ремонтные очереди", "member", "own permitted orders", "own production and repair", "commander"),
    ("Дипломатия и нейтральные соглашения", "member", "party to agreement", "own contract and explicit disclosures", "commander"),
    ("Оккупационные расходы Республики", "republic", "own REPUBLIC", "N, priorities, paid and unpaid", "rep_commander"),
    ("Обязательства, эвакуация, стабильность", "member", "own published or assigned", "own published commitments", "commander"),
    ("Энергоснабжение объектов", "member", "assigned operation and real access", "assigned object and permitted choices", "commander"),
    ("Командирский магазин Республики", "rep_commander", "A or RC", "REPUBLIC catalogue and permitted orders", "rep_commander"),
    ("Командирский магазин КНС", "cis_commander", "A or KC", "CIS commander catalogue and permitted orders", "cis_commander"),
    ("Общий магазин КНС", "cis", "six consumables; advisory KT vote", "six consumables and advisory result", "cis_commander"),
    ("Голосование о закупках", "member", "RC/KC ballots; RT/KT published results", "own permitted plans or published results", "commander"),
    ("Бюджет общего магазина", "cis", "A or K", "approved available limit, own requests", "cis_commander"),
    ("Заказы, оплата и доставка", "member", "own permitted records", "confirmed deliveries; proposals to commanders", "commander"),
    ("Временные и постоянные усиления", "member", "own permitted records", "own composition, slots, times, split and Pmax", "commander"),
    ("Расходники общего магазина", "cis", "KC assigns and uses", "own published stock", "cis_commander"),
    ("Полное состояние и сценарий", "admin", "A", "all campaign fields", "admin"),
    ("Исходы, публикация и корректировки", "admin", "A", "all campaign fields", "admin"),
    ("Доступ, аудит и очередь циклов", "admin", "A", "administrative records", "admin"),
    ("Служебный журнал LEAD/SUB/OBS", "admin", "A", "service documents", "admin"),
]
MODULES = [dict(id=f"SW-{i:02d}", title=row[0], audience=row[1], readCondition=row[2],
                allowedFields=row[3], writeCondition=row[4]) for i, row in enumerate(_ROWS, 1)]


def principal(role, actor=None, rights=None):
    rights = rights if isinstance(rights, dict) else {}
    # Membership and commander rights are deliberately different flags.
    members = {side for side, field in (("republic", "repMember"), ("cis", "cisMember"))
               if rights.get(field) is True}
    selected = rights.get("side")
    side = selected if selected in members else next(iter(members)) if len(members) == 1 and selected is None else None
    member = bool(actor and side)
    admin = role in ADMIN_ROLES
    rc = member and side == "republic" and (rights.get("republic") is True or rights.get("repCommander") is True)
    kc = member and side == "cis" and (rights.get("cisCommander") is True or rights.get("CIS_COMMANDER") is True)
    game_role = ("RC" if rc else "RT") if member and side == "republic" else ("KC" if kc else "KT") if member else None
    # An explicitly scoped role can reduce a grant, never manufacture one.
    declared = rights.get("gameRole", rights.get("activeRole"))
    if declared is not None:
        if declared not in GAME_ROLES or GAME_ROLES[declared] != side or declared in {"RC", "KC"} and declared != game_role:
            member, side, rc, kc, game_role = False, None, False, False, None
        elif declared in {"RT", "KT"}:
            rc, kc, game_role = False, False, declared
    return {"admin": admin, "side": side if member else None, "member": member,
            "gameRole": game_role, "activeRole": game_role,
            "republicCommander": bool(rc), "cisCommander": bool(kc), "canReadCampaign": admin or member}


def can_submit_council_proposal(role, actor=None, rights=None):
    p = principal(role, actor, rights)
    return bool(actor and (p["admin"] or p["republicCommander"]))


def _condition(name, p):
    return {"public": True, "admin": p["admin"], "member": p["member"],
            "republic": p["member"] and p["side"] == "republic",
            "cis": p["member"] and p["side"] == "cis", "cis_member": p["member"] and p["side"] == "cis",
            "rep_commander": p["republicCommander"], "cis_commander": p["cisCommander"],
            "commander": p["republicCommander"] or p["cisCommander"], "self": p["member"],
            "assigned": p["member"]}.get(name, False)


def scoped_rights(role, actor=None, rights=None):
    """All legacy modules receive the same trusted selected campaign side."""
    result=deepcopy(rights or {})
    p=principal(role,actor,result)
    result.update(side=p["side"], repMember=p["member"] and p["side"]=="republic",
                  cisMember=p["member"] and p["side"]=="cis",
                  republic=p["republicCommander"], repCommander=p["republicCommander"],
                  cis=p["cisCommander"], cisCommander=p["cisCommander"],
                  CIS_COMMANDER=p["cisCommander"], gameRole=p["gameRole"], activeRole=p["gameRole"],
                  member=p["member"])
    return result


def can_view(module, role, actor=None, rights=None):
    row = next((r for r in MODULES if r["id"] == module), None)
    if not row:
        return False
    p = principal(role, actor, rights)
    return p["admin"] or _condition(row["audience"], p)


def can_action(module, operation, role, actor=None, rights=None):
    row = next((r for r in MODULES if r["id"] == module), None)
    if not row:
        return False
    p = principal(role, actor, rights)
    if operation in {"confirm", "publish", "correct", "result", "assign_rights"}:
        return p["admin"]
    if operation == "vote":
        # Administration is not a fabricated player ballot.
        return _condition({"SW-12": "rep_commander", "SW-15": "cis_commander", "SW-28": "cis_member", "SW-26": "rep_commander",
                           "SW-27": "cis_commander", "SW-29": "commander", "SW-30": "cis_commander"}.get(module), p)
    if operation in {"view", "read"}:
        return can_view(module, role, actor, rights)
    if operation not in {"write", "propose", "request", "purchase", "use", "split", "merge", "allocate", "select"}:
        return False
    if not p["admin"] and p["gameRole"] in {None, "RT"}:
        return False
    if not p["admin"] and p["gameRole"] == "KT":
        return False

    return p["admin"] or (can_view(module, role, actor, rights) and _condition(row["writeCondition"], p))


def project(state=None, role="guest", actor=None, rights=None, at=None):
    p = principal(role, actor, rights)
    return {**p, "modules": [{**deepcopy(row), "canView": can_view(row["id"], role, actor, rights),
                             "canWrite": can_action(row["id"], "write", role, actor, rights)} for row in MODULES]}


def _unit_provenance(state):
    """Resolve only server-owned composition links, never request-side flags.

    Families, historical children and actual physical components form one
    provenance graph. A renamed part or transferred autonomous component cannot
    launder its command rights through another recipient or a purchase ID.
    """
    links, sides = {}, {}

    def node(ident, side=None):
        if not isinstance(ident, str) or not ident:
            return None
        links.setdefault(ident, set())
        if side in SIDES:
            sides.setdefault(ident, set()).add(side)
        return ident

    def link(left, right):
        left, right = node(left), node(right)
        if left and right:
            links[left].add(right)
            links[right].add(left)

    data = state.get("formations", {})
    for ident, origin in data.get("componentOrigins", {}).items():
        link(ident, origin)
    for ident, family in data.get("families", {}).items():
        node(ident, family.get("side"))
        for field in ("children", "priorChildren"):
            for child in family.get(field, []):
                link(ident, child)
        for field in ("parentId", "rootId", "originFamily"):
            link(ident, family.get(field))
    for collection in (data.get("units", {}), state.get("council", {}).get("units", {})):
        for ident, unit in collection.items():
            node(ident, unit.get("side"))
            for field in ("family", "parentId", "rootId", "originFamily"):
                link(ident, unit.get(field))
            for field in ("roster", "healthComponents", "components"):
                for component in unit.get(field, []):
                    if isinstance(component, str):
                        link(ident, component)
                    elif isinstance(component, dict):
                        component_id = component.get("id")
                        link(ident, component_id)
                        for physical in component.get("physicalIds", []):
                            link(component_id or ident, physical)
                        for parent in ("family", "parentId", "originFamily"):
                            link(component_id or ident, component.get(parent))
    for ident, row in data.get("reservations", {}).items():
        # Released/lost components keep provenance, but do not taint an unrelated
        # current recipient merely because an old package was once delivered.
        if row.get("status") in {"released", "expired"}:
            continue
        node(ident)
        for field in ("recipient", "family", "originFamily"):
            link(ident, row.get(field))
        for physical in row.get("physicalIds", []):
            link(ident, physical)
        for transfer in row.get("transfers", []):
            for field in ("from", "to"):
                link(ident, transfer.get(field))
    for group in state.get("strategy", {}).get("groups", []):
        node(group.get("id"), group.get("side"))
        for field in ("family", "parentId", "rootId", "originFamily"):
            link(group.get("id"), group.get(field))
    for collection in (state.get("commerce", {}).get("assets", {}), state.get("features", {}).get("assets", {})):
        for ident, asset in collection.items():
            node(ident, asset.get("side"))
            for field in ("recipient", "family", "parentId", "originFamily", "physicalId"):
                link(ident, asset.get(field))
    known = set(links)
    # These are accepted server roots, not names supplied by a client.
    for ident in AUTONOMOUS_ROOTS:
        node(ident, "republic")
    link("rep_army4", "rep_battalion_a")
    link("rep_army4", "rep_battalion_b")
    return links, sides, known


def _connected_units(state, unit):
    ident = unit.get("id") if isinstance(unit, dict) else unit
    if not isinstance(ident, str):
        return set(), set()
    links, sides, known = _unit_provenance(state)
    if ident not in known:
        return set(), set()
    found, pending = set(), [ident]
    while pending:
        current = pending.pop()
        if current in found:
            continue
        found.add(current)
        pending.extend(links[current] - found)
    return found, {side for key in found for side in sides.get(key, set())}


def purchased_autonomous_roots(state):
    roots={g['id'] for g in state.get('strategy',{}).get('groups',[]) if g.get('side')=='republic'}
    for collection in (state.get('formations',{}).get('families',{}),state.get('council',{}).get('units',{})):
        roots.update(uid for uid,row in collection.items() if row.get('commandMode')=='PURCHASED_AUTONOMOUS_GROUP')
    return roots


def is_autonomous_unit(state, unit):
    connected, _ = _connected_units(state, unit)
    return bool(connected & (AUTONOMOUS_ROOTS | purchased_autonomous_roots(state)))


def can_command_unit(state, unit, role, actor=None, rights=None):
    connected, sides = _connected_units(state, unit)
    if not connected:return False
    p = principal(role, actor, rights)
    if p['admin']:return True
    if sides != {p['side']}:return False
    return bool(p['cisCommander'] or p['republicCommander'] and not is_autonomous_unit(state,unit))


def can_procure_unit(state, unit, role, actor=None, rights=None):
    p=principal(role,actor,rights)
    if p['admin']:return True
    if can_command_unit(state,unit,role,actor,rights):return True
    connected,sides=_connected_units(state,unit)
    if not p['republicCommander'] or sides!={'republic'} or connected & AUTONOMOUS_ROOTS:return False
    roots=connected & purchased_autonomous_roots(state)
    if len(roots)!=1:return False
    root=next(iter(roots));family=state.get('formations',{}).get('families',{}).get(root,{})
    physical=state.get('council',{}).get('units',{}).get(root,{})
    if family.get('split') or unit!=root or physical.get('inBattle') or physical.get('status') in {'transit','battle','combat','destroyed','closed'}:return False
    planet=next((x for x in state.get('planets',[]) if x['id']==physical.get('planet')),None)
    base=physical.get('homeBase') or next((g.get('source') for g in state.get('strategy',{}).get('groups',[]) if g['id']==root),None)
    return bool(planet and planet.get('id')==base and planet.get('owner')=='republic' and planet.get('supplied') and not planet.get('blocked')
                and (physical.get('deploymentCount')==0 or physical.get('systemReturnedAt')))


def _field_access(state, action, actor, p, at):
    if not (p["republicCommander"] or p["cisCommander"]):
        return False
    world = next((row for row in state.get("planets", []) if row.get("id") == action.get("planet")), None)
    stage = action.get("stage")
    if not world or type(stage) is not int or not 0 <= stage < len(world.get("stages", [])):
        return False
    obj = world["stages"][stage]
    for field in ("unit", "recipient", "targetUnit"):
        if action.get(field) and not can_command_unit(state, action[field], "player", actor,
                {"side": p["side"], "repMember": p["side"] == "republic", "cisMember": p["side"] == "cis",
                 "republic": p["republicCommander"], "cisCommander": p["cisCommander"]}):
            return False
    if action.get("type") == "field_power_select":
        mode = state.get("fieldwork", {}).get("power", {}).get(f"{world['id']}/{stage}", {})
        if mode.get("side") != p["side"]:
            return False
        for field in ("unit", "recipient", "targetUnit"):
            if mode.get(field) and not can_command_unit(state, mode[field], "player", actor,
                    {"repMember": p["side"] == "republic", "cisMember": p["side"] == "cis",
                     "republic": p["republicCommander"], "cisCommander": p["cisCommander"]}):
                return False
    if obj.get("owner") == p["side"]:
        return True
    operation = next((row for row in state.get("operations", []) if row.get("id") == action.get("operation")), {})
    if operation.get("planet") != world["id"] or operation.get("side", "republic") != p["side"] or operation.get("status") != "active":
        return False
    when = stamp(at) or datetime.now(timezone.utc)
    return any(a.get("actor") == actor and a.get("side") == p["side"] and action.get("operation") in a.get("operations", [])
               and stamp(a.get("startsAt")) and stamp(a.get("endsAt")) and stamp(a["startsAt"]) <= when < stamp(a["endsAt"])
               and (not a.get("recipient") or can_command_unit(state, a["recipient"], "player", actor,
                    {"repMember": p["side"] == "republic", "cisMember": p["side"] == "cis",
                     "republic": p["republicCommander"], "cisCommander": p["cisCommander"]}))
               for a in state.get("commerce", {}).get("assignments", {}).values())


def _feature_action_access(state, action, role, actor, rights, at):
    p = principal(role, actor, rights)
    if not (p["republicCommander"] or p["cisCommander"]) or action.get("side", p["side"]) != p["side"]:
        return False
    kind = action.get("type")
    if kind == "feature_priority":
        planets = action.get("planets")
        return p["republicCommander"] and isinstance(planets, list) and all(
            any(world.get("id") == ident and world.get("originalOwner") == "neutral" and world.get("owner") == "republic"
                for world in state.get("planets", [])) for ident in planets)
    world = next((row for row in state.get("planets", []) if row.get("id") == action.get("planet")), {})
    if kind == "feature_upkeep":
        return p["republicCommander"] and world.get("owner") == "republic" and world.get("originalOwner") == "neutral"
    # These branches currently record discoveries/physical movement from a
    # supplied confirmation. Those facts remain a service action.
    if action.get("effect") in {"watch", "withdraw"}:
        return False
    import planet_features
    if not planet_features.access(state, action.get("planet"), p["side"], stamp(at) or datetime.now(timezone.utc)):
        return False
    for field in ("unit", "recipient", "asset", "transport"):
        if action.get(field) and not can_command_unit(state, action[field], role, actor, rights):
            return False
    return True


class ActionForbidden(ValueError):
    """The current campaign role cannot submit this command."""


def command_guard(state, action, role, actor=None, rights=None, at=None):
    """Coarse command boundary; the owning module still validates every ID."""
    p=principal(role,actor,rights)
    if p["admin"]:return True
    kind=action.get("type") if isinstance(action,dict) else None
    allowed=False
    if p["member"] and p["gameRole"] not in {"RT","KT"}:
        if kind=="commerce_plan":
            side=action.get("side",p["side"])
            allowed=side==p["side"] and (p["republicCommander"] or p["cisCommander"])
        elif kind in {"commerce_order","commerce_use"}:
            allowed=p["cisCommander"]
        elif kind=="commerce_vote":
            poll=next((x for x in state.get("commerce",{}).get("polls",[]) if x.get("id")==action.get("id")),{})
            allowed=poll.get("side")==p["side"] and (p["republicCommander"] or p["cisCommander"])
        elif kind=="council_recon":
            allowed=(p["republicCommander"] or p["cisCommander"]) and action.get("side",p["side"])==p["side"]
        elif kind=="council_proposal":
            allowed=can_submit_council_proposal(role,actor,rights) and action.get("side","republic")=="republic"
        elif kind=="council_vote":
            council_state=state.get("council",{})
            polls=list(council_state.get("polls",[]))
            if council_state.get("units"):
                import council
                polls.extend(council.recurring(state,council_state,stamp(at) or council.clock()))
            poll=next((x for x in polls if x.get("id")==action.get("poll",action.get("id"))),{})
            allowed=poll.get("side")==p["side"] and (p["cisCommander"] or p["republicCommander"])
            allowed=allowed and not is_autonomous_unit(state,poll.get("unit")) and not poll.get("needsAuthorityReview")
        elif kind in {"formation_split_request","formation_merge_request","combat_retreat","combat_resume",
                      "council_order","council_clear_order","council_recall"}:
            allowed=can_command_unit(state,action.get("unit"),role,actor,rights)
        elif kind in {"military_task", "military_evacuation"}:
            allowed=action.get("side",p["side"])==p["side"] and can_command_unit(state,action.get("unit"),role,actor,rights)
        elif kind in {"feature_use", "feature_priority", "feature_upkeep"}:
            allowed=_feature_action_access(state,action,role,actor,rights,at)
        elif kind=="edit_operation":
            operation=next((row for row in state.get("operations",[]) if row.get("id")==action.get("id")),{})
            allowed=can_edit_operation(state,operation,role,actor,rights) and action.get("army",operation.get("army"))=="5"
        elif kind in {"create_operation", "start_operation", "cancel_operation", "set_operation_bonus"}:
            operation=action if kind=="create_operation" else next((row for row in state.get("operations",[]) if row.get("id")==action.get("id")),{})
            army=operation.get("army", "5" if operation.get("stage") in (0,1) else "4")
            allowed=p["republicCommander"] and operation.get("side","republic")=="republic" and army=="5" and can_command_unit(state,"rep_army5",role,actor,rights)
            if kind=="cancel_operation":
                allowed=allowed and operation.get("status") in {"draft","published"}
        elif kind=="field_allocate":allowed=p["cisCommander"]
        elif kind=="front_response":
            when=stamp(at) or datetime.now(timezone.utc)
            threat=next((x for x in state.get("frontline",{}).get("threats",[]) if x.get("id")==action.get("id")),{})
            allowed=p["republicCommander"] and (not action.get("unit") or can_command_unit(state,action.get("unit"),role,actor,rights)) and any(scope in {"public","republic"} and stamp(notice.get("at")) and stamp(notice["at"])<=when
                        for scope,notice in threat.get("disclosed",{}).items())
        elif kind in {"field_promise","field_power_select"}:
            allowed=_field_access(state,action,actor,p,at)
    if isinstance(kind,str) and kind.startswith(('industry_','logistics_')):
        allowed=bool(p['republicCommander'] or p['cisCommander'])
    if kind=="advisory_vote":allowed=p["gameRole"]=="KT"
    elif kind in {"advisory_open","advisory_close","advisory_execute"}:allowed=p["cisCommander"]
    if not allowed:raise ActionForbidden("У текущего участника нет права на это действие кампании.")
    return True


def stamp(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    try:
        v = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v
    except (ValueError, TypeError):
        return None


def _pick(row, keys):
    return {k: deepcopy(row[k]) for k in keys if k in row}


_PRIVATE = {"privateNote", "private", "scenario", "scenarioDraft", "hiddenPlan", "futurePlan", "secret",
            "ballots", "_priorDone", "_priorResults", "_broken", "raw", "audit", "authorRights", "voters"}


def can_edit_operation(state, operation, role, actor=None, rights=None):
    if operation.get("status") != "draft":
        return False
    p = principal(role, actor, rights)
    return p["admin"] or (p["republicCommander"] and operation.get("side","republic") == "republic"
                          and operation.get("army") == "5" and not operation.get("scenarioDraft")
                          and not operation.get("unpublished") and not operation.get("private")
                          and can_command_unit(state,"rep_army5",role,actor,rights))


def clean_record(value):
    if isinstance(value, dict):
        return {k: clean_record(v) for k, v in value.items() if k not in _PRIVATE and not k.startswith("_")}
    if isinstance(value, list):
        return [clean_record(v) for v in value]
    return deepcopy(value)


def _event(row,side):
    result=_pick(row,("id","at","time","publishedAt","observedAt","scope","side","text","reason","title","type","kind",
                      "amount","balance","author","planet","planetIds","turn","number","report","source","certainty"))
    for key in ("treasury","income","inventory","balances"):
        value=row.get(key)
        if isinstance(value,dict) and side in value:result[key]={side:deepcopy(value[side])}
    # Do not export a full historic world snapshot merely because its summary
    # title was published. Only explicitly released snapshot fields are included.
    snapshot=row.get("snapshot")
    if isinstance(snapshot,dict) and isinstance(row.get("allowedFields"),list):
        result["snapshot"]=clean_record(_pick(snapshot,[k for k in row["allowedFields"] if k not in _PRIVATE]))
    return result


def _published(row, side, at, own=False):
    if not isinstance(row, dict) or row.get("status") == "draft" or row.get("private") is True or row.get("unpublished") or row.get("scenarioDraft"):
        return False
    scope = row.get("scope", row.get("side"))
    audiences = row.get("audience", [])
    declared = scope in {side, "public"} or side in audiences or "public" in audiences
    if not declared and not own:
        return False
    publication = stamp(row.get("publishedAt", row.get("releasedAt")))
    if publication and at and publication > at:
        return False
    was_published = row.get("status") == "cancelled" and row.get("unpublished") is False
    return row.get("published") is True or row.get("status") in {"published", "active", "done", "resolved", "completed"} or was_published or declared


def _disclosures(raw, side, at, entity, ident):
    result = {}
    for row in raw.get("publications", []):
        if row.get("entityType") != entity or row.get("entityId") != ident or not _published(row, side, at):
            continue
        published = stamp(row.get("publishedAt"))
        expires = stamp(row.get("expiresAt"))
        if not published or published > at or expires and at >= expires:
            continue
        snapshot = row.get("snapshot", {})
        # Only explicitly released fields, never a lookup against current enemy state.
        for field in row.get("allowedFields", []):
            if field in snapshot and field not in _PRIVATE:
                if field in {"defense","defenseTotal","defenseKnowledge","militaryFeatures"}:
                    observed=stamp(row.get("observedAt"))
                    if not observed or not 0<=(at-observed).total_seconds()<72*3600:continue
                result[field] = clean_record(snapshot[field])
    return result


_WORLD = {"id", "name", "description", "owner", "originalOwner", "isNeutral", "base", "defense", "defenseTotal",
          "defenseKnowledge", "stability", "difficulty", "bonus", "productionIndex", "blocked", "restored", "handedOver",
          "economicBonus", "economicBase", "economicGate", "supplyStock", "development", "handoverReason", "garrison", "supplied", "supplyPath", "progress", "status", "productionActive", "income",
          "supplyReason", "supplyProvisional", "templateIncome", "control", "controlLabel", "stages", "occupation", "occupationStatus", "originalNeutral", "lore", "loreVersion"}
_STAGE = {"name", "owner", "working", "destroyed", "attempts", "control", "controlLabel", "typeLabel"}
_OP = {"id", "title", "side", "planet", "stage", "kind", "status", "briefing", "primaryGoal", "additionalGoal", "group",
       "created", "started", "finished", "createdAt", "startedAt", "finishedAt", "publishedAt", "report", "outcome",
       "cost", "achieved", "additionalAchieved", "losses", "effects",
       "army", "members", "emergency", "extraGoal", "turn", "costError", "landingCorridor", "canEditDraft"}


def _public_republic_hq():
    # The public chart is the published starting scenario, not the live campaign.
    from seed import WORLDS, NEUTRALS, EDGES
    planets = [{"id": row[0], "name": row[1], "control": row[2]} for row in WORLDS]
    planets += [{"id": row[0], "name": row[1], "control": "neutral"} for row in NEUTRALS]
    return {"perspective": "republic", "focus": "orto-plutonia", "planets": planets,
            "edges": [list(edge) for edge in EDGES]}


def filter_state(raw, projected, role="guest", actor=None, rights=None, at=None):
    """Return the role's data, including counts, without current foreign fields.

    ``projected`` may be the legacy engine projection. This final boundary must
    also protect exports and search, not just the main HTML response.
    """
    p = principal(role, actor, rights)
    permissions = project(raw, role, actor, rights, at)
    if p["admin"]:
        return {**deepcopy(projected), "access": permissions}
    reference = _pick(projected, ("rulesVersion", "assetNames", "tariffs", "catalog", "edges"))
    if not p["member"]:
        public_hq = _public_republic_hq()
        reference["edges"] = deepcopy(public_hq["edges"])
        return {"rulesVersion": projected.get("rulesVersion"), "reference": reference, "access": permissions,
                "publicHq": public_hq}
    at = stamp(at) or datetime.now(timezone.utc)
    side = p["side"]
    out = _pick(projected, ("title", "rulesVersion", "assetNames", "tariffs", "catalog", "edges"))
    out.update(access=permissions, reference=reference)
    if p['gameRole']=='KT':
        consumable_prices={'ammo':2,'energy':2,'droid_repair':2,'engineering':3,'relay':2,'evacuation':2}
        out['tariffs']=deepcopy(consumable_prices);reference['tariffs']=deepcopy(consumable_prices)

    # Public calendar counts are allowed; internal economic jobs and audit are not.
    out["turn"] = _pick(projected.get("turn", {}), ("number", "status", "used", "openedAt", "closedAt"))
    if "cadence" in projected:
        out["cadence"] = _pick(projected["cadence"], ("active", "status", "needsT0", "slots", "nextAt", "anchor", "now", "day", "dayNumber", "cisCycle", "republicCycle", "flightCycle", "nextCisAt", "nextRepublicAt", "nextFlightAt"))
    for key in ("treasury", "income", "inventory"):
        out[key] = {side: deepcopy(projected[key][side])} if side in projected.get(key, {}) else {}
    planets = []
    for world in projected.get("planets", []):
        if world.get("owner") == side:
            row = _pick(world, _WORLD)
            row["stages"] = [_pick(s, _STAGE) for s in world.get("stages", [])]
        else:
            row = _pick(world, ("id", "name", "description", "isNeutral", "originalOwner", "lore", "loreVersion"))
            row.update(owner=None, control="unknown", controlLabel="Нет подтверждённых сведений", defense=None,
                       defenseTotal=None, defenseKnowledge={"known": False, "stale": False}, stages=[])
            known = world.get("defenseKnowledge", {})
            if not known.get("own"):
                observed = stamp(known.get("observedAt"))
                if observed and observed <= at:
                    # The observation remains historical evidence after its
                    # current military values expire. Publication never moves
                    # the original observation time forward.
                    stale = (at-observed).total_seconds() >= 72*3600
                    safe = _pick(known, ("known", "stale", "own", "observedTurn", "age", "ageHours", "observedAt", "expiresAt", "source", "base", "total", "extra", "legacy"))
                    safe.update(stale=stale, known=bool(known.get("known")) and not stale)
                    if stale:
                        safe.update(base=None, total=None, extra=None)
                    row.update(defense=safe.get("base"), defenseTotal=safe.get("total"), defenseKnowledge=safe)
                    if safe["known"]:
                        observation=next((r for r in projected.get("defense",{}).get("observations",[])
                            if r.get("planet")==world["id"] and stamp(r.get("observedAt",r.get("at")))==observed
                            and any(pub.get("scope") in {side,"public"} and stamp(pub.get("at")) and stamp(pub["at"])<=at
                                    for pub in r.get("publications",[]))),None)
                        if observation:
                            snapshot=observation.get("map",{})
                            row.update(owner=observation.get("owner"),garrison=observation.get("garrison"),
                                       controlLabel=snapshot.get("control",row["controlLabel"]))
                            for field in ("blocked","supplied"):
                                if field in snapshot:row[field]=deepcopy(snapshot[field])
                            row["stages"]=[dict(name=obj.get("name"),controlLabel=obj.get("control"),
                                                working=obj.get("condition")=="Работает",destroyed=obj.get("condition")=="Уничтожен")
                                           for obj in snapshot.get("objects",[])]
            row.update(_disclosures(raw, side, at, "planet", world["id"]))
        planets.append(row)
    out["planets"] = planets
    out["operations"] = [_pick(r, _OP) for r in projected.get("operations", [])
                         if r.get("side", "republic") == side and (_published(r, side, at, own=True) or
                         (p["republicCommander"] and r.get("army")=="5" and r.get("status")=="draft"
                          and not r.get("scenarioDraft")))]
    editable_reasons = {r["id"]: r.get("reason", "") for r in projected.get("operations", []) if r.get("canEditDraft")}
    for operation in out["operations"]:
        if operation["id"] in editable_reasons:
            operation["reason"] = editable_reasons[operation["id"]]
        if "losses" in operation:
            operation["losses"] = [_pick(loss, ("side", "item", "count", "status"))
                                   for loss in operation["losses"] if _published(loss, side, at)]
    visible_operations = {r["id"] for r in out["operations"] if r.get("status") != "draft"}
    released_intel = {r["id"] for r in raw.get("initiative", []) if r.get("revealed") is True}
    for stream in ("history", "ledger", "intelligence", "summaries"):
        out[stream] = []
        for row in projected.get(stream, []):
            # Defense and commerce mark own-side audit entries private to the public,
            # and record the owning faction as their explicit publication scope.
            if stream in {"history", "ledger"} and row.get("private") is True and row.get("scope") == side and row.get("side", side) == side:
                row = {**row, "private": False}
            # Original flight history uses an operation reference rather than a scope.
            # Early intel rows are created when the Republic discovers a CIS initiative.
            if not any(key in row for key in ("scope", "audience", "side")):
                flight = (stream == "history" and row.get("kind") in {"briefing", "operation", "result", "world"}
                          and row.get("ref") in visible_operations)
                intel = stream == "intelligence" and side == "republic" and row.get("id") in released_intel
                if flight or intel:
                    row = {**row, "scope": side}
            if _published(row, side, at):
                event = _event(row,side)
                if row.get("ref") in visible_operations and (stream == "ledger" or
                        stream == "history" and row.get("kind") in {"briefing", "operation", "result", "world"}):
                    event["operationId"] = row["ref"]
                out[stream].append(event)
    out["briefing"] = "Показаны только разрешённые сведения вашей стороны."
    out["blockedEdges"] = []  # Current foreign blockades require explicit observation.
    out["ended"] = bool(projected.get("ended"))
    out["endings"] = []
    out["effects"] = [clean_record(r) for r in projected.get("effects", []) if isinstance(r, dict) and _published(r, side, at)]
    out["agreements"] = [clean_record(r) for r in projected.get("agreements", []) if isinstance(r, dict) and r.get("side") == side]
    if side == "republic":
        for key in ("groups", "rotation", "flightCalendar"):
            if key in projected:
                out[key] = clean_record(projected[key])
        out["majorOrders"] = [clean_record(r) for r in projected.get("majorOrders", []) if _published(r, side, at, own=True)]
    else:
        out.update(groups=[], rotation={}, majorOrders=[])
    council = projected.get("council", {})
    own_units = {}
    for ident, unit in council.get("units", {}).items():
        if unit.get("side") != side:
            continue
        own_units[ident] = _pick(unit, ("id", "name", "side", "kind", "planet", "objective", "at", "available", "supplied",
                                      "status", "family", "parent", "children", "currentPower", "maxPower", "split", "slots",
                                      "order", "readyAt", "lastSlot", "blockReason", "canCommand", "autonomous", "engineeringLock", "militaryTask"))
        if unit.get("status") == "transit" and not unit.get("sighting"):
            # This is the side's own route; council.project already sanitises
            # the arrival explanation for members before this final filter.
            own_units[ident].update(_pick(unit, ("origin", "departedAt", "arrivalBlocked", "route")))
        if unit.get("published") is True:
            own_units[ident].update(_pick(unit, ("task", "action")))
    commander = p["republicCommander"] or p["cisCommander"]
    for module in ("logistics","industry","governance","reserve"):
        if module in projected:out[module]=deepcopy(projected[module])
    polls = []
    for row in council.get("polls", []):
        if row.get("side") != side or stamp(row.get("start")) and stamp(row["start"]) > at:
            continue
        if commander or side == "cis":
            polls.append(clean_record(row))
        elif row.get("decision") and row.get("closed"):
            result=_pick(row, ("id", "unit", "side", "decision", "closed", "end"))
            selected=row["decision"].get("option") if isinstance(row["decision"],dict) else row["decision"]
            chosen=next((x for x in row.get("options",[]) if x.get("id")==selected),None)
            result["options"]=[_pick(chosen,("id","planet","task","action"))] if chosen else []
            polls.append(result)
    reports = []
    for report in council.get("reports", []):
        releases = []
        for release in report.get("releases", []):
            published = stamp(release.get("at"))
            if published and published <= at and _published(release, side, at):
                releases.append(_pick(release, ("id", "at", "observedAt", "scope", "certainty", "status",
                                                "type", "planet", "unit", "stage", "source", "text", "unknown", "impact")))
        if releases:
            reports.append({"id": report["id"], "releases": releases})
    out["council"] = {"staff": False, "rights": [side] if commander else [], "units": own_units,
                      "polls": polls, "reports": reports, "canRecon": bool(commander and council.get("canRecon"))}
    if p["republicCommander"]:
        out["council"]["canSubmitProposal"] = bool(council.get("canSubmitProposal"))
        if out["council"]["canSubmitProposal"]:
            out["council"]["proposalUnit"] = council["proposalUnit"]
        out["council"]["proposals"] = [
            _pick(row, ("id", "unit", "side", "title", "text", "at", "status"))
            for row in council.get("proposals", []) if row.get("side") == "republic"
            and stamp(row.get("at")) and stamp(row["at"]) <= at
        ]
    for key in ("standingOrders","autonomousHistory","pendingBattles"):
        out["council"][key]=[clean_record(r) for r in council.get(key,[]) if r.get("side")==side or r.get("unit") in own_units]
    if side == "republic" and "daily" in council:
        out["council"]["daily"] = deepcopy(council["daily"])
    if side == "cis" and "cisCycle" in council:
        out["council"]["cisCycle"] = deepcopy(council["cisCycle"])
    strategy = projected.get("strategy", {})
    out["strategy"] = _pick(strategy, ("groupCosts", "compositions", "prices"))
    out["strategy"]["staff"] = False
    for key in ("groups", "purchases", "agreements", "temporary", "disruptions", "events", "grants", "bonuses"):
        rows = strategy.get(key, [])
        out["strategy"][key] = [clean_record(r) for r in rows if r.get("side", r.get("scope")) == side
                               and r.get("status") != "draft" and not r.get("scenarioDraft")]
    for group in raw.get("strategy",{}).get("groups",[]):
        if group.get("side")==side:continue
        for release in group.get("releases",[]):
            observed=stamp(release.get("at"))
            if release.get("scope") not in {side,"public"} or not observed or observed>at:continue
            snapshot=_pick(release.get("snapshot",{}),("id","title","side","tier","planet","stage","status","composition","remaining","outcome","report","effects"))
            out["intelligence"].append(dict(id="group-release:"+group["id"]+":"+release["at"],scope=side,source="group",
                text="Опубликованное наблюдение: "+str(snapshot.get("title","Отдельная группа")),observedAt=release["at"],publishedAt=release["at"],snapshot=snapshot))
    defense = projected.get("defense", {})
    observations = []
    for record in defense.get("observations", []):
        publications = [_pick(pub, ("scope", "at")) for pub in record.get("publications", [])
                        if pub.get("scope") in {side, "public"} and stamp(pub.get("at")) and stamp(pub["at"]) <= at]
        observed = stamp(record.get("observedAt", record.get("at")))
        if not publications or not observed or observed > at:
            continue
        row = _pick(record, ("id", "planet", "owner", "at", "observedAt", "expiresAt", "ageHours", "age", "stale",
                             "observedTurn", "source", "base", "total", "extra", "garrison", "features", "map", "combat", "v30Snapshot"))
        row["publications"] = publications
        if (at-observed).total_seconds()>=72*3600:row.pop("v30Snapshot",None)
        observations.append(row)
    out["defense"] = {"staff": False, "upgradeCosts": deepcopy(defense.get("upgradeCosts", {})),
                      "observations": observations}
    front = projected.get("frontline", {})
    visible_threats = []
    for r in front.get("threats", []):
        source = next((t for t in raw.get("frontline", {}).get("threats", []) if t.get("id") == r.get("id")), {})
        disclosed = any(scope in {side, "public"} and stamp(notice.get("at")) and stamp(notice["at"]) <= at
                        for scope, notice in source.get("disclosed", {}).items())
        if not disclosed and not _published(r, side, at):
            continue
        visible_threats.append(_pick(r, ("id", "title", "planet", "stage", "scope", "side", "notice", "publishedAt",
                                        "publicAt", "deadline", "due", "status", "result", "summary", "knownForces", "ownLosses", "warnings", "closedAt", "response")))
    own_worlds = {world["id"] for world in raw.get("planets", []) if world.get("owner") == side}
    support = {pid: [clean_record(r) for r in rows if r.get("side") == side or (pid in own_worlds and r.get("id") == "blockade")]
               for pid, rows in front.get("worldSupport", {}).items()}
    out["frontline"] = {"staff": False, "canRespond": p["republicCommander"], "threats": visible_threats, "worldSupport": support,
                        "deployments": [clean_record(r) for r in front.get("deployments", []) if r.get("side") == side and _published(r, side, at)],
                        "events": [_event(r, side) for r in front.get("events", []) if _published(r, side, at)],
                        "notice": "Нет подтверждённых сведений о текущих боях" if not visible_threats else "Известные угрозы"}
    field = projected.get("fieldwork", {})
    out["fieldwork"] = {"staff": False}
    if p.get("cisCommander") and field.get("productionReview"):
        out["fieldwork"]["productionReview"] = field["productionReview"]
    for key, rows in field.items():
        if isinstance(rows, list):
            out["fieldwork"][key] = [clean_record(r) for r in rows if _published(r, side, at)]
    # These modules already return strict per-side projections; preserve only
    # their explicit interface, never the corresponding raw storage dictionaries.
    for name in ("commerce", "formations", "combat", "installations", "military"):
        if name in projected:
            out[name] = deepcopy(projected[name])
    out["guides"] = [deepcopy(g) for g in projected.get("guides",[]) if g.get("side")==side
                     and (side=="cis" or p["republicCommander"])]
    if "features" in projected:
        features=projected["features"];worlds=[]
        for world in features.get("worlds",[]):
            if world.get("side")==side:
                worlds.append(clean_record(world))
            else:
                row=_pick(world,("id","name","description","originalNeutral"))
                row["features"]=[_pick(f,("id","label","hours")) for f in world.get("features",[])]
                worlds.append(row)
        out["features"]={"canManage":False,"worlds":worlds,"routes":{}}
        for name in ("tasks","assets","events","observations"):
            out["features"][name]=[clean_record(r) for r in features.get(name,[]) if r.get("side")==side and r.get("status")!="draft"]
        if side=="republic":
            occupation=features.get("occupation",{})
            out["features"]["occupation"]=_pick(occupation,("count","upkeep","dues"))
            out["features"]["occupation"]["agreementPrices"]={"republic":occupation.get("agreementPrices",{}).get("republic")}
    return out
