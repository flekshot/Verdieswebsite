"""Fulfillment and order transitions for the campaign store."""

def _order_action(state,a,role,actor,rights,at):
    # The commerce facade owns shared rules; import them when this operation runs.
    from commerce import (
        REINFORCEMENTS,
        TERMINAL,
        _admin,
        _arrive,
        _audit,
        _combat_recipient,
        _current_recipient,
        _discounts,
        _find,
        _finish_support,
        _fulfill,
        _local_ground,
        _number,
        _operation,
        _pay,
        _payment_quote,
        _physical_module,
        _position,
        _recipient,
        _register_repair,
        _route,
        _text,
        _v30_repair,
        _valid_service,
        _withdraw,
        access,
        check,
        clock,
        complete_material_work,
        ensure,
        industry,
        installations,
        timedelta,
        work_condition,
    )
    c=ensure(state);order=_find(c["orders"],a.get("id"),"Заказ");verb=a["type"][9:]
    p=access.principal(role,actor,rights)
    if verb=="use":
        check(p["admin"] or (p["cisCommander"] and p["side"]==order["side"] and order.get("shop")=="cis_common"),"Нет права использовать запас этого получателя.")
    else:_admin(role)
    # Historical money and completed effects remain idempotent even when a
    # later role change makes further execution require service review.
    if verb=="pay" and order.get("paidAt"):return
    if verb=="complete" and order.get("status")=="completed":return
    if verb=="prepare" and order.get("preparedAt"):return
    if verb in {"pay","prepare","dispatch","arrive","complete","resume","transfer","transfer_arrive"}:
        target=order.get("recipient")
        asset=c["assets"].get(order.get("asset"),{})
        target=asset.get("recipient") or target
        if access.is_autonomous_unit(state,target) and not access.can_procure_unit(state,target,"player",order.get("author"),{"repMember":True,"republic":True}) and order.get("authorRole") not in access.ADMIN_ROLES:
            check(order.get("serviceAuthority")=="admin","Прежний адресный заказ автономным силам требует отдельной служебной проверки A; прежнее право RC не исполняется автоматически.")
    if order.get("category")=="military" and verb!="pay":
        import military
        if military.commerce_action(state,order,verb,a,at):
            _audit(c,at,actor,verb,order["id"],a.get("reason"))
            return
    if _v30_repair(state,order) and verb in {'complete','resume','cancel','withdraw','loss'} and (order.get('workStartedAt') or order.get('arrivedAt')):
        if order.get('status') in TERMINAL:
            check(verb=='complete' and order.get('status')=='completed' or verb in {'cancel','withdraw','loss'},
                  'Завершённый или утраченный ремонт нельзя возобновить.')
            return
        _register_repair(state,order,at)
        if verb=='complete':
            _text(a.get('reason'),'подтверждённый результат')
            industry.close_work(state,at)
            if order.get('status')!='completed':complete_material_work(state,order,at)
        elif verb=='resume':
            check(order.get('status') in {'paused','queued','waiting'},'Нет приостановленной реальной ремонтной работы.')
            check(order.get('materialEngine'),'Подтвердите реальную позицию, место и исполнителей сохранённого ремонта.')
            reason=work_condition(state,order,at);check(not reason,reason or 'Условия ремонта не выполнены.')
            order.pop('manualPause',None);order.update(status='queued',lastWorkAt=at.isoformat())
            if not state.get('_timelineBatch'):industry.open_work(state,at)
        else:
            reason=_text(a.get('reason'),'основание фактической остановки ремонта')
            _withdraw(state,order,at,lost=verb=='loss')
            order.update(status='lost' if verb=='loss' else 'cancelled',reason=reason,refund=0,
                stoppedAt=at.isoformat(),workRate=0)
        _audit(c,at,actor,verb,order['id'],a.get('reason'))
        return
    if _physical_module(order) and verb in {"complete","resume"}:
        if verb=="complete":_physical_module(order).complete_order(state,order,at,a.get("reason"))
        else:_physical_module(order).resume_order(state,order,at)
        _audit(c,at,actor,verb,order["id"],a.get("reason"))
        return
    if _physical_module(order):
        if verb in {"withdraw","transfer","transfer_arrive","battle_start","battle_end"} or verb=="loss" and order.get("arrivedAt"):
            raise ValueError("Инженерный объект не является мобильным пакетом: фиксируйте собственный ущерб объекта или фактическое закрытие работ.")
        if verb=="cancel" and _physical_module(order).cancel_order(state,order,at,a.get("reason")):
            _audit(c,at,actor,verb,order["id"],a.get("reason"))
            return
    if verb=="pay":
        if order.get("paidAt"):return
        check(order.get("plan") and order.get("status")=="reserved","Оплачивается только подтверждённый командирский заказ.")
        # Conditions that could change after confirmation are checked again.
        fresh=_payment_quote(state,order,at)
        old_discount=order.get("discount")
        if old_discount and (not fresh.get("discount") or fresh["discount"]["id"]!=old_discount["id"]):
            c["discountReservations"].pop(old_discount["id"],None)
        order.update(price=fresh["price"],basePrice=fresh["basePrice"],discount=fresh["discount"],quotedAt=at.isoformat())
        if fresh.get("discount"):
            holder=c["discountReservations"].get(fresh["discount"]["id"])
            check(holder in (None,order["id"]),"Скидка уже занята другим заказом.")
            c["discountReservations"][fresh["discount"]["id"]]=order["id"]
        for component in order.get("components",[]):
            if component.get("powerDelta",0)>0 or component.get("slots",0)>0:
                import formations
                formations.guard(state,component["recipient"],component["powerDelta"],component["slots"],component["id"],at)
            if component.get("route"):_route(state,component["route"],order["side"],component.get("source"),component.get("destination"),local_ground=_local_ground(order,component))
        if order.get("discount"):
            offers=_discounts(state,order["side"],{**order,"orderId":order["id"]},at)
            check(any(x["id"]==order["discount"]["id"] and x["amount"]>=order["discount"]["amount"] for x in offers),"Утверждённая скидка недоступна; нужен пересмотр плана.")
        _pay(state,order,at)
    elif verb=="prepare":
        if order.get("preparedAt"):return
        check(order.get("status")=="paid","Сначала оплатите заказ.")
        reason=_text(a.get("reason"),"подтверждение выделения или производства")
        if _physical_module(order):
            _physical_module(order).prepare_order(state,order,a,at)
        physical=a.get("physicalIds",{})
        for component in order.get("components",[]):
            if order["category"] in REINFORCEMENTS or order["category"]=="support":
                ids=physical.get(component["id"],[]) if isinstance(physical,dict) else []
                check(isinstance(ids,list) and len(ids)==sum(component.get("composition",{}).values()) and len(ids)==len(set(ids)),"Укажите реальные разные ID всех выделенных единиц каждой части.")
                check(all(isinstance(x,str) and x for x in ids),"Проверьте ID выделенных единиц.")
                import combat
                check(not combat.physical_in_use(state,ids),"Эти реальные средства уже выделены боевой поддержке; повторный учёт запрещён.")
                import formations
                if hasattr(formations,"assign_physical"):formations.assign_physical(state,component["id"],ids)
                else:
                    others=[x for o in c["orders"] if o["id"]!=order["id"] and o.get("status") not in {"lost","withdrawn"} for part in o.get("components",[]) for x in part.get("physicalIds",[])]
                    check(not set(ids).intersection(others),"Эти физические единицы уже выделены другому заказу.")
                    state["formations"]["reservations"][component["id"]]["physicalIds"]=list(ids)
                component["physicalIds"]=list(ids)
            component["status"]="prepared"
        order.update(status="prepared",preparedAt=at.isoformat(),preparation=reason)
    elif verb=="dispatch":
        check(order.get("status") in {"prepared","in_transit","partially_delivered"},"Подтвердите реальную подготовку заказа.")
        selected=[x for x in order.get("components",[]) if a.get("component") is None or x["id"]==a["component"]]
        for component in selected:
            if component.get("departedAt"):continue
            route=_route(state,component.get("route"),order["side"],component.get("source"),component.get("destination"),local_ground=_local_ground(order,component))
            import strategy
            if hasattr(strategy,"validate_commerce_route") and not _local_ground(order,component):
                strategy.validate_commerce_route(state,route,order["side"],at,allowHostile=order["category"] in {"group","recon","sabotage","route_recon"})
            component.update(status="in_transit",departedAt=at.isoformat(),expectedAt=(at+timedelta(hours=component["durationHours"])).isoformat())
        order.setdefault("departedAt",at.isoformat());order["status"]="in_transit"
    elif verb=="arrive":
        check(order.get("status") in {"in_transit","waiting","partially_delivered","active","working","prepared"},"Заказ не находится в доставке.")
        _arrive(state,order,at,a.get("component"))
    elif verb=="complete":
        if order.get("status")=="completed":return
        check(order.get("paidAt"),"Неоплаченный заказ не исполняется.")
        if order["category"] in {"defense","agreement"}:
            check(order.get("preparedAt"),"Подтвердите выполнение работ или переговоров.")
        else:check(order.get("arrivedAt"),"Сначала подтвердите фактическую доставку.")
        check(order["category"] not in REINFORCEMENTS|{"support","supply","consumable"},"Состав и расходники учитываются отдельными состояниями, не универсальным выполнением.")
        if order["category"] in {"repair","stabilization"}:
            check(_valid_service(state,order) and order.get("workSeconds",0)>=24*3600,"Услуга требует 24 часов фактической работы в допустимых условиях.")
        if order["category"]=="repair":
            import formations
            for component in order.get("components",[]):
                if component.get("powerDelta",0)>0 and not formations.arrive(state,component["id"],at):
                    order.update(status="waiting",reason="Восстановление мощности ожидает объединения получателя.")
                    return
        _text(a.get("reason"),"подтверждённый результат")
        _fulfill(state,order,at,a.get("result"))
        order.update(status="completed",completedAt=at.isoformat(),reason=a["reason"])
        if order["sku"]=="repair_ship":
            installations.complete_asset_repair(state,order["asset"],order["id"],at)
    elif verb=="use":
        if order.get("usedAt"):return
        check(order.get("category")=="consumable" and order.get("status")=="active" and order.get("arrivedAt"),"Нужен реально доставленный неиспользованный расходник.")
        check(a.get("operation",order.get("operation"))==order.get("operation"),"Расходник закреплён за другой задачей.")
        _operation(state,order.get("operation"),order["side"],at)
        if order["sku"]=="droid_repair":
            asset=c["assets"].get(order.get("asset"),{})
            check(asset.get("alive") and asset.get("damaged") and asset.get("kind")=="droid","Комплект не возвращает уничтоженного дроида.")
        order.update(usedAt=at.isoformat(),usedBy=actor,status="deployed" if order["sku"]=="relay" else "completed")
        if order["sku"]=="relay":order["expiresAt"]=(at+timedelta(hours=24)).isoformat()
        else:order["completedAt"]=at.isoformat()
        _fulfill(state,order,at)
    elif verb=="supply_start":
        check(order.get("sku")=="supply" and order.get("arrivedAt"),"Нужен заранее доставленный запас снабжения.")
        if order.get("reserveStartedAt"):return
        recipient=order["recipient"];info=_recipient(state,recipient,order["side"])
        check(info.get("supplied") is False,"Основное снабжение ещё не прервано.")
        interval=c["supplyBreaks"].get(recipient)
        if not interval:
            interval={"startedAt":at.isoformat(),"endsAt":(at+timedelta(hours=48)).isoformat(),"orders":[]}
            c["supplyBreaks"][recipient]=interval
        start=clock(interval["startedAt"]);end=start+timedelta(hours=48)
        check(at<end,"Срок резерва для этого разрыва уже закончился; сначала восстановите основное снабжение.")
        interval["orders"].append(order["id"])
        order.update(reserveStartedAt=start.isoformat(),expiresAt=end.isoformat(),status="active")
    elif verb=="supply_restore":
        recipient=order.get("recipient");info=_recipient(state,recipient,order["side"])
        check(info.get("supplied") is True,"Основное снабжение ещё не восстановлено.")
        c["supplyBreaks"].pop(recipient,None)
        order.update(status="completed",completedAt=at.isoformat())
    elif verb=="battle_start":
        operation=_operation(state,a.get("operation"),order["side"],at)
        if order.get("category")=="support":
            check(a.get("operation")==order.get("operation") or operation.get("battleSource")=="combat" and operation.get("ref")==order.get("operation"),
                  "Обычная поддержка оплачена только для одной указанной операции.")
        for component in order.get("components",[]):
            if a.get("component") and component["id"]!=a["component"]:continue
            if operation.get("battleSource")=="combat":
                check(_combat_recipient(state,operation,_current_recipient(state,component),order["side"],at),
                      "Реальный получатель пакета не участвует в этом контакте.")
            check(component.get("status")=="active" and (not component.get("expiresAt") or at<clock(component["expiresAt"])),"Истёкшее усиление не получает новую задачу.")
            check(not component.get("battle") or component["battle"].get("endedAt"),"Одна физическая часть не участвует одновременно в двух боях.")
            component["battle"]={"operation":a["operation"],"startedAt":at.isoformat()}
    elif verb=="battle_end":
        for component in order.get("components",[]):
            if a.get("component") and component["id"]!=a["component"]:continue
            if component.get("battle") and not component["battle"].get("endedAt"):
                component["battle"]["endedAt"]=at.isoformat()
                if component.get("expiresAt") and at>=clock(component["expiresAt"]):component["status"]="expired"
        if order.get("category")=="support":
            check(any(x.get("battle",{}).get("endedAt") for x in order.get("components",[])),"Сначала подтвердите реальное участие поддержки в её операции.")
            _finish_support(state,order,at)
    elif verb in {"loss","withdraw"}:
        _text(a.get("reason"),"фактическая потеря или вывод")
        if verb=="loss" and a.get("powerLoss") is not None:
            component=_find(order.get("components",[]),a.get("component"),"Часть пакета")
            loss=_number(a["powerLoss"],"реальная потеря мощности",0)
            check(0<loss<=component["powerDelta"],"Потеря не может превосходить сохранившуюся мощность.")
            import formations
            check(hasattr(formations,"loss"),"Учёт частичной потери пакета ещё не подключён.")
            formations.loss(state,component["id"],loss,at=at)
            component["powerDelta"]-=loss
            component.setdefault("losses",[]).append(dict(at=at.isoformat(),power=loss,reason=a["reason"]))
            if component["powerDelta"]==0:component["status"]="lost"
            if all(x.get("status")=="lost" for x in order.get("components",[])):order.update(status="lost",completedAt=at.isoformat())
        else:
            if verb=="withdraw":
                # Withdrawal must have a concrete elapsed return route, not a
                # button that instantly frees slots for another purchase.
                started=access.stamp(a.get("departedAt"));route=_route(state,a.get("route"),order["side"])
                check(started is not None and at>=started+timedelta(hours=route["durationHours"]),"Подтвердите реальный завершённый маршрут вывода.")
                import strategy
                if hasattr(strategy,"validate_commerce_route"):strategy.validate_commerce_route(state,route,order["side"],at)
                selected=[x for x in order.get("components",[]) if a.get("component") is None or x["id"]==a["component"]]
                check(selected and all(_position(state,_current_recipient(state,x))==route["source"] for x in selected),
                      "Обратный маршрут должен начинаться в реальном месте выбранных частей.")
            _withdraw(state,order,at,a.get("component"),lost=verb=="loss")
    elif verb=="cancel":
        if order.get("status")=="cancelled":return
        reason=_text(a.get("reason"),"основание отмены")
        check(not order.get("departedAt") and not order.get("arrivedAt"),"Отправленные или действующие силы требуют реального вывода либо учёта потерь.")
        _withdraw(state,order,at,lost=False)
        order.update(status="cancelled",reason=reason,cancelledAt=at.isoformat(),refund=0)
        if order.get("discount") and not order.get("paidAt"):
            c["discountReservations"].pop(order["discount"]["id"],None)
    elif verb=="resume":
        check(order.get("status")=="paused" and _valid_service(state,order),"Условия возобновления ремонта ещё не выполнены.")
        order.update(status="working",lastWorkAt=at.isoformat())
    elif verb=="transfer":
        component=_find(order.get("components",[]),a.get("component"),"Часть пакета")
        check(component.get("status") in {"active","expired"} and not (component.get("battle") and not component["battle"].get("endedAt")),"Передача недоступна во время боя или доставки.")
        info=_recipient(state,a.get("recipient"),order["side"])
        import formations
        formations.guard(state,info["id"],component["powerDelta"],component["slots"],component["id"],at)
        origin=_position(state,_current_recipient(state,component));destination=_position(state,info["id"])
        check(origin is not None and destination is not None,"Для передачи нужны подтверждённые места обоих получателей.")
        route=_route(state,a.get("route"),order["side"],origin,destination)
        import strategy
        if hasattr(strategy,"validate_commerce_route"):strategy.validate_commerce_route(state,route,order["side"],at)
        component["transfer"]={"recipient":info["id"],"route":route["id"],"departedAt":at.isoformat(),"durationHours":route["durationHours"]}
        component["status"]="transferring"
    elif verb=="transfer_arrive":
        component=_find(order.get("components",[]),a.get("component"),"Часть пакета");transfer=component.get("transfer")
        check(component.get("status")=="transferring" and transfer,"Нет начатой реальной передачи.")
        check(at>=clock(transfer["departedAt"])+timedelta(hours=transfer["durationHours"]),"Время передачи ещё не прошло.")
        destination=_position(state,transfer["recipient"])
        check(destination is not None,"Фактическое место нового получателя неизвестно.")
        route=_route(state,transfer["route"],order["side"],destination=destination)
        import strategy
        if hasattr(strategy,"validate_commerce_route"):strategy.validate_commerce_route(state,route,order["side"],at)
        import formations
        check(hasattr(formations,"transfer"),"Учёт физической передачи ещё не подключён.")
        formations.transfer(state,component["id"],transfer["recipient"],at=at)
        component.setdefault("orderedRecipient",component.get("recipient"))
        component.update(recipient=transfer["recipient"],status="expired" if component.get("expiresAt") and at>=clock(component["expiresAt"]) else "active")
        transfer["arrivedAt"]=at.isoformat()
    else:raise ValueError("Неизвестная команда заказа.")
    _audit(c,at,actor,verb,order["id"],a.get("reason"))

