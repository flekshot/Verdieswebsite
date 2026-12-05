"""Purchase quotation for the campaign store."""

def _quote(state,item,role,actor,rights,at,shop=None,skip_limits=False,*,planning=False):
    # The commerce facade owns shared rules; import them when this operation runs.
    from commerce import (
        CATALOG,
        COMMON_PACKAGES,
        REINFORCEMENTS,
        SHOPS,
        TERMINAL,
        _assigned,
        _auto_physical_fields,
        _automatic_route,
        _combat_recipient,
        _components,
        _composition,
        _day, _in_order_day,
        _discounts,
        _feature_repair_busy,
        _find,
        _ground_battle,
        _integer,
        _number,
        _operation,
        _physical_module,
        _position,
        _recipient,
        _repair_ship,
        _route,
        _sabotage_target, _opposing_agreement, AGREEMENT_UNAVAILABLE,
        _shop_for,
        _shops_for,
        _side,
        _template,
        _v30_repair,
        _world,
        access,
        check,
        clock,
        deepcopy,
        ensure,
        industry,
        installations,
        repair_point_condition,
        reserve_army,
        timedelta,
    )
    check(isinstance(item,dict),"Нужна конкретная позиция заказа.")
    ident=item.get("sku");sku=CATALOG.get(ident)
    check(sku is not None,"Такого товара нет в утверждённом каталоге.")
    side=_side(role,actor,rights,item.get("side"))
    scale=item.get("scale")
    if sku["scales"]:
        check(scale in sku["scales"],"Выберите допустимый масштаб Б/А/Ф.")
    else:
        check(scale in (None,""),"Этот товар не имеет армейского или флотского варианта.")
        scale=None
    expected_shop=_shop_for(sku,side,scale)
    check(expected_shop is not None,"Позиция не продаётся этой стороне.")
    shop=shop or item.get("shop") or expected_shop
    check(shop in _shops_for(sku,side,scale),"Позиция относится к другому магазину.")
    access_module=next(s["module"] for s in SHOPS if s["id"]==shop)
    check(access.can_view(access_module,role,actor,rights),"Нет допуска к этому магазину.")
    if "quantity" in item:check(item["quantity"]==1,"Каждая строка задаёт один конкретный пакет; добавьте отдельную позицию.")
    item=_auto_physical_fields(state,item,side,at)
    if ident in {"transport","route_recon"} and item.get("route") and not item.get("source"):
        route=ensure(state)["routes"].get(item["route"])
        if route and route.get("side")==side:item["source"]=route["source"]
    row={k:deepcopy(item[k]) for k in ("recipient","template","source","route","routes","transport","operation","target","planet","stage","asset","repairPoint","cargo","cargoComponent","title",
        "site","objectId","builders","crew","targetKinds","protectedObject","dock","position","manifest","schedule",
        "capability","unit","targetObject","durationHours","militarySpec","moduleId","engineerId","blockId","consumer","hubId","hub","dockPosition","groundPosition","passport","ship","slot","maintenanceAccepted","targetPlanet","target","planet","jobSpec","factory","family","familyId") if k in item}
    row.update(sku=ident,side=side,shop=shop,scale=scale,category=sku["category"],title=sku["title"],
               durationType=sku["durationType"],durationHours=sku["durationHours"],composition=_composition(sku,scale),slots=sku["slots"],quantity=1)
    price=sku["prices"].get(scale,sku["prices"].get(side,sku["prices"].get("flat")))
    category=sku["category"];c=ensure(state);recipient=row.get("recipient")
    if _physical_module(row) or category=="military":
        if category=="military":
            import military
            patch=military.quote_order(state,item,side,role,actor,rights,at)
        elif _physical_module(row) is reserve_army:
            patch=reserve_army.quote_order(state,item,side,role,actor,rights,at,planning=planning)
        else:patch=_physical_module(row).quote_order(state,item,side,role,actor,rights,at)
        check(isinstance(patch,dict),"Нужна подтверждённая фактическая смета.")
        row.update(patch)
        _number(row.get("price"),"полная смета")
        row.setdefault("basePrice",row["price"]);row.setdefault("components",[])
        row.setdefault("powerDelta",0);row.setdefault("slots",0)
        row.update(discount=None,quotedAt=at.isoformat(),rule=patch.get("rule","LEAD-036"),tariffVersion=patch.get("tariffVersion",installations.TARIFF if category in installations.CATEGORIES else "v3.0/LEAD-036"))
        if ident=="engineer_regiment" and not skip_limits:
            day=_day(state,at,planning=planning)
            check(not any(o.get("side")==side and (o.get("category") in REINFORCEMENTS or o.get("sku")=="engineer_regiment") and _in_order_day(o,day) and (o.get("paidAt") or o.get("status")=="reserved") for o in c["orders"]),"Один новый постоянный/временный пакет или инженерный полк за общие 24 часа.")
        return row
    check(price is not None,"Для этого варианта нет утверждённой цены.")
    planet_id=row.get("planet") or row.get("target")
    if category in {"defense","agreement","stabilization"}:
        planet_id=planet_id or recipient
        world=_world(state,planet_id);row["planet"]=planet_id;row["recipient"]=planet_id
        if category in {"defense","stabilization"}:
            check(world.get("owner")==side,"Услуга доступна только своей планете.")
        if category=="defense":
            check(world.get("defense")==int(ident[-1])-1,"Нужно купить именно следующую ступень обороны.")
            check(world.get("supplied") and world.get("garrison"),"Повышение обороны требует снабжения и собственного гарнизона.")
        if category=="agreement":
            check(world.get("originalNeutral") or world.get("isNeutral"),"Это не исходно нейтральный мир.")
            opposing=_opposing_agreement(state,planet_id,side,at)
            if access.principal(role,actor,rights)["admin"]:
                check(world.get("owner")=="neutral","Соглашение сохраняет независимость и не покупается для захваченного мира.")
                check(not opposing,"У мира уже действует соглашение другой стороны.")
            else:
                check(world.get("owner")=="neutral" and not opposing,AGREEMENT_UNAVAILABLE)
            if side=="republic":
                price+=2*sum(bool(p.get("originalNeutral") or p.get("isNeutral")) and p.get("owner")=="republic" for p in state.get("planets",[]))
        if category=="stabilization":
            check(world.get("stability",4)<4,"Стабильность уже максимальна.")
            check(world.get("supplied") and not world.get("blocked") and not _ground_battle(state,planet_id),"Для стабилизации нужны контроль, снабжение и отсутствие наземного боя/блокады.")
            previous=c["stabilizationAttempts"].get(planet_id)
            check(not previous or at>=clock(previous)+timedelta(hours=72),"Общая попытка стабилизации этой планеты доступна раз в 72 часа.")
            shared=state.get("features",{}).get("cooldowns",{}).get(planet_id+"/civil",{})
            check(not shared.get("nextAt") or at>=clock(shared["nextAt"]),"Местная услуга уже использует общий 72-часовой интервал стабилизации.")
    elif category=="sabotage":
        planet_id=_sabotage_target(state,row,side,at,access.principal(role,actor,rights)["admin"])
        row.update(planet=planet_id,recipient=planet_id)
    elif category in {"group","recon"}:
        world=_world(state,planet_id);row["planet"]=planet_id
        if category=="recon":
            check(world.get("owner")!=side,"Разведка требует подходящей чужой цели.")
            row["recipient"]=planet_id
        if category=="group":
            row["recipient"]="new_group";row["tier"]=int(ident[-1])
            stage=_integer(row.get("stage"),"целевой рубеж")
            check(stage<len(world.get("stages",[])) and world["stages"][stage].get("owner")!=side,"Нужен существующий вражеский рубеж.")
            check(stage==0 or world["stages"][stage-1].get("owner")==side,"Сначала нужен реальный доступ к предыдущему рубежу.")
            if side=="cis" and not skip_limits:
                reserve_army.guard_daily_quota(state,at,item.get('orderId'),planning=planning)
    if not row.get("template") and category in REINFORCEMENTS|{"support","consumable"}:
        row["template"]=next((t["id"] for _,t in sorted(c["templates"].items()) if t.get("sku")==ident
            and t.get("approved") is True and t.get("scale") in (None,scale) and t.get("side") in (None,side)),None)
    info=None;template={};delta=0;components=[]
    if category in REINFORCEMENTS or category in {"support","supply"}:
        info=_recipient(state,recipient,side)
        if shop!="cis_common":
            check(access.can_procure_unit(state,recipient,role,actor,rights),"Нет права адресно снабжать или усиливать это соединение.")
        if scale:
            compatible={"B":{"battalion","group"},"A":{"army"},"F":{"fleet"}}[scale]
            check(info.get("kind") in compatible,"Масштаб покупки не соответствует реальному получателю.")
        if ident in {"temp_fourth","perm_fourth"}:
            check(side=="republic" and len(info.get("battalions",[]))==2,"Комплекс предназначен только двум батальонам 4-й армии.")
        if category in REINFORCEMENTS or category=="support":
            template,delta=_template(state,row.get("template"),sku,scale)
            components=_components(state,row,sku,info,template,delta)
            import formations
            for component in components:
                formations.guard(state,component["recipient"],component["powerDelta"],component["slots"],at=at)
            if category in REINFORCEMENTS and not skip_limits:
                day=_day(state,at,planning=planning)
                check(not any(o.get("side")==side and (o.get("category") in REINFORCEMENTS or o.get("sku")=="engineer_regiment") and _in_order_day(o,day)
                              and (o.get("paidAt") or o.get("status")=="reserved") for o in c["orders"]),"На сторону разрешён один новый пакет усиления за общие 24 часа.")
        if category=="supply":
            check(not any(o.get("recipient")==recipient and o.get("sku")=="supply" and o.get("status") not in TERMINAL|{"expired","quoted"} for o in c["orders"]),"Для этого соединения уже есть действующий или ожидаемый запас.")
    if category=="repair":
        asset=c["assets"].get(row.get("asset") or recipient)
        check(asset is not None and asset.get("side")==side and asset.get("alive") is True and asset.get("damaged") is True,"Нужен собственный уцелевший повреждённый объект.")
        reserve_army.guard_repair(state,asset.get('recipient'))
        kinds={"repair_light":{"light"},"repair_heavy":{"heavy","air"},"repair_ship":{"ship_system"}}[ident]
        check(asset.get("kind") in kinds and not asset.get("inBattle"),"Объект не подходит для этой услуги или участвует в бою.")
        installations.guard_asset_repair(state,asset,item.get("orderId"))
        row["asset"]=asset["id"];row["recipient"]=asset.get("recipient") or recipient
        if shop!="cis_common" and row.get("recipient"):
            check(access.can_command_unit(state,row["recipient"],role,actor,rights),"Нет права адресно ремонтировать это соединение.")
        if _v30_repair(state,row):
            check(asset.get('repairPoint') and asset.get('repairAvailable') is True,'Нужна реальная действующая ремонтная позиция.')
            check(asset.get('location'),'Фактическое место ремонтируемого объекта требует подтверждения.')
            reason=repair_point_condition(state,asset['repairPoint'],side,asset['location'],asset['kind'],at)
            check(not reason,reason or 'Паспорт ремонтной позиции недоступен.')
            point=c['repairPoints'][asset['repairPoint']]
            row['planet']=asset['location']
            row['jobSpec']=dict(kind='ship_repair' if ident=='repair_ship' else 'tech_repair',planet=asset['location'],
                repairPoint=asset['repairPoint'],position=point['position'],domain=point['domain'],hours=24,
                physicalExecutors=list(point['physicalIds']))
            row['tariffVersion']=industry.TARIFF
            if ident=='repair_ship':
                ship=_repair_ship(state,asset);dock=state.get('installations',{}).get('docks',{}).get(point.get('dock'),{})
                check(ship and ship.get('alive') is True and ship.get('location')==asset['location'],
                      'Нужен реальный уцелевший корабль в подтверждённом месте ремонта.')
                check(ship.get('class') in dock.get('classes',[]),'Класс реального корабля не допускается паспортом дока.')
        else:
            check(asset.get("repairPoint") and asset.get("repairAvailable") is True and asset.get("supplied") is True,"Нужен работающий подходящий ремонтный пункт со снабжением.")
        check(not asset.get("featureTask") and not _feature_repair_busy(state,asset),"Единица или ремонтная позиция уже занята задачей планетарной особенности.")
        check(not any(o.get("asset")==asset["id"] and o.get("category")=="repair" and o.get("status") not in TERMINAL|{"quoted"} for o in c["orders"]),"Этот объект уже занимает ремонтную позицию.")
        if not _v30_repair(state,row):
            check(not any(o.get("repairPoint")==asset["repairPoint"] and o.get("category")=="repair" and o.get("status") not in TERMINAL|{"quoted"} for o in c["orders"]),"Ремонтная позиция уже занята.")
        row["repairPoint"]=asset["repairPoint"]
        delta=_number(asset.get("repairPower"),"восстанавливаемый прирост мощности")
        if row.get("recipient"):
            import formations
            formations.guard(state,row["recipient"],delta,0,at=at)
            components=[dict(recipient=row["recipient"],powerDelta=delta,slots=0,composition={})]
    if category=="support":
        battle=_operation(state,row.get("operation"),side,at)
        if battle.get("battleSource")=="combat":
            check(_combat_recipient(state,battle,recipient,side,at),"Получатель поддержки должен реально участвовать именно в назначенном бою.")
        check(not any(o.get("sku")==ident and o.get("operation")==row.get("operation") and o.get("status") not in {"cancelled","quoted"} for o in c["orders"]),"Этот вид поддержки данной операции уже заказан.")
        import strategy
        validator=getattr(strategy,"validate_commerce_support",None)
        if validator:validator(state,row,at)
    if category=="transport":
        cargo=_find(c["orders"],row.get("cargo"),"Фактически существующий груз")
        check(cargo.get("side")==side and cargo.get("paidAt") and cargo.get("category") in REINFORCEMENTS,"Рейс не создаёт перевозимое подкрепление.")
        parts=cargo.get("components",[])
        if len(parts)>1:
            _find(parts,row.get("cargoComponent"),"Одна фактическая часть груза для одного рейса")
        check(not any(o.get("sku")=="transport" and o.get("cargo")==cargo["id"] and o.get("cargoComponent")==row.get("cargoComponent")
                      and o.get("status") not in {"cancelled","quoted","lost"} for o in c["orders"]),"Этот груз уже закреплён за отдельным рейсом.")
    if shop=="cis_common":
        _operation(state,row.get("operation"),side,at)
        if not (access.principal(role,actor,rights)["admin"] or access.principal(role,actor,rights)["cisCommander"]):
            check(_assigned(state,actor,side,row.get("recipient"),row.get("operation"),at),"Получатель и операция не назначены этому участнику.")
        if ident=="supply":check(info.get("kind")=="group","Общий магазин снабжает только существующую отдельную группу КНС.")
        if ident in COMMON_PACKAGES:
            check(scale=="B" and info.get("kind")=="group","Разрешённый Б-пакет поступает только существующей назначенной отдельной группе КНС.")
        if category=="consumable":
            asset_recipient=c["assets"].get(row.get("recipient"))
            if asset_recipient:
                check(asset_recipient.get("side")==side and asset_recipient.get("alive"),"Нужен существующий уцелевший получатель КНС.")
            else:
                common_info=_recipient(state,row.get("recipient"),side)
                check(common_info.get("kind")=="group","Расходник не снабжает произвольно выбранную основную армию или флот.")
            template,delta=_template(state,row.get("template"),sku,scale)
            check(delta==0,"Обычный расходник не создаёт боевое усиление.")
            row["composition"]=deepcopy(template.get("composition",{}))
            if ident in {"droid_repair","energy"} and row.get("asset"):
                asset=c["assets"].get(row["asset"])
                check(asset and asset.get("side")==side and asset.get("alive")
                      and row.get("recipient") in (asset["id"],asset.get("recipient")),
                      "Нельзя обеспечивать уничтоженный или чужой объект.")
                if ident=="droid_repair":check(asset.get("kind")=="droid" and asset.get("damaged"),"Комплект предназначен уцелевшему повреждённому дроиду.")
            if ident=="droid_repair":check(row.get("asset"),"Укажите конкретного уцелевшего повреждённого дроида.")
    # Local defense and diplomatic confirmation have no invented travel duration.
    if category not in {"defense","agreement"}:
        if not components:
            components=[dict(recipient=row.get("recipient"),powerDelta=0,slots=0,composition=row["composition"])]
        for component in components:
            rid=(row.get("routes") or {}).get(component["recipient"],row.get("route"))
            destination=row['planet'] if _v30_repair(state,row) else planet_id if category in {"group","sabotage","recon","stabilization"} else _position(state,component["recipient"])
            if category=="consumable" and component["recipient"] in c["assets"]:
                check(destination,"Укажите фактическую позицию получателя расходника.")
            if category in REINFORCEMENTS|{"support","supply"}:check(destination is not None,"Фактическая позиция получателя ещё не задана.")
            local=_v30_repair(state,row) and ident!='repair_ship' and row.get('source')==destination
            if not rid and destination:
                route=_automatic_route(state,side,destination,at,hostile=category in {"group","recon","sabotage","route_recon"},
                    local_ground=_v30_repair(state,row) and ident!="repair_ship",source=row.get("source"))
                rid=route["id"]
                if len(components)==1:row.update(route=rid,source=route["source"])
                else:row.setdefault("routes",{})[component["recipient"]]=rid
                local=_v30_repair(state,row) and ident!="repair_ship" and route["source"]==destination
            else:
                route=_route(state,rid,side,row.get("source"),destination,local_ground=local)
            import strategy
            validator=getattr(strategy,"validate_commerce_route",None)
            if validator and not local:validator(state,route,side,at,allowHostile=category in {"group","recon","sabotage","route_recon"})
            component.update(route=rid,durationHours=route["durationHours"],destination=route["destination"],source=route["source"],transport=route["transport"])
    row.update(components=components,powerDelta=delta)
    import strategy
    surcharge=getattr(strategy,"commerce_sabotage_surcharge",None)
    if ident=="sabotage" and surcharge:
        row["surcharge"]=surcharge(state,row,at)
        price+=row["surcharge"]
    row["basePrice"]=price
    offers=_discounts(state,side,row,at)
    discount=offers[0] if offers else None
    row["discount"]={k:deepcopy(discount[k]) for k in ("id","source","amount","reason") if k in discount} if discount else None
    row["price"]=max(0,price-(discount["amount"] if discount else 0))
    row["quotedAt"]=at.isoformat()
    return row

