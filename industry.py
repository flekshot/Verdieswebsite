"""LEAD-036/037 physical work, support infrastructure and economic modules.

Commerce alone charges OR; logistics alone owns free and reserved material.
``close_work(t)`` is called before supply upkeep, ``open_work(t)`` after it.
Every completed segment retains its old rate.  The shared ground line includes
the pre-existing installations registry; a different name never makes a line.
"""
from copy import deepcopy
from datetime import timedelta
from math import ceil, floor, isfinite

import access

RULE = "LEAD-036/037"
TARIFF = "v3.0-2026-12-02"
SHIFT_SECONDS = 12 * 3600
SHIFT_MATERIAL = 3
FINISHED = {"completed", "cancelled", "lost", "stopped", "closed", "withdrawn", "expired", "done"}
CATEGORIES = {"economy", "engineering_support", "repair_infrastructure"}
PROJECTS = {
    "ord-cestus": ("Грузовой терминал госпитального узла", "Расширение медицинской логистики и складского обслуживания"),
    "orto-plutonia": ("Полярный пункт тылового обслуживания", "Расширенная полярная транспортная площадка и складское хозяйство"),
    "abafar": ("Участок безопасного хранения и учёта топлива", "Расширенный топливный терминал"),
    "ukio": ("Продовольственный склад и грузовой терминал", "Сеть хранения и отгрузки урожая"),
    "molavar": ("Перевалочный грузовой терминал", "Расширенный транспортно-складской комплекс"),
    "rodia": ("Грузовой узел купольного города", "Межгородская транспортно-складская сеть"),
    "christophsis": ("Городской промышленно-грузовой терминал", "Расширение переработки и отгрузки местного сырья"),
    "ryloth": ("Портовый грузовой узел", "Сеть наземной доставки к портам"),
    "hypori": ("Складской участок заводского комплекса", "Расширение промышленной логистики и обслуживания"),
    "geonosis": ("Грузовой терминал при заводах", "Межзаводской транспортно-складской комплекс"),
    "mandalore": ("Городской торгово-складской узел", "Расширенная городская портовая логистика"),
    "toydaria": ("Склад перевалочного пункта", "Расширение посадочно-складского комплекса"),
    "nal-hutta": ("Портовый торговый склад на твёрдой площадке", "Расширение грузового и таможенного обслуживания космопорта"),
    "ord-mantell": ("Грузовой терминал при существующих мастерских", "Расширение ремонтно-грузового хозяйства"),
}
ECONOMY_LEVELS = {1: {"prices": {"republic": 12, "cis": 18}, "hours": 48, "addition": 1},
                  2: {"prices": {"republic": 18, "cis": 27}, "hours": 72, "addition": 3}}
SKUS = {
    "economy_e1": dict(title="Экономический проект E1", category="economy", prices={"republic": 12, "cis": 18}, hours=48),
    "economy_e2": dict(title="Экономический проект E2", category="economy", prices={"republic": 18, "cis": 27}, hours=72),
    "economy_repair": dict(title="Ремонт повреждённого экономического модуля", category="economy", prices={"formula": RULE}, hours=None),
    "economy_rebuild": dict(title="Восстановление уничтоженного экономического модуля", category="economy", prices={"formula": RULE}, hours=None),
    "engineer_regiment": dict(title="Постоянный инженерный полк", category="engineering_support", prices={"republic": 12, "cis": 18}, hours=24),
    "backup_power": dict(title="Резервный энергоблок одного потребителя", category="engineering_support", prices={"republic": 8, "cis": 12}, hours=24),
    "repair_hub": dict(title="Полевой ремонтный хаб", category="repair_infrastructure", prices={"republic": 24, "cis": 36}, hours=72),
    "repair_dock": dict(title="Дополнительный орбитальный док", category="repair_infrastructure", prices={"republic": 16, "cis": 24}, hours=48),
}
CATALOG_DEFS = SKUS


def clock(at=None):
    from commerce import clock as current
    return current(at)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def _text(value, label):
    check(isinstance(value, str) and 0 < len(value.strip()) <= 500, "Нужно фактическое поле «"+label+"».")
    return value.strip()


def _number(value, label):
    check(type(value) in (float, int) and isfinite(value) and value >= 0, "Нужно неотрицательное число: "+label+".")
    return float(value)


def _world(state, planet):
    row=next((x for x in state.get("planets", []) if x.get("id")==planet), None)
    check(row is not None, "Фактическая планета не найдена.")
    return row


def _data(state):
    data=state.setdefault("industry", {})
    data.setdefault("schema", 1)
    data.setdefault("rule", RULE)
    for key in ("economies", "engineers", "powerBlocks", "consumers", "consumerCycles", "hubs", "jobs", "priorities"):
        data.setdefault(key, {})
    data.setdefault("audit", [])
    return data


def _audit(state, at, verb, ident, **values):
    _data(state)["audit"].append(dict(at=clock(at).isoformat(), action=verb, ref=ident, **values))


def _initial_hub(state, planet, side, at):
    import installations
    data=_data(state); ident="repair-hub:"+planet
    if ident in data["hubs"]: return data["hubs"][ident]
    dock_id=ident+":orbital"
    row=dict(id=ident, planet=planet, side=side, status="ready", operational=True,
             groundPositions=[ident+":ground:1"], dock=dock_id, createdAt=at.isoformat(),
             starter=True, passportConfirmed=False, needsConfirmation=True)
    data["hubs"][ident]=row
    installations.ensure(state)["docks"].setdefault(dock_id, dict(id=dock_id, hub=ident, planet=planet, side=side,
        positions=[ident+":dock:1"], working=True, accessible=False, controlled=True,
        supplied=True, powered=True, classes=[], zone=None, safeApproach=False,
        passportConfirmed=False, needsConfirmation=True, starter=True))
    return row


def ensure(state, fresh=False, at=None):
    at=clock(at); existed="industry" in state; data=_data(state)
    for world in state.get("planets", []):
        pid=world["id"]; owner=world.get("owner")
        names=PROJECTS.get(pid)
        row=data["economies"].setdefault(pid, dict(id="economy:"+pid, planet=pid,
            owner=owner, incomeNode="income:"+pid, modules={}, ownershipHistory=[]))
        if row.get("owner")!=owner:
            row["ownershipHistory"].append(dict(fromSide=row.get("owner"), toSide=owner, at=at.isoformat()))
            row["owner"]=owner
        for level in (1,2):
            module=row["modules"].setdefault("E"+str(level),dict(id="economy:"+pid+":E"+str(level),
                planet=pid, level=level, owner=owner, title=names[level-1] if names else "Экономический модуль E"+str(level),
                status="absent", operational=False, damageClass="absent", workSeconds=0, workProgress=0))
            module["owner"]=owner
    # A migration is deliberately not a fresh game, even if ensure(fresh=True)
    # is accidentally repeated after the first persisted initialization.
    if not existed and fresh:
        for pid,side in (("abafar","republic"),("geonosis","cis")):
            if any(w.get("id")==pid and w.get("owner")==side for w in state.get("planets", [])):
                _initial_hub(state,pid,side,at)
        data["freshInitializedAt"]=at.isoformat()
    data.setdefault("initializedAt",at.isoformat())
    return data


def economy(state, planet):
    ensure(state)
    check(planet in _data(state)["economies"], "Экономическая карточка мира не найдена.")
    return _data(state)["economies"][planet]


def find_module(state, ident):
    for row in _data(state)["economies"].values():
        for module in row["modules"].values():
            if module["id"]==ident: return module
    return None


def _module_ready(module):
    return bool(module and module.get("status")=="ready" and module.get("operational") is True
                and module.get("damageClass")=="intact")


def income_addition(state, planet):
    world=_world(state,planet)
    stages=world.get("stages",[]);index=world.get("productionIndex")
    if type(index) is int and 0<=index<len(stages):
        node=stages[index]
        if node.get("working") is not True or node.get("destroyed"):
            return 0
    modules=economy(state,planet)["modules"]
    if not _module_ready(modules["E1"]): return 0
    return 3 if _module_ready(modules["E2"]) else 1


def _ground_reason(state, planet, side, site=None, builders=None, at=None):
    import installations
    world=_world(state,planet)
    if world.get("owner")!=side: return "Утрачен фактический контроль планеты."
    if site:
        row=installations.site_record(state,site) or {}
        if row.get("side")!=side or row.get("planet")!=planet or not all(row.get(k) is True for k in ("controlled","accessible")):
            return "Площадка или местный доступ больше не контролируются своей стороной."
        if row.get("destroyed") or row.get("operational") is False:
            return "Фактическая площадка выведена из строя."
        if not power_available(state,site,at): return "Нет действующего питания площадки."
        if installations._battle(state,planet,row.get("sector")): return "Наземный бой мешает работе на площадке."
    elif installations._battle(state,planet): return "Наземный бой мешает работам."
    if builders:
        try:installations._crew_ready(state,builders,side,planet,"builders")
        except ValueError as exc:return str(exc)
    return None


def work_multiplier(state, planet, job=None):
    import logistics
    base=logistics.work_multiplier(state,planet)
    spec=(job or {}).get("spec",job or {})
    kind=(job or {}).get("workKind",spec.get("kind"))
    excluded={"engineer","backup_power","recharge","repair_dock","overhaul","supply_repair","orbital","ship_repair"}
    if kind in excluded or job is not None and job.get("accelerated") is False:
        return 1
    if job is not None and spec.get("kind")=="repair_hub" and job.get("phaseIndex",0)>0:
        return 1
    if base<=0:return 0
    engineer_allowed=bool(job and job.get("allowEngineer",kind in {"economy","economy_repair","economy_rebuild","construction","repair","rebuild","infrastructure","repair_hub"}))
    assigned=engineer_allowed and any(row.get("assignedJob")==job.get("id") and row.get("planet")==planet
        and row.get("side")==_world(state,planet).get("owner") and row.get("status")=="ready"
        and row.get("operational") is True and row.get("available") is True and row.get("physicalIds")
        for row in _data(state)["engineers"].values())
    return min(1.5,base+(0.20 if assigned else 0))


def _consumer(state, ident):
    data=_data(state)
    if isinstance(ident,dict):return ident
    explicit=data["consumers"].get(ident)
    target=(explicit or {}).get("objectId",ident)
    import installations
    records=installations.ensure(state)
    for collection in ("objects","sites","docks"):
        row=installations.site_record(state,target) if collection=="sites" else records[collection].get(target)
        if row:
            main=row.get("mainPowered",row.get("powered",False))
            if collection=="objects" and row.get("site"):
                site=installations.site_record(state,row["site"])
                if site is not None:
                    main=main and site.get("mainPowered",site.get("powered",False))
            result={**deepcopy(row),**deepcopy(explicit or {}),"id":ident}
            result.update(mainPowered=(explicit or {}).get("mainPowered",main),
                functional=(explicit or {}).get("functional",True) and not row.get("destroyed")
                    and not row.get("suppressed") and row.get("health",1)>0,
                running=(explicit or {}).get("running",row.get("running",True)))
            return result
    if isinstance(target,str) and target.startswith("cargo:"):
        pid=target[6:]
        world=next((x for x in state.get("planets",[]) if x.get("id")==pid),None)
        facility=state.get("logistics",{}).get("facilities",{}).get(pid,{})
        if world and facility.get("known") is True:
            def working(field):
                index=facility.get(field)
                if index is None:return True
                nodes=world.get("stages",[])
                return type(index) is int and 0<=index<len(nodes) and nodes[index].get("working") is True and not nodes[index].get("destroyed")
            ready=bool(all(facility.get(k) is True for k in ("controlled","port","warehouse"))
                and world.get("portWorking",True) is not False and world.get("warehouseWorking",True) is not False
                and working("portStage") and working("warehouseStage"))
            main=bool(ready and facility.get("powered") is True and world.get("powered",True) is not False
                and world.get("energy",True) is not False and working("energyStage"))
            return {**deepcopy(explicit or {}),"id":ident,"planet":pid,"side":world.get("owner"),
                    "title":"Порт и склад · "+world.get("name",pid),
                    "mainPowered":(explicit or {}).get("mainPowered",main),
                    "functional":ready and (explicit or {}).get("functional",True),
                    "running":(explicit or {}).get("running",True)}
    if isinstance(target,str) and target.startswith("income:"):
        world=next((x for x in state.get("planets",[]) if x.get("id")==target[7:]),None)
        if world and type(world.get("productionIndex")) is int:
            stages=world.get("stages",[]);index=world["productionIndex"]
            if 0<=index<len(stages):
                node=stages[index]
                return {**deepcopy(explicit or {}),"id":ident,"planet":world["id"],"side":world.get("owner"),
                    "mainPowered":(explicit or {}).get("mainPowered",node.get("powered",True)),
                    "functional":(explicit or {}).get("functional",True) and node.get("working") is True and not node.get("destroyed"),
                    "running":True}
    return deepcopy(explicit) if explicit else None


def _usable_consumer(row):
    return bool(row and row.get("functional",True) is True and not row.get("destroyed")
                and not row.get("suppressed") and row.get("health",1)>0)


def _selected_block(state, consumer):
    candidates=[x for x in _data(state)["powerBlocks"].values() if x.get("consumer")==consumer
                and x.get("status")=="ready" and x.get("operational") is True and x.get("chargeSeconds",0)>0]
    return min(candidates,key=lambda x:x["id"],default=None)


def _settle_power(state, at):
    data=_data(state)
    ids=set(data["consumers"])|{b["consumer"] for b in data["powerBlocks"].values() if b.get("consumer")}
    for ident in sorted(ids):
        row=_consumer(state,ident)
        if not row:continue
        cycle=data["consumerCycles"].setdefault(ident,dict(id=ident,lastAt=at.isoformat(),
            mainWasOn=bool(row.get("mainPowered")),mainSince=at.isoformat() if row.get("mainPowered") else None,
            outageSeconds=0,cycleReady=True,activeBlock=None,backupWasOn=False))
        previous=clock(cycle["lastAt"])
        elapsed=max(0,(at-previous).total_seconds())
        if elapsed and cycle.get("backupWasOn"):
            block=data["powerBlocks"].get(cycle.get("activeBlock"),{})
            used=min(elapsed,max(0,86400-cycle.get("outageSeconds",0)),block.get("chargeSeconds",0))
            block["chargeSeconds"]=max(0,block.get("chargeSeconds",0)-used)
            if used:block["fullyCharged"]=False
            cycle["outageSeconds"]=min(86400,cycle.get("outageSeconds",0)+used)
            cycle["cycleReady"]=False
        main=bool(row.get("mainPowered"))
        if main:
            if not cycle.get("mainWasOn"):cycle["mainSince"]=at.isoformat()
            ready=_selected_block(state,ident)
            if cycle.get("mainSince") and (at-clock(cycle["mainSince"])).total_seconds()>=SHIFT_SECONDS and ready and ready.get("fullyCharged"):
                cycle.update(outageSeconds=0,cycleReady=True)
        else:
            if cycle.get("mainWasOn"):
                # The original cycle has a full allowance. Later cycles require
                # both a sustained network and a fully completed real charge.
                cycle["outageStartedAt"]=at.isoformat()
            cycle["mainSince"]=None
        block=_selected_block(state,ident)
        functional=_usable_consumer(row) and row.get("running",True)
        backup=bool(not main and functional and block and cycle.get("outageSeconds",0)<86400)
        cycle.update(lastAt=at.isoformat(),mainWasOn=main,backupWasOn=backup,
                     activeBlock=block["id"] if backup else None)


def power_available(state, consumer, at=None):
    at=clock(at);row=_consumer(state,consumer)
    if not _usable_consumer(row):return False
    if row.get("mainPowered") is True:return True
    ident=row.get("id")
    cycle=_data(state)["consumerCycles"].get(ident,{})
    block=_selected_block(state,ident)
    if not block:return False
    elapsed=max(0,(at-clock(cycle.get("lastAt",at))).total_seconds()) if cycle.get("backupWasOn") else 0
    return min(block.get("chargeSeconds",0),86400-cycle.get("outageSeconds",0))-elapsed>1e-8


def _order(state, ident):
    return next((o for o in state.get("commerce",{}).get("orders",[]) if o.get("id")==ident),None)


def _all_jobs(state):
    """Resolve authoritative records each time; never serialize copied jobs."""
    seen=set()
    for namespace in ("industry","installations","logistics","reserve","military","fieldwork"):
        for job in state.get(namespace,{}).get("jobs",{}).values():
            if namespace not in {"industry","installations"} and not job.get("materialEngine"):continue
            marker=(namespace,job.get("id"))
            if marker in seen:continue
            seen.add(marker)
            yield namespace,job
    for namespace,key in (("commerce","orders"),("features","tasks")):
        for job in state.get(namespace,{}).get(key,[]):
            if job.get("materialEngine"):yield namespace,job


def register_work(state, job, queue=None, kind=None, accelerated=True, at=None, engineer=False,
                  materials=None, source=None):
    """Attach the one material engine to an existing authoritative job record."""
    at=clock(at);spec=job.setdefault("spec",{})
    planet=spec.get("planet",job.get("planet"))
    check(planet is not None,"Рабочая очередь требует фактической планеты.")
    first=not job.get("materialEngine")
    job.update(materialEngine=True,queue=queue or job.get("queue") or "ground:"+planet,
               workKind=kind or job.get("workKind") or spec.get("kind"),accelerated=accelerated,
               allowEngineer=engineer)
    if source:job["workSource"]=source
    job.setdefault("planet",planet)
    job.setdefault("startedAt",job.get("workStartedAt",at.isoformat()))
    job.setdefault("workSeconds",0)
    job.setdefault("requiredSeconds",float(spec.get("hours",job.get("durationHours",0)))*3600)
    job.setdefault("materialsPerShift",SHIFT_MATERIAL if materials is None else materials)
    job.setdefault("materialsConsumed",0)
    job.setdefault("actualWorkSeconds",0)
    job.setdefault("workSegments",[])
    job.setdefault("shiftSerial",0)
    if first:
        # Already credited historic hours and paidAt are never reconstructed.
        job.update(lastWorkAt=at.isoformat(),workRate=0,materialRegisteredAt=at.isoformat())
        job.setdefault("status","queued")
    return job


def _register_installation(state,job,at):
    spec=job["spec"];orbital=spec.get("kind")=="overhaul"
    return register_work(state,job,queue=("overhaul:"+job["id"] if orbital else "ground:"+spec["planet"]),
        kind=spec.get("kind"),accelerated=not orbital,engineer=not orbital,at=at,source="installations")


def _phase_limit(job):
    spec=job.get("spec",{})
    if spec.get("kind")=="repair_hub" and job.get("phaseIndex",0)==0:return 24*3600
    if spec.get("kind")=="overhaul":
        current=job.get("workSeconds",0)/3600
        future={float(spec.get("preparationHours",0))}
        for row in spec.get("schedule",[]):future.update((row["startHour"],row["startHour"]+row["hours"]))
        value=min((x*3600 for x in future if x*3600>job.get("workSeconds",0)+1e-7),default=job["requiredSeconds"])
        return min(value,job["requiredSeconds"])
    return job["requiredSeconds"]


def _queues(job):
    spec=job.get("spec",{});kind=spec.get("kind")
    if kind=="overhaul":
        hour=job.get("workSeconds",0)/3600
        if hour<float(spec.get("preparationHours",0))-1e-9:
            positions=spec.get("positions",[])[:1]
        else:positions=sorted({x["position"] for x in spec.get("schedule",[]) if x.get("ship") not in job.get("lostShips",[])
                               and x["startHour"]-1e-9<=hour<x["startHour"]+x["hours"]-1e-9})
        return ["dock:"+spec["dock"]+":"+p for p in positions]
    if kind=="repair_hub" and job.get("phaseIndex",0)>0:return ["orbital-build:"+spec["hubId"]]
    return [job["queue"]] if job.get("queue") else []


def _resources(job):
    # Crew/site locks express physical incompatibility. They are not additional
    # production positions and therefore never create extra material charges.
    spec=job.get("spec",{})
    return _queues(job)+["executor:"+spec[key] for key in ("builders","crew") if spec.get(key)]+[
        "executor:"+ident for ident in spec.get('physicalExecutors',[])]


def _condition(state,namespace,job,at):
    if job.get("manualPause"):return job.get("pauseReason") or "Работа приостановлена подтверждённым решением."
    if namespace=="installations":
        import installations
        return installations._conditions(state,job,at)
    if namespace=="logistics":
        import logistics
        return logistics.work_condition(state,job,at)
    if namespace not in {"industry","installations","logistics"}:
        module=__import__("planet_features" if namespace=="features" else namespace)
        handler=getattr(module,"work_condition",None)
        if handler:return handler(state,job,at)
        return "Нужны подтверждённые условия реальной производственной/ремонтной позиции."
    spec=job["spec"];kind=spec["kind"];side=job["side"]
    reason=_ground_reason(state,spec["planet"],side,spec.get("site"),spec.get("builders"),at)
    if reason:return reason
    if kind in {"economy","economy_repair","economy_rebuild"}:
        module=find_module(state,spec["moduleId"])
        if not module or module.get("job")!=job["id"]:return "Экономический модуль больше не закреплён за этой работой."
        if module.get("destroyedDuringJob")==job["id"]:return "Экономический модуль уничтожен во время работы."
        if spec["level"]==2 and not _module_ready(economy(state,spec["planet"])["modules"]["E1"]):return "Для E2 нужен завершённый исправный E1."
    if kind in {"backup_power","recharge"}:
        consumer=_consumer(state,spec["consumer"])
        if not consumer or consumer.get("mainPowered") is not True:return "Зарядка ждёт действующий основной источник питания."
        if not _usable_consumer(consumer):return "Назначенный потребитель уничтожен или подавлен."
    if kind in {"repair_hub","repair_dock"} and (kind=="repair_dock" or job.get("phaseIndex",0)>0):
        import installations
        if installations._blocked(state,spec["planet"],side,at):return "Орбитальная сборка требует безопасного доступа без блокады."
        if kind=="repair_hub":passport=_data(state)["hubs"].get(spec["hubId"],{}).get("passport",spec.get("passport",{}))
        else:
            passport=state.get("installations",{}).get("docks",{}).get(spec.get("dock"),spec.get("passport",{}))
        if not passport.get("safeApproach") or not passport.get("zone") or not passport.get("classes"):
            return "Не подтверждены реальные классы, зона и безопасный подход орбитального дока."
    return None


def _release_shift(state,job,at):
    shift=job.pop("materialShift",None)
    if not shift:return 0
    import logistics
    returned=sum(logistics.release_material(state,claim,at) for claim in shift.get("claims",{}).values())
    job.setdefault("materialHistory",[]).append(dict(shift,closedAt=at.isoformat(),released=returned))
    return returned


def _shift_end(state,at):
    anchor=access.stamp(state.get("cadence",{}).get("anchor"))
    if anchor and at>=anchor:
        n=int((at-anchor).total_seconds()//SHIFT_SECONDS)+1
        return anchor+timedelta(seconds=n*SHIFT_SECONDS)
    return at+timedelta(seconds=SHIFT_SECONDS)


def _sync_job(state,namespace,job):
    order=_order(state,job["id"])
    if order and order is not job and order.get("side")==job.get("side"):
        for key in ("status","workSeconds","lastWorkAt","pauseReason","workRate","actualWorkSeconds","materialsConsumed","completedAt"):
            if key in job:order[key]=deepcopy(job[key])
            elif key=="pauseReason":order.pop(key,None)
    if namespace=="installations" and job["spec"].get("kind")!="overhaul":
        obj=state.get("installations",{}).get("objects",{}).get(job["spec"].get("objectId"))
        if obj:obj["workProgress"]=min(1,job["workSeconds"]/job["requiredSeconds"]) if job["requiredSeconds"] else 1
    if namespace=="industry" and job["spec"].get("moduleId"):
        obj=find_module(state,job["spec"]["moduleId"])
        if obj:
            obj.update(workSeconds=job["workSeconds"],workProgress=min(1,job["workSeconds"]/job["requiredSeconds"]))


def _finish_work(state,namespace,job,at):
    _release_shift(state,job,at)
    order=_order(state,job["id"])
    if namespace=="industry":
        complete_order(state,order or {"id":job["id"]},at,"Фактический оплаченный объём работ завершён.")
    elif namespace=="installations":
        import installations
        if order:installations.complete_order(state,order,at,"Фактический оплаченный объём работ завершён.")
    elif namespace=="logistics":
        import logistics
        if order:logistics.complete_order(state,order,at,"Фактический оплаченный объём работ завершён.")
    else:
        module=__import__("planet_features" if namespace=="features" else namespace)
        handler=getattr(module,"complete_material_work",None)
        if handler:handler(state,job,at)
        else:job.update(status="awaiting_confirmation",pauseReason="Рабочий объём завершён; требуется подтверждение физического результата.")


def _complete_ready(state,namespace,job,at):
    """A same-time confirmed loss/control change precedes creating the effect."""
    if job.get("workSeconds",0)<job["requiredSeconds"]-1e-6:return False
    job["workSeconds"]=job["requiredSeconds"]
    deferred=state.get("_deferWorkCompletionAt")
    if deferred and clock(deferred)==at:
        job.setdefault("pendingCompletionAt",at.isoformat())
        job.setdefault("workReadyAt",at.isoformat())
        job.update(workRate=0,lastWorkAt=at.isoformat())
        _release_shift(state,job,at)
        return True
    if namespace=='commerce':
        import commerce
        if commerce.material_terminal(state,job,at):return True
    if namespace=="installations":
        import installations
        if installations.material_terminal(state,job,at):
            _release_shift(state,job,at)
            job.update(status="lost",workRate=0,stoppedAt=at.isoformat(),
                       pauseReason="Реальная цель уничтожена до подтверждения завершения.")
            order=_order(state,job["id"])
            if order:order.update(status="lost",lostAt=at.isoformat(),pauseReason=job["pauseReason"])
            installations._unlock(state,job)
            return True
    reason=_condition(state,namespace,job,at)
    if reason:
        job.setdefault("pendingCompletionAt",at.isoformat())
        job.setdefault("workReadyAt",at.isoformat())
        job.update(status="paused",workRate=0,lastWorkAt=at.isoformat(),pauseReason=reason)
        _release_shift(state,job,at)
        return True
    _finish_work(state,namespace,job,at)
    job.pop("pendingCompletionAt",None)
    return True


def close_work(state, at=None):
    """Credit old rates and close due shifts before new upkeep or deliveries."""
    at=clock(at);data=ensure(state,at=at)
    if data.get("processing"):return state
    data["processing"]=True
    try:
        _settle_power(state,at)
        for namespace,job in list(_all_jobs(state)):
            if job.get("status") in FINISHED or not job.get("materialEngine"):continue
            if job.get("pendingCompletionAt") and _complete_ready(state,namespace,job,at):
                _sync_job(state,namespace,job)
                continue
            previous=clock(job.get("lastWorkAt",at));rate=job.get("workRate",0)
            if job.get("status")=="working" and rate>0 and at>previous:
                limit=min(job["requiredSeconds"],_phase_limit(job))
                finish=previous+timedelta(seconds=max(0,(limit-job.get("workSeconds",0))/rate))
                end=min(at,finish)
                shift=job.get("materialShift")
                if shift:end=min(end,clock(shift["endAt"]))
                elapsed=max(0,(end-previous).total_seconds())
                if elapsed:
                    consumed=0
                    if shift:
                        import logistics
                        per_claim=job.get("materialsPerShift",3)*elapsed/SHIFT_SECONDS
                        for claim in shift.get("claims",{}).values():
                            logistics.consume_material(state,claim,per_claim,end)
                            consumed+=per_claim
                    job["workSeconds"]=min(limit,job.get("workSeconds",0)+elapsed*rate)
                    job["actualWorkSeconds"]=job.get("actualWorkSeconds",0)+elapsed
                    job["materialsConsumed"]=job.get("materialsConsumed",0)+consumed
                    job["workSegments"].append(dict(start=previous.isoformat(),end=end.isoformat(),rate=rate,
                        workSeconds=elapsed*rate,realSeconds=elapsed,materials=consumed))
                    job["lastWorkAt"]=end.isoformat()
                if job["workSeconds"]>=job["requiredSeconds"]-1e-6:
                    job["workSeconds"]=job["requiredSeconds"]
                    _complete_ready(state,namespace,job,end)
                elif job["workSeconds"]>=limit-1e-6:
                    job["workSeconds"]=limit
                    _release_shift(state,job,end)
                    if job.get("spec",{}).get("kind")=="repair_hub" and not job.get("phaseIndex"):
                        job.update(phaseIndex=1,groundCompletedAt=end.isoformat(),accelerated=False,allowEngineer=False)
                    job["workRate"]=0
                elif shift and end>=clock(shift["endAt"]):
                    _release_shift(state,job,end);job["workRate"]=0
            if job.get("status") not in FINISHED and job.get("workRate",0)<=0:
                job["lastWorkAt"]=at.isoformat()
            _sync_job(state,namespace,job)
    finally:data.pop("processing",None)
    return state


def open_work(state, at=None):
    """Reserve independent real queues atomically, then fix their common Q rate."""
    at=clock(at);data=ensure(state,at=at)
    if data.get("processing") or state.get("_timelineBatch"):return state
    _settle_power(state,at)
    jobs=[]
    for namespace,job in _all_jobs(state):
        if job.get("status") in FINISHED or job.get("status")=="awaiting_confirmation":continue
        if namespace=='commerce':
            import commerce
            if commerce.material_terminal(state,job,at):continue
        if namespace=="installations":
            import installations
            if installations.material_terminal(state,job,at):
                _release_shift(state,job,at)
                job.update(status="lost",workRate=0,stoppedAt=at.isoformat(),
                           pauseReason="Реальная цель уничтожена; работа прекращена без возврата оплаты.")
                order=_order(state,job["id"])
                if order:order.update(status="lost",lostAt=at.isoformat(),pauseReason=job["pauseReason"])
                installations._unlock(state,job)
                continue
        if namespace=="installations" and not job.get("materialEngine"):_register_installation(state,job,at)
        if not job.get("materialEngine"):continue
        if job.get("pendingCompletionAt") and _complete_ready(state,namespace,job,at):
            _sync_job(state,namespace,job)
            continue
        jobs.append((namespace,job))
    jobs.sort(key=lambda pair:(pair[1].get("workPriority",0),pair[1].get("startedAt",""),pair[1]["id"]))
    occupied={};candidates=[]
    import logistics
    for namespace,job in jobs:
        queues=_queues(job)
        resources=_resources(job)
        blockers=[occupied[q] for q in resources if q in occupied]
        if blockers:
            _release_shift(state,job,at)
            job.update(status="queued",workRate=0,lastWorkAt=at.isoformat(),
                       pauseReason="Реальная рабочая линия занята: "+blockers[0]+".")
            _sync_job(state,namespace,job);continue
        for q in resources:occupied[q]=job["id"]
        reason=_condition(state,namespace,job,at)
        planet=job.get("planet",job.get("spec",{}).get("planet"))
        materials=job.get("materialsPerShift",3)
        shift=job.get("materialShift")
        if shift and (set(shift.get("claims",{}))!=set(queues) or at>=clock(shift["endAt"])):
            _release_shift(state,job,at);shift=None
        if not reason and materials and queues:
            stock=logistics.stock(state,planet)
            if stock.get("known") is False:reason="Фактический запас ЕС требует подтверждения; начальный запас при миграции не создаётся."
            elif not shift and stock.get("free",0)-materials*len(queues)<=1e-9:
                reason="Недостаточно ЕС: после резерва действующей смены должен остаться положительный свободный Q."
            elif shift and stock.get("free",0)<=0:reason="Свободный Q=0 ЕС; работа ждёт обеспечение."
            elif not shift:
                claims={};job["shiftSerial"]+=1
                for index,q in enumerate(queues):
                    ident="work:"+namespace+":"+job["id"]+":"+str(job["shiftSerial"])+":"+str(index)
                    logistics.reserve_material(state,planet,ident,materials,at);claims[q]=ident
                shift=dict(startAt=at.isoformat(),endAt=_shift_end(state,at).isoformat(),claims=claims)
                job["materialShift"]=shift
        if reason:
            _release_shift(state,job,at)
            job.update(status="paused",pauseReason=reason,workRate=0,lastWorkAt=at.isoformat())
            _sync_job(state,namespace,job);continue
        candidates.append((namespace,job))
    # All reservations precede all rate decisions, so earlier jobs do not get a
    # rate based on stock that a later real position has already reserved.
    for namespace,job in candidates:
        planet=job.get("planet") or job["spec"]["planet"]
        rate=work_multiplier(state,planet,job) if job.get("accelerated") else 1
        job.update(status="working",workRate=rate,lastWorkAt=at.isoformat())
        job.pop("pauseReason",None)
        _sync_job(state,namespace,job)
    return state


def settle(state,at=None):
    at=clock(at)
    if _data(state).get("processing"):return state
    close_work(state,at)
    if not state.get("_timelineBatch"):open_work(state,at)
    return state


def next_deadline(state, at=None):
    at=clock(at);times=[]
    for _,job in _all_jobs(state):
        if not job.get("materialEngine") or job.get("status")!="working" or job.get("workRate",0)<=0:continue
        left=max(0,_phase_limit(job)-job.get("workSeconds",0))
        if left:times.append(clock(job["lastWorkAt"])+timedelta(seconds=left/job["workRate"]))
        if job.get("materialShift"):times.append(clock(job["materialShift"]["endAt"]))
    for cycle in _data(state)["consumerCycles"].values():
        if cycle.get("backupWasOn"):
            block=_data(state)["powerBlocks"].get(cycle.get("activeBlock"),{})
            remaining=min(block.get("chargeSeconds",0),86400-cycle.get("outageSeconds",0))
            if remaining>0:times.append(clock(cycle["lastAt"])+timedelta(seconds=remaining))
        if cycle.get("mainWasOn") and cycle.get("mainSince") and not cycle.get("cycleReady"):
            times.append(clock(cycle["mainSince"])+timedelta(hours=12))
    return min((x for x in times if x>at),default=None)


def _manage(role,actor,rights,side):
    p=access.principal(role,actor,rights)
    return p["admin"] or p["side"]==side and (p["republicCommander"] or p["cisCommander"])


def _busy_object(state, ident, omit=None):
    for order in state.get("commerce",{}).get("orders",[]):
        if order.get("id")==omit or order.get("status") in FINISHED|{"quoted"}:continue
        spec=order.get("jobSpec",{})
        if ident in {spec.get("moduleId"),spec.get("objectId"),order.get("asset")}:
            return True
    return any(j.get("id")!=omit and j.get("status") not in FINISHED and ident in {
        j.get("spec",{}).get("moduleId"),j.get("spec",{}).get("objectId")}
        for _,j in _all_jobs(state))


def guard_asset_repair(state, asset, omit=None):
    ident=asset.get("id") if isinstance(asset,dict) else asset
    module=find_module(state,ident)
    check(module is None,"Экономический модуль ремонтируется своей единственной E-сметой; повторная оплата через §32 запрещена.")
    check(not _busy_object(state,ident,omit),"Физический дефект уже включён в другую действующую ведомость.")


def _site_quote(state,item,side,at):
    import installations
    planet=_text(item.get("planet"),"планета")
    site=installations.site_record(state,item.get("site"))
    check(site is not None,"Подтвердите пригодную реальную площадку.")
    _text(site.get("position"),"позиция площадки");_text(site.get("sector"),"сектор площадки")
    _text(site.get("powerSource"),"основной источник питания")
    reason=_ground_reason(state,planet,side,site["id"],item.get("builders"),at)
    check(not reason,reason)
    check(item.get("builders"),"Нужны реальные исполнители наземных работ.")
    return dict(planet=planet,side=side,site=site["id"],builders=item["builders"],sector=site["sector"],
                position=site["position"],powerSource=site["powerSource"])


def _dock_passport(row):
    return {key:deepcopy(row.get(key)) for key in ("classes","zone","safeApproach","passportConfirmed")}


def quote_order(state,item,side,role,actor,rights,at=None):
    """Freeze a full price and physical scope without spending or starting work."""
    at=clock(at);data=ensure(state,at=at);sku=item.get("sku");definition=SKUS.get(sku)
    check(definition is not None,"Нет такой утверждённой промышленной позиции.")
    check(side in access.SIDES and _manage(role,actor,rights,side),"Промышленная покупка требует командования своей стороны.")
    spec=_site_quote(state,item,side,at)
    planet=spec["planet"]
    spec.update(rule=RULE,tariffVersion=TARIFF,price=definition["prices"].get(side),hours=definition["hours"])
    if sku.startswith("economy_"):
        modules=economy(state,planet)["modules"]
        if sku in {"economy_e1","economy_e2"}:
            level=int(sku[-1]);module=modules["E"+str(level)]
            check(module.get("status")=="absent","Этот физический уровень уже существует; используйте ремонт/восстановление его постоянного ID.")
            kind="economy"
        else:
            module=find_module(state,item.get("moduleId") or item.get("objectId"))
            check(module is not None and module["planet"]==planet,"Укажите конкретный экономический модуль этой планеты.")
            level=module["level"];kind=sku
            damaged=sku=="economy_repair"
            check(module.get("damageClass")==("damaged" if damaged else "destroyed"),
                "A должен подтвердить уцелевшее повреждение либо полное уничтожение конкретного модуля.")
            definition_level=ECONOMY_LEVELS[level]
            spec.update(price=ceil(definition_level["prices"][side]/2) if damaged else definition_level["prices"][side],
                        hours=definition_level["hours"]/2 if damaged else definition_level["hours"])
        check(level!=2 or _module_ready(modules["E1"]),"E2 требует завершённый исправный E1 на этой планете.")
        check(not _busy_object(state,module["id"],item.get("orderId")),"Этот модуль/дефект уже оплачивается одной действующей ведомостью.")
        spec.update(kind=kind,level=level,moduleId=module["id"],objectId=module["id"],title=module["title"],
                    damageClass=module.get("damageClass"),addition=ECONOMY_LEVELS[level]["addition"])
        composition={"economic_module":1} if kind!="economy_repair" else {}
    elif sku=="engineer_regiment":
        ident=item.get("engineerId") or "engineer:"+planet
        check(not any(r.get("planet")==planet and r.get("status") not in FINISHED|{"destroyed"} for r in data["engineers"].values()),
              "На планете уже есть действующий или формируемый инженерный полк.")
        check(not any(o.get("sku")==sku and o.get("planet")==planet and o.get("id")!=item.get("orderId")
                      and o.get("status") not in FINISHED|{"quoted"} for o in state.get("commerce",{}).get("orders",[])),
              "Инженерный полк для этой планеты уже заказан.")
        check(ident not in data["engineers"],"Постоянный ID полка уже существует; уничтоженное подразделение не воскрешается переименованием.")
        spec.update(kind="engineer",engineerId=_text(ident,"ID инженерного полка"),permanentPackage=True)
        composition={"engineer_regiment":1}
    elif sku=="backup_power":
        ident=_text(item.get("blockId"),"ID резервного энергоблока")
        consumer=_consumer(state,item.get("consumer"))
        check(consumer is not None and consumer.get("planet")==planet and consumer.get("side")==side,
              "Нужен один реальный собственный потребитель на этой планете.")
        check(_usable_consumer(consumer) and consumer.get("mainPowered") is True,
              "Подготовка и первая зарядка требуют исправный потребитель и действующий основной источник.")
        check(ident not in data["powerBlocks"],"Такой физический энергоблок уже существует.")
        spec.update(kind="backup_power",blockId=ident,consumer=consumer["id"],chargeMaterial=10)
        composition={"backup_power":1}
    elif sku=="repair_hub":
        ident=_text(item.get("hubId"),"ID ремонтного хаба")
        check(ident not in data["hubs"],"Этот физический ремонтный хаб уже существует.")
        check(not any(o.get("jobSpec",{}).get("hubId")==ident and o.get("id")!=item.get("orderId")
            and o.get("status") not in FINISHED|{"quoted"} for o in state.get("commerce",{}).get("orders",[])),"Этот хаб уже заказан.")
        spec.update(kind="repair_hub",hubId=ident,groundPosition=item.get("groundPosition") or ident+":ground:1",
            dock=ident+":orbital",dockPosition=item.get("dockPosition") or ident+":dock:1",
            groundHours=24,orbitalHours=48,passport=_dock_passport(item.get("passport",{})))
        composition={"repair_hub":1}
    else:
        hub=data["hubs"].get(item.get("hub"))
        check(hub and hub.get("side")==side and hub.get("planet")==planet and hub.get("operational") is True,
              "Нужен собственный работающий ремонтный хаб.")
        import installations
        dock=installations.ensure(state)["docks"].get(hub["dock"],{})
        pending=[o for o in state.get("commerce",{}).get("orders",[]) if o.get("sku")==sku
                 and o.get("jobSpec",{}).get("hub")==hub["id"] and o.get("id")!=item.get("orderId")
                 and o.get("status") not in FINISHED|{"quoted"}]
        check(len(dock.get("positions",[]))+len(pending)<3,"На одном хабе максимум три реальных орбитальных дока.")
        position=_text(item.get("dockPosition") or item.get("position"),"новая реальная доковая позиция")
        check(not any(position in d.get("positions",[]) for d in installations.ensure(state)["docks"].values()),
              "Эта доковая позиция уже существует; покупка не создаёт вторую копию.")
        spec.update(kind="repair_dock",hub=hub["id"],dock=hub["dock"],dockPosition=position,passport=_dock_passport(dock))
        composition={"repair_dock":1}
    import commerce
    route=commerce._route(state,item.get("route"),side,item.get("source"),planet,
                          local_ground=spec["kind"]!="repair_dock")
    if route["source"]!=route["destination"]:
        import strategy
        strategy.validate_commerce_route(state,route,side,at)
    recipient=spec.get("moduleId",spec.get("engineerId",spec.get("blockId",spec.get("hubId",spec.get("dockPosition")))))
    component=dict(recipient=recipient,powerDelta=0,slots=0,composition=deepcopy(composition),route=route["id"],
                   durationHours=route["durationHours"],source=route["source"],destination=planet,transport=route["transport"])
    return dict(jobSpec=spec,price=spec["price"],basePrice=spec["price"],durationHours=spec["hours"],planet=planet,
                recipient=recipient,components=[component],composition=composition,powerDelta=0,slots=0,
                rule=RULE,tariffVersion=TARIFF,permanentPackage=spec.get("permanentPackage",False))


def prepare_order(state,order,action,at=None):
    at=clock(at)
    check(order.get("paidAt"),"Физический комплект выделяется только после единственной оплаты в общей казне.")
    if order.get("deliveryManifest"):return
    note=_text(action.get("reason"),"фактический комплект и материалы")
    raw=action.get("physicalIds",{})
    check(isinstance(raw,dict),"Нужны реальные физические ID каждой части поставки.")
    import installations
    used=installations._physical_ids(state)
    for collection in ("engineers","powerBlocks","hubs"):
        for row in _data(state)[collection].values():used.update(row.get("physicalIds",[]))
    for other in state.get("commerce",{}).get("orders",[]):
        if other.get("id")!=order["id"]:
            for part in other.get("components",[]):used.update(part.get("physicalIds",[]))
    physical=[]
    for part in order.get("components",[]):
        ids=raw.get(part["id"],[])
        needs=bool(part.get("composition"))
        check(isinstance(ids,list) and (ids or not needs) and all(isinstance(x,str) and x for x in ids)
              and len(ids)==len(set(ids)),"Укажите разные реальные ID оборудования или физического состава.")
        check(not set(ids).intersection(used),"Этот физический комплект/личный состав уже используется другой поставкой или подразделением.")
        used.update(ids);physical.extend(ids);part["physicalIds"]=list(ids)
    order["deliveryManifest"]=dict(physicalIds=physical,materials=note,confirmedAt=at.isoformat())


def _start_charge(state,job,at):
    spec=job["spec"]
    if job.get("chargeMaterialClaim"):return
    import logistics
    ident="charge:"+job["id"]
    logistics.reserve_material(state,spec["planet"],ident,10,at)
    logistics.consume_material(state,ident,10,at)
    logistics.release_material(state,ident,at)
    job.update(chargeMaterialClaim=ident,chargeMaterialConsumed=10)


def start_order(state,order,at=None):
    at=clock(at);data=ensure(state,at=at);ident=order["id"]
    if ident in data["jobs"]:return data["jobs"][ident]
    check(order.get("paidAt") and order.get("arrivedAt") and order.get("deliveryManifest") and order.get("jobSpec"),
          "Работа начинается после оплаченного заказа, выделенного реального комплекта и прибытия.")
    spec=deepcopy(order["jobSpec"]);kind=spec["kind"]
    check(_world(state,spec["planet"]).get("owner")==order["side"],"Материалы не дают права строить на чужом мире.")
    job=dict(id=ident,purchase=ident,side=order["side"],paidBy=order["side"],spec=spec,status="queued",
             startedAt=at.isoformat(),lastWorkAt=at.isoformat(),workSeconds=0,requiredSeconds=spec["hours"]*3600,
             price=order["price"],paidAt=order["paidAt"],rule=RULE,tariffVersion=spec["tariffVersion"])
    physical=deepcopy(order["deliveryManifest"].get("physicalIds",[]))
    if kind in {"economy","economy_repair","economy_rebuild"}:
        module=find_module(state,spec["moduleId"])
        check(module is not None and module.get("owner")==order["side"],"Исходный экономический объект не принадлежит покупателю.")
        check(module.get("damageClass")==spec.get("damageClass"),"Фактический дефект изменился после оплаты; нужна проверка A.")
        check(not module.get("job"),"Модуль уже занимает единственную оплаченную работу.")
        module.update(job=ident,status="building" if kind!="economy_repair" else "repairing",operational=False,
                      site=spec["site"],purchase=ident,physicalIds=physical or module.get("physicalIds",[]))
    elif kind=="engineer":
        check(not any(e.get("planet")==spec["planet"] and e.get("status") not in FINISHED|{"destroyed"}
                      for e in data["engineers"].values()),"На планете уже действует/формируется инженерный полк.")
        data["engineers"][spec["engineerId"]]=dict(id=spec["engineerId"],side=order["side"],planet=spec["planet"],
            status="forming",operational=False,available=False,physicalIds=physical,purchase=ident,assignedJob=None)
    elif kind=="backup_power":
        consumer=_consumer(state,spec["consumer"])
        check(consumer and consumer.get("mainPowered") is True,"Начальная зарядка требует действующего основного источника.")
        _start_charge(state,job,at)
        data["powerBlocks"][spec["blockId"]]=dict(id=spec["blockId"],side=order["side"],planet=spec["planet"],
            status="preparing",operational=False,consumer=spec["consumer"],chargeSeconds=0,fullyCharged=False,
            physicalIds=physical,purchase=ident)
    elif kind=="repair_hub":
        data["hubs"][spec["hubId"]]=dict(id=spec["hubId"],planet=spec["planet"],side=order["side"],status="building",
            operational=False,groundPositions=[spec["groundPosition"]],dock=spec["dock"],physicalIds=physical,
            purchase=ident,passport=deepcopy(spec["passport"]),passportConfirmed=bool(spec["passport"].get("passportConfirmed")))
    data["jobs"][ident]=job
    fixed=kind in {"engineer","backup_power","recharge"}
    queue="support:"+ident if fixed else "orbital-build:"+spec["dockPosition"] if kind=="repair_dock" else "ground:"+spec["planet"]
    register_work(state,job,queue=queue,kind=kind,accelerated=not fixed and kind!="repair_dock",
                  engineer=not fixed and kind!="repair_dock",materials=0 if fixed else 3,at=at,source="industry")
    order.update(status="queued",workStartedAt=at.isoformat(),lastWorkAt=at.isoformat(),workSeconds=0)
    _audit(state,at,"start",ident)
    open_work(state,at)
    return job


def complete_order(state,order,at=None,reason=None):
    at=clock(at);data=_data(state);job=data["jobs"].get(order["id"])
    check(job is not None,"Нет оплаченной промышленной работы.")
    if job.get("status")=="completed":return
    if not data.get("processing"):close_work(state,at)
    if job.get("status")=="completed":return
    check(job.get("workSeconds",0)>=job["requiredSeconds"]-1e-6,"Требуемые фактические рабочие часы ещё не выполнены.")
    why=_condition(state,"industry",job,at)
    check(not why,why)
    spec=job["spec"];kind=spec["kind"]
    if kind in {"economy","economy_repair","economy_rebuild"}:
        module=find_module(state,spec["moduleId"])
        module.update(status="ready",operational=True,damageClass="intact",completedAt=at.isoformat(),workProgress=1,
                      workSeconds=job["requiredSeconds"])
        module.setdefault("workHistory",[]).append(dict(job=job["id"],kind=kind,completedAt=at.isoformat(),paidAt=job["paidAt"]))
        module.pop("job",None);module.pop("destroyedDuringJob",None)
    elif kind=="engineer":
        data["engineers"][spec["engineerId"]].update(status="ready",operational=True,available=True,completedAt=at.isoformat())
    elif kind in {"backup_power","recharge"}:
        data["powerBlocks"][spec["blockId"]].update(status="ready",operational=True,chargeSeconds=86400,
                                                   fullyCharged=True,chargedAt=at.isoformat())
    elif kind=="repair_hub":
        import installations
        hub=data["hubs"][spec["hubId"]];passport=hub.get("passport",spec["passport"])
        hub.update(status="ready",operational=True,completedAt=at.isoformat())
        installations.ensure(state)["docks"][spec["dock"]]=dict(id=spec["dock"],hub=hub["id"],planet=spec["planet"],side=job["side"],
            positions=[spec["dockPosition"]],working=True,accessible=bool(passport.get("safeApproach")),controlled=True,
            supplied=True,powered=True,**passport)
    elif kind=="repair_dock":
        import installations
        dock=installations.ensure(state)["docks"][spec["dock"]]
        check(len(dock["positions"])<3,"Максимум три дока; фактическая конфигурация изменилась.")
        check(spec["dockPosition"] not in dock["positions"],"Этот физический док уже записан.")
        dock["positions"].append(spec["dockPosition"])
    _release_shift(state,job,at)
    job.update(status="completed",completedAt=at.isoformat(),workRate=0,result=reason or "Фактическая работа завершена.")
    if order.get("side",job["side"])==job["side"]:
        order.update(status="completed",completedAt=at.isoformat())
        for part in order.get("components",[]):part.update(status="completed",completedAt=at.isoformat())
    _audit(state,at,"complete",job["id"])


def cancel_order(state,order,at=None,reason=None):
    at=clock(at);_text(reason,"фактическое закрытие работ")
    job=_data(state)["jobs"].get(order["id"])
    if job is None:return False
    if job.get("status")=="cancelled":return True
    close_work(state,at)
    check(job.get("status") not in FINISHED,"Завершённый результат нельзя отменить задним числом.")
    _release_shift(state,job,at)
    job.update(status="cancelled",workRate=0,cancelledAt=at.isoformat(),result=reason)
    spec=job["spec"]
    if spec.get("moduleId"):
        module=find_module(state,spec["moduleId"])
        module.update(status="unfinished",operational=False);module.pop("job",None)
    if spec["kind"]=="engineer":_data(state)["engineers"][spec["engineerId"]].update(status="cancelled",available=False,operational=False)
    if spec["kind"]=="backup_power":_data(state)["powerBlocks"][spec["blockId"]].update(status="unfinished",operational=False)
    if spec["kind"]=="repair_hub":_data(state)["hubs"][spec["hubId"]].update(status="unfinished",operational=False)
    if order.get("side",job["side"])==job["side"]:
        order.update(status="cancelled",cancelledAt=at.isoformat(),refund=0,reason=reason)
        for part in order.get("components",[]):part.update(status="cancelled",removedAt=at.isoformat())
    _audit(state,at,"cancel",job["id"],reason=reason)
    open_work(state,at)
    return True


def resume_order(state,order,at=None):
    at=clock(at);job=_data(state)["jobs"].get(order["id"])
    check(job is not None and job.get("status") in {"paused","queued"},"Нет приостановленной промышленной работы.")
    job.pop("manualPause",None)
    why=_condition(state,"industry",job,at);check(not why,why)
    open_work(state,at)


def damage_module(state,ident,damage_class,at=None,reason=None):
    at=clock(at);_text(reason,"подтверждённое физическое повреждение")
    check(damage_class in {"damaged","destroyed"},"Укажите фактическое повреждение или уничтожение модуля.")
    close_work(state,at)
    module=find_module(state,ident);check(module is not None,"Физический E-модуль не найден.")
    check(module.get("status")!="absent","Ещё не существующий модуль не имеет физического повреждения.")
    check(module.get("damageClass")!="destroyed" or damage_class=="destroyed","Уничтоженное не становится повреждённым без полной оплаченной работы.")
    module.update(damageClass=damage_class,operational=False,status=damage_class,damageAt=at.isoformat())
    module.setdefault("damageHistory",[]).append(dict(at=at.isoformat(),damageClass=damage_class,reason=reason))
    if module.get("job") and damage_class=="destroyed":
        job=_data(state)["jobs"].get(module["job"])
        if job:
            _release_shift(state,job,at)
            job.update(status="lost",workRate=0,stoppedAt=at.isoformat(),pauseReason="Физический модуль уничтожен во время работы.")
            order=_order(state,job["id"])
            if order:order.update(status="lost",lostAt=at.isoformat())
        module["destroyedDuringJob"]=module.pop("job")
    _audit(state,at,"damage_module",ident,damageClass=damage_class,reason=reason)
    open_work(state,at)


def _configure(state,action,actor,at):
    data=_data(state);kind=action.get("kind");raw=action.get("record")
    check(isinstance(raw,dict),"Нужна фактическая карточка.")
    ident=_text(raw.get("id"),"ID записи");_text(action.get("reason"),"подтверждение фактов")
    if kind=="consumer":
        previous=data["consumers"].get(ident,{})
        row={**deepcopy(previous),**deepcopy(raw)}
        _world(state,row.get("planet"));check(row.get("side") in access.SIDES,"Укажите сторону потребителя.")
        for key in ("mainPowered","functional","running"):check(type(row.get(key)) is bool,"Подтвердите поле "+key+".")
        if previous.get("destroyed"):check(row.get("destroyed") is True,"Разрушенное оборудование нельзя воскресить изменением питания.")
        data["consumers"][ident]=row
    elif kind=="hub":
        hub=data["hubs"].get(ident);check(hub is not None,"Паспорт не создаёт бесплатный ремонтный хаб.")
        passport=deepcopy(raw.get("passport",raw))
        check(isinstance(passport.get("classes"),list) and passport["classes"] and all(isinstance(x,str) and x for x in passport["classes"]),
              "Нужны реальные допустимые классы кораблей.")
        _text(passport.get("zone"),"реальная зона дока")
        check(type(passport.get("safeApproach")) is bool,"Подтвердите фактическую безопасность подхода.")
        passport.update(passportConfirmed=True,confirmedAt=at.isoformat(),confirmedBy=actor)
        hub.update(passport=passport,passportConfirmed=True,needsConfirmation=False)
        import installations
        dock=installations.ensure(state)["docks"].get(hub["dock"])
        if dock:dock.update(**_dock_passport(passport),accessible=passport["safeApproach"],needsConfirmation=False)
    elif kind=="engineer":
        row=data["engineers"].get(ident);check(row is not None,"Карточка не создаёт бесплатный инженерный полк.")
        check(raw.get("planet",row["planet"])==row["planet"],"Перемещение полка требует реального маршрута и времени.")
        if "operational" in raw:check(type(raw["operational"]) is bool,"Подтвердите работоспособность полка.")
        for key in ("operational","available","condition","position"):
            if key in raw:row[key]=deepcopy(raw[key])
    else:raise ValueError("Неизвестный тип промышленного паспорта.")
    _audit(state,at,"configure_"+kind,ident,actor=actor,reason=action["reason"])


def apply(state,action,role,actor=None,rights=None,at=None):
    if not isinstance(action,dict) or not str(action.get("type","")).startswith("industry_"):return False
    at=clock(at);work=deepcopy(state);ensure(work,at=at);close_work(work,at)
    verb=action["type"];data=_data(work)
    p=access.principal(role,actor,rights)
    if verb in {"industry_configure","industry_damage","industry_complete","industry_resume","industry_cancel","industry_adopt_work","industry_arrive_engineer"}:
        check(p["admin"],"Фактические состояния и результаты подтверждает отдельное служебное полномочие A.")
    if verb=="industry_configure":_configure(work,action,actor,at)
    elif verb=="industry_damage":damage_module(work,action.get("id"),action.get("damageClass"),at,action.get("reason"))
    elif verb in {"industry_complete","industry_resume","industry_cancel"}:
        order=_order(work,action.get("id"));check(order is not None,"Нет связанного оплаченного заказа.")
        if verb=="industry_complete":complete_order(work,order,at,action.get("reason"))
        elif verb=="industry_resume":resume_order(work,order,at)
        else:cancel_order(work,order,at,action.get("reason"))
    elif verb=="industry_adopt_work":
        job=data["jobs"].get(action.get("id"));check(job and job["spec"].get("moduleId") and job.get("status") not in FINISHED,"Нет сохранившейся незавершённой экономической работы.")
        _text(action.get("reason"),"подтверждение уцелевшей работы и новых исполнителей")
        side=_world(work,job["spec"]["planet"]).get("owner");check(side in access.SIDES,"Нужен фактический военный владелец.")
        target=_site_quote(work,{**action,"planet":job["spec"]["planet"]},side,at)
        check(target["site"]==job["spec"]["site"],"Наследуется та же реальная площадка; передача не переносит стационарный модуль.")
        original=_order(work,job["id"])
        if original and original.get("side")!=side:
            original.update(status="lost",lostAt=at.isoformat(),workSeconds=job["workSeconds"],
                reason="Утрачен контроль физического объекта; прежняя оплаченная история сохранена.",refund=0)
            for part in original.get("components",[]):part.update(status="lost",lostAt=at.isoformat())
        job.setdefault("ownershipHistory",[]).append(dict(fromSide=job["side"],toSide=side,at=at.isoformat()))
        job["side"]=side
        for key in ("side","site","builders","sector","position","powerSource"):job["spec"][key]=target[key]
        # The original paid order remains attributed to its original payer.
        # The inherited physical work continues without a second payment.
        job.update(status="queued",lastWorkAt=at.isoformat(),workRate=0)
    elif verb=="industry_assign_engineer":
        regiment=data["engineers"].get(action.get("engineer"));check(regiment is not None,"Реальный инженерный полк не найден.")
        check(_manage(role,actor,rights,regiment["side"]),"Назначение полка доступно командованию своей стороны.")
        target=action.get("job")
        if target is not None:
            job=next((j for _,j in _all_jobs(work) if j.get("id")==target),None)
            check(job and job.get("allowEngineer") and job.get("accelerated") and job.get("status") not in FINISHED,
                  "Полк ускоряет только одну допустимую наземную стройку или восстановление.")
            check(regiment.get("status")=="ready" and regiment.get("operational") and regiment.get("available")
                  and regiment.get("planet")==job.get("planet",job["spec"].get("planet")) and regiment["side"]==job["side"],
                  "Полк должен реально прибыть к своей задаче и быть работоспособным.")
            check(not any(e["id"]!=regiment["id"] and e.get("planet")==regiment["planet"] and e.get("assignedJob")
                          and e.get("status")=="ready" for e in data["engineers"].values()),"На одной планете действует максимум один инженерный полк.")
        regiment["assignedJob"]=target
        _audit(work,at,"assign_engineer",regiment["id"],job=target,actor=actor)
    elif verb=="industry_move_engineer":
        regiment=data["engineers"].get(action.get("engineer"));check(regiment is not None,"Реальный полк не найден.")
        check(_manage(role,actor,rights,regiment["side"]),"Нет командирского права на эту переброску.")
        check(regiment.get("status")=="ready" and regiment.get("available"),"Полк уже находится в другой работе или перевозке.")
        import commerce,strategy
        route=commerce._route(work,action.get("route"),regiment["side"],regiment["planet"],action.get("destination"))
        strategy.validate_commerce_route(work,route,regiment["side"],at)
        regiment.update(status="transit",available=False,assignedJob=None,move=dict(route=deepcopy(route),departedAt=at.isoformat(),
            expectedAt=(at+timedelta(hours=route["durationHours"])).isoformat(),destination=route["destination"]))
        _audit(work,at,"move_engineer",regiment["id"],actor=actor)
    elif verb=="industry_arrive_engineer":
        regiment=data["engineers"].get(action.get("engineer"));check(regiment and regiment.get("status")=="transit","Полк не находится в подтверждённой перевозке.")
        move=regiment["move"];check(at>=clock(move["expectedAt"]),"Фактическое время маршрута ещё не прошло.")
        import strategy
        strategy.validate_commerce_route(work,move["route"],regiment["side"],at)
        check(_world(work,move["destination"]).get("owner")==regiment["side"],"Место назначения больше не контролируется своей стороной.")
        check(not any(e["id"]!=regiment["id"] and e.get("planet")==move["destination"] and e.get("status")=="ready" for e in data["engineers"].values()),
              "На этой планете уже действует инженерный полк.")
        regiment.update(planet=move["destination"],status="ready",available=True,arrivedAt=at.isoformat());move["arrivedAt"]=at.isoformat()
    elif verb=="industry_assign_power":
        block=data["powerBlocks"].get(action.get("block"));check(block is not None,"Энергоблок не найден.")
        check(_manage(role,actor,rights,block["side"]),"Назначение питания доступно командованию своей стороны.")
        consumer=action.get("consumer")
        if consumer is not None:
            row=_consumer(work,consumer)
            check(row and row.get("planet")==block["planet"] and row.get("side")==block["side"] and _usable_consumer(row),
                  "Нужен один реально доступный исправный потребитель на той же планете.")
            for other in data["powerBlocks"].values():
                if other.get("consumer")==consumer:other["consumer"]=None
        block["consumer"]=consumer
        _audit(work,at,"assign_power",block["id"],consumer=consumer,actor=actor)
    elif verb=="industry_recharge":
        block=data["powerBlocks"].get(action.get("block"));check(block is not None,"Энергоблок не найден.")
        check(_manage(role,actor,rights,block["side"]),"Перезарядка доступна командованию своей стороны.")
        consumer=_consumer(work,block.get("consumer"))
        check(consumer and consumer.get("mainPowered") is True,"Перезарядка требует восстановленного основного источника.")
        check(block.get("status")=="ready" and not block.get("fullyCharged"),"Блок уже заряжен или проходит подготовку/зарядку.")
        old=data["jobs"].get(block.get("purchase"),{})
        spec=deepcopy(old.get("spec",{}))
        check(spec.get("site") and spec.get("builders"),"Сначала подтвердите реальные исполнители и площадку зарядки.")
        serial=block.get("recharges",0)+1;ident="recharge:"+block["id"]+":"+str(serial)
        spec.update(kind="recharge",blockId=block["id"],consumer=block["consumer"],hours=12)
        job=dict(id=ident,side=block["side"],spec=spec,status="queued",requiredSeconds=SHIFT_SECONDS,workSeconds=0,
                 startedAt=at.isoformat(),paidAt=old.get("paidAt"),price=0)
        _start_charge(work,job,at)
        data["jobs"][ident]=job;register_work(work,job,queue="support:"+ident,kind="recharge",accelerated=False,materials=0,at=at)
        block.update(status="charging",chargeSeconds=0,fullyCharged=False,recharges=serial)
    else:raise ValueError("Неизвестное промышленное действие.")
    open_work(work,at)
    state.clear();state.update(work)
    return True


def project(state,role,actor=None,rights=None,at=None):
    at=clock(at);state=deepcopy(state);settle(state,at);data=_data(state)
    p=access.principal(role,actor,rights);commander=p["admin"] or p["republicCommander"] or p["cisCommander"]
    sides=set(access.SIDES) if p["admin"] else {p["side"]} if p["member"] else set()
    result=dict(staff=p["admin"],canManage=commander,economies=[],jobs=[],engineers=[],powerBlocks=[],hubs=[],consumers=[])
    import logistics
    for row in data["economies"].values():
        if not p["admin"] and row.get("owner") not in sides:continue
        world=_world(state,row["planet"]);addition=income_addition(state,row["planet"])
        level=2 if addition==3 else 1 if addition==1 else 0
        stability={0:0,1:.25,2:.5,3:1,4:1}.get(world.get("stability",0),0)
        base=world.get("economicBase",world.get("incomeBase",world.get("baseIncome",world.get("base",0))))
        current=floor((base+addition)*stability)
        next_add=1 if level==0 else 3 if level==1 else addition
        visible=dict(id=row["id"],planet=row["planet"],level=level,addition=addition,
            currentIncome=world.get("income",current),currentMarginalIncome=current-floor(base*stability),
            nextMarginalIncome=floor((base+next_add)*stability)-current if level<2 else 0,
            freeQ=logistics.stock(state,row["planet"]).get("free",0),workMultiplier=logistics.work_multiplier(state,row["planet"]),
            modules=[{k:deepcopy(v) for k,v in m.items() if k in {"id","level","title","status","damageClass","operational","workProgress","workSeconds"}}
                     for m in row["modules"].values()])
        if commander:visible.update(modules=deepcopy(list(row["modules"].values())),nextPrices=deepcopy(ECONOMY_LEVELS[min(2,level+1)]))
        result["economies"].append(visible)
    public={"id","side","planet","status","operational","available","position","consumer","chargeSeconds","fullyCharged","groundPositions","dock","passportConfirmed","needsConfirmation"}
    for key in ("engineers","powerBlocks","hubs"):
        result[key]=[deepcopy(row) if commander else {k:deepcopy(v) for k,v in row.items() if k in public}
                     for row in data[key].values() if row.get("side") in sides]
    for namespace,job in _all_jobs(state):
        if job.get("side") not in sides or not job.get("materialEngine"):continue
        if commander:
            visible=deepcopy(job)
            if not p["admin"] and job.get("paidBy",job["side"])!=job["side"]:
                for key in ("price","paidAt","tariffVersion"):visible.pop(key,None)
                for key in ("price","tariffVersion"):visible.get("spec",{}).pop(key,None)
            if job.get("status")=="working" and job.get("workRate",0)>0:
                left=(job["requiredSeconds"]-job.get("workSeconds",0))/job["workRate"]
                # The hub has an accelerated ground segment and a fixed orbital
                # segment; its conditional ETA must not divide all 72 hours.
                if job["spec"].get("kind")=="repair_hub" and job.get("phaseIndex",0)==0:
                    left=(24*3600-job["workSeconds"])/job["workRate"]+48*3600
                visible["conditionalCompletionAt"]=(at+timedelta(seconds=max(0,left))).isoformat()
                visible["estimateCondition"]="При неизменных запасе, исполнителях, питании и доступе; будущие поставки не гарантированы."
            shift=job.get("materialShift",{})
            claims=state.get("logistics",{}).get("claims",{})
            visible["reservedMaterial"]=sum(claims.get(cid,{}).get("remaining",0) for cid in shift.get("claims",{}).values())
        else:
            visible={k:deepcopy(job[k]) for k in ("id","planet","status","workSeconds","requiredSeconds","pauseReason","workRate","actualWorkSeconds") if k in job}
        result["jobs"].append(visible)
    consumers=set(data["consumers"])|{b["consumer"] for b in data["powerBlocks"].values() if b.get("consumer")}
    consumers|={"cargo:"+pid for pid,facility in state.get("logistics",{}).get("facilities",{}).items() if facility.get("known") is True}
    for ident in sorted(consumers):
        row=_consumer(state,ident)
        if not row or row.get("side") not in sides:continue
        cycle=data["consumerCycles"].get(ident,{})
        visible={k:deepcopy(row.get(k)) for k in ("id","title","planet","side","mainPowered","functional","running")}
        visible.update(powerAvailable=power_available(state,ident,at),outageSeconds=cycle.get("outageSeconds",0),mainSince=cycle.get("mainSince"))
        result["consumers"].append(visible)
    if commander:
        result["catalog"]={ident:{**deepcopy(row),"prices":{k:v for k,v in row["prices"].items() if k in sides or k=="formula"}}
                           for ident,row in SKUS.items()}
    if p["admin"]:result["audit"]=deepcopy(data["audit"])
    return result
