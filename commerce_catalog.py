"""Canonical catalogs and shop identities for the campaign store."""

CATALOG_VERSION = "2026-12-05"

SHOPS = [
    dict(id="republic_commander", side="republic", title="Командирский магазин Республики", module="SW-26"),
    dict(id="cis_commander", side="cis", title="Командирский магазин КНС", module="SW-27"),
    dict(id="cis_common", side="cis", title="Общий магазин КНС", module="SW-28"),
]
CATALOG = {}


def _sku(ident, title, category, prices, *, scales=(), composition=None, slots=0,
         duration="operation", hours=None, effect="", requirements=(), kinds=()):
    CATALOG[ident] = dict(id=ident, title=title, category=category, prices=prices,
                         scales=list(scales), composition=composition or {}, slots=slots,
                         durationType=duration, durationHours=hours, effect=effect,
                         requirements=list(requirements), recipientKinds=list(kinds))


for _i, (_rep, _cis) in enumerate(((10, 23), (17, 35), (25, 50)), 1):
    _sku(f"group_{_i}", f"Отдельная группа {['I','II','III'][_i-1]}", "group", {"republic": _rep, "cis": _cis},
         kinds=("new_group",), effect="Один самостоятельный запуск; без дополнительного сбора 2/3 ОР.")
for _i, _rep in enumerate((12, 11, 8), 1):
    _sku(f"defense_{_i}", f"Оборона {['0→I','I→II','II→III'][_i-1]}", "defense", {"republic": _rep, "cis": 15},
         kinds=("planet",), duration="permanent", effect="Одна следующая ступень общей обороны своей планеты.")
_sku("recon", "Разведка одной планеты", "recon", {"flat": 5}, hours=72, effect="Один реально полученный снимок; 72 часа от наблюдения.")
_sku("sabotage", "Диверсия", "sabotage", {"flat": 7}, effect="Одна операция; исход не гарантирован.")
for _asset, _title in (("armor", "Бронеподдержка"), ("air", "Авиационная поддержка"), ("orbital", "Орбитальная поддержка")):
    _sku("support_"+_asset, _title, "support", {"flat": 5}, composition={_asset: 1},
         effect="Одно применение этого вида на одну операцию; фактическая доставка обязательна.")
_sku("agreement", "Соглашение с нейтралом", "agreement", {"republic": 5, "cis": 5}, duration="agreement", hours=72,
     effect="Республика 5+2N ОР, КНС 5 ОР. Не покупает владение.")
_PACKS = [
    ("infantry", "Пехотный резерв", "Приданная резервная рота", (4,7), (8,15)),
    ("armor", "Приданная бронегруппа", "Приданная бронерота", (5,9), (9,17)),
    ("artillery", "Артиллерийское усиление", "Приданная артиллерийская батарея", (5,9), (9,17)),
    ("air", "Приданное авиакрыло", "Закреплённое авиакрыло", (6,11), (11,21)),
    ("antiAir", "Зенитное усиление", "Постоянное зенитное усиление", (4,7), (8,15)),
    ("antiArmor", "Противотанковый резерв", "Постоянное противотанковое усиление", (4,7), (8,15)),
]
for _asset, _temp, _perm, _tp, _pp in _PACKS:
    for _prefix, _title, _prices, _duration in (("temp", _temp, _tp, "temporary"), ("perm", _perm, _pp, "permanent")):
        _sku(f"{_prefix}_{_asset}", _title, _duration, dict(zip(("B","A"), _prices)), scales=("B","A"),
             composition={_asset: 1}, slots=1, duration=_duration, hours=48 if _prefix=="temp" else None,
             kinds=("battalion","group","army"), effect="1 / 2 подразделения существующему соединению.",
             requirements=("Утверждённый шаблон", "Фактическая доставка", "Общий Pmax и слоты"))
for _prefix, _title, _price in (("temp","Временный корабль сопровождения",8),("perm","Корабль сопровождения в составе флота",18)):
    _duration = "temporary" if _prefix=="temp" else "permanent"
    _sku(_prefix+"_escort", _title, _duration, {"F":_price}, scales=("F",), composition={"escort":1}, slots=1,
         duration=_duration, hours=48 if _prefix=="temp" else None, kinds=("fleet",), effect="Один корабль существующему флоту.")
for _prefix, _price, _duration in (("temp",16,"temporary"),("perm",30,"permanent")):
    _sku(_prefix+"_fourth", ("Временное" if _prefix=="temp" else "Постоянное")+" усиление двух батальонов 4-й", "complex", {"flat":_price},
         scales=("A",), composition={"infantry":2,"armor":2}, slots=2, duration=_duration,
         hours=48 if _prefix=="temp" else None, kinds=("army",), effect="По пехотному и бронеподразделению каждому из двух батальонов.")
for _prefix, _price, _duration in (("temp",12,"temporary"),("perm",24,"permanent")):
    _sku(_prefix+"_air_cover", ("Временное" if _prefix=="temp" else "Постоянное")+" воздушное прикрытие армии", "complex", {"flat":_price},
         scales=("A",), composition={"antiAir":2,"air":1}, slots=2, duration=_duration,
         hours=48 if _prefix=="temp" else None, kinds=("army",), effect="Два подразделения ПВО и одно общее авиаподразделение, без копирования.")
for _id, _title, _price, _effect in (
    ("repair_light","Ремонт лёгкой машины",3,"Одна уцелевшая лёгкая машина, вне боя у ремонтного пункта."),
    ("repair_heavy","Ремонт тяжёлой машины / летательного аппарата",5,"Одна уцелевшая тяжёлая машина или летательный аппарат."),
    ("repair_ship","Ремонт корабельной подсистемы",7,"Одна повреждённая подсистема, не весь корабль.")):
    _sku(_id,_title,"repair",{"flat":_price},duration="service",hours=24,effect=_effect)
_sku("transport","Транспортный рейс подкрепления","transport",{"flat":4},effect="Один существующий обычный пакет; реальный маршрут и транспорт.")
_sku("route_recon","Разведка стратегического маршрута","route_recon",{"flat":3},effect="Только фактически обследованный маршрут, не вся планета.")
_sku("supply","Дополнительный запас снабжения","supply",{"B":4,"A":7,"F":8},scales=("B","A","F"),duration="reserve",hours=48,
     kinds=("battalion","group","army","fleet"),effect="48 часов от фактического разрыва снабжения после доставки; без сложения сроков.")
_sku("stabilization","Гражданская стабилизация","stabilization",{"flat":4},duration="service",hours=24,
     kinds=("planet",),effect="+1 стабильности своей планете, максимум 4; общая попытка раз в 72 часа.")
for _id, _title, _price, _duration, _hours, _effect in (
    ("ammo","Боекомплект полевой группы",2,"single_use",None,"Только фактически израсходованный обычный боезапас назначенной группы."),
    ("energy","Энергоячейки / запас горючего",2,"single_use",None,"Местный дефицит группы или одной уцелевшей машины; не заправка флота."),
    ("droid_repair","Комплект полевого ремонта дроидов",2,"single_use",None,"Стабилизация одного уцелевшего дроида перед эвакуацией; без возвращения в бой."),
    ("engineering","Инженерный комплект",3,"single_use",None,"Одна малая полевая задача; не восстановление инфраструктуры."),
    ("relay","Полевой ретранслятор",2,"deployed",24,"Локальная связь назначенной группы до конца операции или 24 часов."),
    ("evacuation","Эвакуационное оснащение",2,"single_use",None,"Одна существующая группа повреждённых дроидов и имеющийся транспорт.")):
    _sku(_id,_title,"consumable",{"flat":_price},duration=_duration,hours=_hours,effect=_effect,kinds=("group","asset","person"))

# LEAD-034 extends the same voted catalogue and treasury. Structures are
# planetary objects, not field-army enhancement packages or two-slot items.
import installations
for _kind, _template_row in installations.TEMPLATES.items():
    _sku("structure_"+_kind, _template_row["title"], "construction", _template_row["prices"],
         duration="service", hours=_template_row["hours"], kinds=("planet",),
         effect="Один реальный комплект позиции; доставка и рабочие часы после прибытия материалов.")
for _id, _title, _category in (
    ("structure_repair", "Ремонт отдельной повреждённой установки", "installation_repair"),
    ("structure_rebuild", "Повторная постройка уничтоженной установки", "installation_repair"),
    ("infrastructure_restore", "Восстановление конкретной военной инфраструктуры", "infrastructure"),
    ("fleet_overhaul", "Капитальный ремонт уцелевших кораблей флота", "overhaul")):
    _sku(_id, _title, _category, {"formula": "LEAD-034"}, duration="service",
         effect="Точная смета по подтверждённому объекту или ведомости; без восстановления неизвестных потерь.")
_sku("military_scorch", "Выжженная земля: один военный объект", "military", {"flat": 4}, duration="service",
     effect="Одна реальная инженерная задача по доступному контролируемому объекту.")
_sku("military_strike", "Самостоятельный орбитальный удар", "military", {"republic": 12, "cis": 9}, duration="service",
     effect="Один объект: открытие и материалы включены. Только реальный десантный флот.")

# Accepted v3.0 projects use the same treasury and frozen-order path.
import logistics
import industry
import reserve as reserve_army
for _module in (logistics,industry,reserve_army):
    for _ident,_row in _module.CATALOG_DEFS.items():
        _sku(_ident,_row['title'],_row['category'],_row['prices'],hours=_row.get('hours'),
             duration=_row.get('durationType','service'),effect=_row.get('effect','Физическая оплаченная работа по LEAD-036.'))
