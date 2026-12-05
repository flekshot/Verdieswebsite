/* Lightweight atlas renderer. Orbital textures are shipped with the application. */
(() => {
  'use strict';
  const SVG = 'http://www.w3.org/2000/svg';
  const path = document.currentScript && document.currentScript.src;
  const art = path ? new URL('./art/', path).href : './art/';
  function artUrl(filename) {
    return window.OuterRimArt?.[filename] ?? art+filename;
  }
  const stateByHost = new WeakMap();
  const compactWidth = 640;
  const layout = {
    wide: {
      size: [800, 510],
      nodes: {
        "ord-cestus":[65,90,17], "orto-plutonia":[145,188,23], abafar:[72,315,20], ukio:[349,70,17],
        molavar:[465,246,18], rodia:[602,80,17], christophsis:[720,252,19],
        ryloth:[492,417,18], hypori:[329,360,20], geonosis:[650,406,22],
        mandalore:[247,129,16], toydaria:[407,158,16], "nal-hutta":[661,166,16], "ord-mantell":[200,338,17]
      }
    },
    compact: {
      size: [420,750],
      nodes: {
        "ord-cestus":[60,65,14], "orto-plutonia":[90,167,18], abafar:[46,290,15], ukio:[328,65,14],
        molavar:[312,317,15], rodia:[188,275,14], christophsis:[69,560,16],
        ryloth:[316,574,16], hypori:[197,470,17], geonosis:[191,660,18],
        mandalore:[205,116,15], toydaria:[320,191,15], "nal-hutta":[129,418,15], "ord-mantell":[108,374,15]
      }
    }
  };
  const names = new Set(Object.keys(layout.wide.nodes));

  function svg(tag, attrs = {}, content) {
    const el = document.createElementNS(SVG, tag);
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
    if (content != null) el.textContent = content;
    return el;
  }
  function html(tag, cls) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    return el;
  }
  function control(icon, label, action) {
    const btn = html('button', 'om-tool');
    btn.type = 'button';
    btn.setAttribute('aria-label', label);
    btn.title = label;
    const el = svg('svg',{viewBox:'0 0 24 24','aria-hidden':'true',fill:'none',stroke:'currentColor','stroke-width':1.65,'stroke-linecap':'round','stroke-linejoin':'round'});
    el.append(svg('path',{d:icon}));
    btn.append(el); btn.addEventListener('click', action);
    return btn;
  }
  function side(p) { return p.control || 'unknown'; }
  const affiliations = {
    republic: ['Республика', 'M0 -5 5 4H-5Z'],
    cis: ['КНС', 'M-3 -4.5H3L5 0 3 4.5H-3L-5 0Z'],
    neutral: ['Независимые', 'M0 -4.5a4.5 4.5 0 1 1 0 9a4.5 4.5 0 1 1 0 -9Z'],
    contested: ['Оспаривается', 'M0 -5 5 0 0 5 -5 0Z'],
    unheld: ['Без контроля', 'M-4 -4H4V4H-4Z'],
    unknown: ['Нет данных', 'M-4 0H4'],
  };
  function affiliationMark(key) {
    return svg('path', {class:'om-affiliation-mark', d:affiliations[key][1]});
  }
  function getRoute(pair) {
    return Array.isArray(pair) ? pair : [pair.from ?? pair.a, pair.to ?? pair.b];
  }
  function clamped(x, lo, hi) { return Math.min(hi, Math.max(lo, x)); }

  const formationKinds={fleet:{label:'Флот'},army:{label:'Армия'}};
  const formationSides={republic:'Республика',cis:'КНС'};
  const unitGlyphs=Object.freeze({
    'republic/fleet':Object.freeze({body:'M0 -9 11 7 4 5 0 7 -4 5 -11 7Z',detail:'M0 -6V4M-6 4 -3 2M6 4 3 2'}),
    'cis/fleet':Object.freeze({body:'M-4 -9H4L9 -6 11 -1 9 5 5 8H2V4L5 2V-2L2 -5H-2L-5 -2V2L-2 4V8H-5L-9 5 -11 -1 -9 -6Z M-1 -1H1V2H-1Z',detail:'M-7 -4 -6 -5M7 -4 6 -5'}),
    'republic/army':Object.freeze({body:'M-10 -2 -5 -6H4L8 -3H12V-1H9L7 3H4L7 8H4L1 4H-3L-5 8H-8L-6 3H-10Z',detail:'M-6 -2H3M-9 7H-6M5 7H8'}),
    'cis/army':Object.freeze({body:'M-10 3 -8 -2 -5 -3 -3 -6H2L4 -4H10V-2H5L8 1 11 3 10 7H-10Z',detail:'M-8 5H8M-5 1H4'}),
  });
  function formationSilhouette(side,kind) {
    return unitGlyphs[side+'/'+kind]||null;
  }
  function formationIcon(side,kind) {
    const glyph=formationSilhouette(side,kind); if(!glyph)return '';
    return '<svg class="game-unit-icon" viewBox="-13 -10 26 20" aria-hidden="true" focusable="false"><path class="om-unit-body" d="'+glyph.body+'"/><path class="om-unit-detail" d="'+glyph.detail+'"/></svg>';
  }

  // Hulls and engine trails identify the formation. The timetable sets its speed.
  const flightVariants=Object.freeze({
    'republic-fleet':{hull:'M17 0 -12 -10 -10 -5 -17 -4 -17 4 -10 5 -12 10Z',detail:'M12 0H-14 M-9 -6 -3 -3 M-9 6 -3 3',wake:'M-16 -2H-33 M-18 2H-30'},
    'republic-army':{hull:'M13 0 6 -5 1 -5 -3 -10 -12 -10 -9 -4 -14 -3 -14 3 -9 4 -12 10 -3 10 1 5 6 5Z',detail:'M7 0H-10 M-8 -7H-4 M-8 7H-4',wake:'M-12 -7H-25 M-15 0H-32 M-12 7H-25'},
    'cis-fleet':{hull:'M8 -10 1 -13 -8 -11 -14 -5 -14 5 -8 11 1 13 8 10 4 5 -1 8 -6 6 -8 2 -8 -2 -6 -6 -1 -8 4 -5Z M16 0 10 -3 6 0 10 3Z',detail:'M-11 -3V3 M-7 -8 -2 -10 M-7 8 -2 10',wake:'M-13 -6Q-23 -7 -28 -3 M-13 6Q-23 7 -28 3 M-16 0H-34'},
    'cis-army':{hull:'M13 0 9 -3 3 -3 1 -9 -10 -9 -15 -5 -15 -2 -5 -2 -3 0 -5 2 -15 2 -15 5 -10 9 1 9 3 3 9 3Z',detail:'M-11 -5H-2 M-11 5H-2 M-2 0H9',wake:'M-15 -4H-25l-4 -2 M-15 4H-25l-4 2 M-20 0H-32'},
  });
  const flightEdgeKey=(a,b)=>a<b?a+'/'+b:b+'/'+a;
  function flightCurve(a,b) {
    const [x,y]=a,[u,v]=b,dx=u-x,dy=v-y;
    const bend=Math.max(Math.abs(dx),Math.abs(dy))>218?-.035:.025;
    const k=(x<u||x===u&&y<v)?bend:-bend;
    return 'Q'+((x+u)/2-dy*k)+' '+((y+v)/2+dx*k)+' '+u+' '+v;
  }
  function flightPlan(unit,nodes,edges) {
    const path=unit.route;
    if(unit.status!=='transit'||!Array.isArray(path)||path.length<2||path.length>30||
       path[0]!==unit.origin||path[path.length-1]!==unit.objective||new Set(path).size!==path.length)return;
    const variant=flightVariants[unit.side+'-'+unit.kind];
    if(!variant||!path.every(p=>typeof p==='string'&&Object.hasOwn(nodes,p)))return;
    const drawnEdges=path.slice(1).map((id,i)=>edges.get(flightEdgeKey(path[i],id)));
    if(drawnEdges.some(edge=>!edge))return;
    const points=path.map(id=>nodes[id]);
    const d='M'+points[0].slice(0,2).join(' ')+points.slice(1).map((p,i)=>flightCurve(points[i],p)).join(' ');
    return {variant,d,blocked:unit.arrivalBlocked||drawnEdges.some(e=>e.blocked),
      start:Date.parse(unit.departedAt),end:Date.parse(unit.readyAt)};
  }
  function flightShip(variant) {
    const ship=svg('g',{class:'om-flight-ship'});
    ship.append(svg('path',{class:'om-flight-wake',d:variant.wake}),
      svg('path',{class:'om-flight-hull',d:variant.hull}),
      svg('path',{class:'om-flight-detail',d:variant.detail}));
    return ship;
  }
  const arrivalTime=new Intl.DateTimeFormat('ru-RU',{timeZone:'Europe/Moscow',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
  function flightDuration(ms) {
    const minutes=Math.round(ms/60000),hours=Math.floor(minutes/60);
    return [hours&&hours+' ч',minutes%60&&minutes%60+' мин'].filter(Boolean).join(' ')||'меньше минуты';
  }
  function addFlight(unit,plan,planets,layer,labels) {
    const {variant,d,blocked,start,end}=plan;
    const flight=svg('g',{class:'om-flight om-flight-'+unit.side+' om-flight-'+unit.kind,'data-flight-variant':unit.side+'-'+unit.kind});
    const title=svg('title'),course=svg('path',{class:'om-flight-course',d}),label=html('li');
    layer.append(flight); flight.append(title,course); labels.append(label);
    const name=unit.name||formationKinds[unit.kind].label;
    const route=name+' · '+planets.get(unit.origin).name+' → '+planets.get(unit.objective).name;
    function status(mode,text) {
      if(flight.dataset.flightState===mode)return;
      flight.dataset.flightState=mode;
      title.textContent=label.textContent=route+' · '+text;
    }
    if(blocked){status('delayed','перелёт задержан');return;}
    if(!Number.isFinite(start)||!Number.isFinite(end)||end<=start){
      status('untimed','расписание перелёта не подтверждено');return;
    }
    const eta='перелёт '+flightDuration(end-start)+' · расчётное прибытие '+arrivalTime.format(end)+' МСК';
    const ship=flightShip(variant),length=course.getTotalLength();
    flight.append(ship);
    return now=>{
      const distance=length*clamped((now-start)/(end-start),0,1);
      const point=course.getPointAtLength(distance);
      const before=course.getPointAtLength(Math.max(0,distance-.5)),after=course.getPointAtLength(Math.min(length,distance+.5));
      const angle=Math.atan2(after.y-before.y,after.x-before.x)*180/Math.PI;
      ship.setAttribute('transform','translate('+point.x+' '+point.y+') rotate('+angle+')');
      if(now>=end){status('awaited','ожидается подтверждение прибытия');return Infinity;}
      if(now<start){status('scheduled','ожидается вылет · '+eta);return start-now;}
      status('active',eta);
      return end-now;
    };
  }


  const noPosition=new Set(['transit','unplaced']);
  function projectFormations(state) {
    const access=state?.access;
    return Object.values(state?.council?.units||{}).filter(u=>
      u&&!u.sighting&&Object.hasOwn(formationKinds,u.kind)&&Object.hasOwn(formationSides,u.side)&&
      (access?.admin||u.side===access?.side)&&!['split','closed','destroyed'].includes(u.status)
    ).map(({name,side,kind,status,planet,origin,objective,route,departedAt,readyAt,arrivalBlocked})=>({
      name,side,kind,status,planet:noPosition.has(status)?null:(planet||null),
      ...(status==='transit'?{origin,objective,route:Array.isArray(route)?route.slice():null,departedAt,readyAt,arrivalBlocked:Boolean(arrivalBlocked)}:{}),
    }));
  }
  function formationGroups(units,planet) {
    return Object.keys(formationKinds).flatMap(kind=>Object.keys(formationSides).map(side=>({
      kind,side,units:units.filter(u=>u.planet===planet&&u.kind===kind&&u.side===side),
    }))).filter(g=>g.units.length);
  }

  class Atlas {
    constructor(host, opts) {
      this.host = host;
      this.frame = html('div','om-frame');
      this.frame.setAttribute('role','region'); this.frame.setAttribute('aria-label','Интерактивная карта систем');
      this.viewport = html('div','om-viewport');
      this.viewport.style.setProperty('--om-starfield', 'url("' + artUrl('stars.webp') + '")');
      this.canvas = svg('svg',{class:'om-canvas',preserveAspectRatio:'xMidYMid meet',role:'group','aria-label':'Системы и маршруты сектора'});
      this.tools = html('div','om-tools');
      this.tools.setAttribute('role','group'); this.tools.setAttribute('aria-label','Масштаб карты');
      this.zoom=1; this.offset=[0,0]; this.compact=host.getBoundingClientRect().width < compactWidth;
      const zoomIn=()=>this.setZoom(this.zoom*1.35);
      const zoomOut=()=>this.setZoom(this.zoom/1.35);
      this.plus=control('M12 5v14M5 12h14','Приблизить карту',zoomIn);
      this.minus=control('M5 12h14','Отдалить карту',zoomOut);
      this.fit=control('M4 9V5h4m8 0h4v4m0 6v4h-4m-8 0H4v-4','Показать весь сектор',()=>{this.offset=[0,0];this.setZoom(1);});
      this.tools.append(this.minus,this.plus,this.fit);
      this.legend=html('div','om-legend');
      this.legend.setAttribute('role','group');
      this.legend.setAttribute('aria-label','Контроль систем');
      this.keys=new Map();
      for (const [key,[label]] of Object.entries(affiliations)) {
        const piece=html('span','om-key om-'+key);
        const mark=svg('svg',{viewBox:'-7 -7 14 14','aria-hidden':'true'});
        mark.append(affiliationMark(key));
        piece.append(mark,label); this.legend.append(piece); this.keys.set(key,piece);
      }
      this.flightLabel=html('ul','om-flight-label');
      this.flightLabel.hidden=true;
      const footer=html('div','om-footer');
      this.viewport.append(this.canvas);
      footer.append(this.legend,this.tools,this.flightLabel);
      this.frame.append(this.viewport,footer);
      this.transferPanel=html('details','om-transfer section-body');
      host.replaceChildren(this.frame,this.transferPanel); this.update(opts);
      this.watcher=new ResizeObserver(entries=>{
        if (!this.host.isConnected) {this.watcher.disconnect();return;}
        const width=entries[0].contentRect.width;
        const compact=width<compactWidth;
        if (width && compact!==this.compact) {this.compact=compact;this.offset=[0,0];this.draw();}
      });
      this.watcher.observe(host);
      this.canvas.addEventListener('pointerdown',e=>this.beginPan(e));
      this.canvas.addEventListener('pointermove',e=>this.movePan(e));
      this.canvas.addEventListener('pointerup',e=>this.endPan(e));
      this.canvas.addEventListener('pointercancel',e=>this.endPan(e));
      this.canvas.addEventListener('focusin',e=>{
        const id=e.target.dataset.world;
        if(id)this.highlightRoutes(id);
        if(id&&this.zoom>1)this.revealNode(id);
      });
      this.canvas.addEventListener('focusout',e=>{
        if(!this.canvas.contains(e.relatedTarget))this.highlightRoutes(this.hoveredWorld);
      });
    }
    update(opts) {
      this.opts=opts;
      this.planets=new Map((opts.planets||[]).map(p=>[p.id,p]));
      const sides=new Set([...this.planets.values()].map(p=>this.affiliation(p)));
      for(const [key,piece] of this.keys)piece.hidden=!sides.has(key);
      this.frame.classList.toggle('om-compact',this.compact);
      this.updateTransfers();
      this.draw();
    }
    updateTransfers() {
      const panel=this.transferPanel;
      if(typeof this.opts.onTransfer!=='function') {
        panel.open=false;
        panel.hidden=true;
        panel.replaceChildren();
        this.transferDraft=null;
        return;
      }
      panel.hidden=false;
      const previous=this.transferDraft||{};
      const choices=this.opts.transfers||[];
      const title=html('summary');
      title.textContent='Переброска сил КНС';
      panel.replaceChildren(title);
      if(!choices.length) {
        const msg=html('p','line-hint');
        msg.textContent='Нет доступной подтверждённой переброски. Проверьте готовность соединений, снабжение и открытые маршруты.';
        panel.append(msg);
        return;
      }
      const makeOption=(label,value)=> {
        const option=html('option');option.value=value;option.textContent=label;return option;
      };
      const label=(title,input)=> {
        const wrapper=html('label','field');const caption=html('span');
        caption.textContent=title;wrapper.append(caption,input);return wrapper;
      };
      const form=html('form','stack gap-top');
      const units=html('select');
      for(const row of choices) units.append(makeOption(row.name+' · '+row.originName,row.unit));
      if(choices.some(row=>row.unit===previous.unit)) units.value=previous.unit;
      const destination=html('select');
      const route=html('p','line-hint');
      route.setAttribute('aria-live','polite');
      const submit=html('button','btn primary');
      submit.type='submit';submit.textContent='Проверить и подтвердить';
      const unit=()=>choices.find(row=>row.unit===units.value);
      const target=()=>unit()?.destinations.find(option=>option.planet===destination.value);
      const save=()=> {
        submit.disabled=!target();
        route.textContent=target()?'Маршрут: '+target().names.join(' → '):'Доступных маршрутов нет.';
        this.transferDraft={unit:units.value,planet:destination.value};
      };
      const showDestinations=(preferred)=> {
        const targets=unit()?.destinations||[];
        destination.replaceChildren(...targets.map(option=>makeOption(option.name,option.planet)));
        if(targets.some(option=>option.planet===preferred)) destination.value=preferred;
        save();
      };
      showDestinations(previous.planet||this.opts.selected?.id||this.opts.selected);
      units.addEventListener('change',()=>showDestinations(destination.value));
      form.addEventListener('input',save);
      form.addEventListener('change',save);
      form.addEventListener('submit',e=> {
        e.preventDefault();
        if(!target())return;
        this.opts.onTransfer?.({type:'council_map_transfer',unit:units.value,planet:destination.value});
      });
      form.append(label('Соединение',units),label('Система назначения',destination),route,submit);
      panel.append(form);
    }
    draw() {
      clearTimeout(this.flightTimer);
      const def=this.compact?layout.compact:layout.wide;
      this.space=def.size; this.nodes=def.nodes;
      this.frame.classList.toggle('om-compact',this.compact);
      this.canvas.setAttribute('viewBox','0 0 '+this.space.join(' '));
      const focusedId=this.canvas.contains(document.activeElement)?document.activeElement.dataset.world:null;
      this.canvas.replaceChildren();
      this.world=svg('g',{class:'om-world'});
      this.canvas.append(this.world);
      const selected=this.opts.selected?.id||this.opts.selected;
      const routes=this.opts.routes||[];
      const blocked=this.opts.blockedEdges||[];
      const drawnEdges=new Map();
      this.linksByWorld=new Map();
      this.worldButtons=new Map();
      this.highlightedWorld=null;
      this.hoveredWorld=null;
      for(const pair of routes) {
        const [a,b]=getRoute(pair);
        if(!this.nodes[a]||!this.nodes[b]||!this.planets.has(a)||!this.planets.has(b)) continue;
        const pa=this.planets.get(a), pb=this.planets.get(b);
        const sa=side(pa), sb=side(pb);
        const [x,y]=this.nodes[a], [u,v]=this.nodes[b];
        const isBlocked=pa.blocked||pb.blocked||pair.blocked===true||blocked.some(([u,v])=>(u===a&&v===b)||(u===b&&v===a));
        const route=svg('g',{class:'om-route-wrapper'});
        const d='M'+x+' '+y+' '+flightCurve([x,y],[u,v]);
        const edgeKey=flightEdgeKey(a,b);
        drawnEdges.set(edgeKey,{blocked:Boolean(isBlocked||drawnEdges.get(edgeKey)?.blocked)});
        const cls=isBlocked?'blocked':sa===sb&&['republic','cis'].includes(sa)?sa:'front';
        const path=svg('path',{d,fill:'none',class:'om-edge om-edge-'+cls,'data-from':a,'data-to':b});
        route.append(path);
        for(const [world,other] of [[a,b],[b,a]]){
          if(!this.linksByWorld.has(world))this.linksByWorld.set(world,[]);
          this.linksByWorld.get(world).push({path,other,blocked:isBlocked});
        }
        route.append(svg('title',{},pa.name+' — '+pb.name+(isBlocked?' · блокада':'')));
        this.world.append(route);
      }
      for(const [id,p] of this.planets) {
        const loc=this.nodes[id]; if(!loc) continue;
        const [x,y,r]=loc;
        const chosen=id===selected;
        const groupsHere=formationGroups(this.opts.formations||[],id);
        const stationed=groupsHere.flatMap(g=>g.units);
        const affiliation=this.affiliation(p);
        const node=svg('g',{transform:'translate('+x+' '+y+')',class:'om-node om-'+affiliation+(chosen?' om-active':'')+(p.blocked?' om-blocked':''),role:'button',tabindex:'0','aria-pressed':String(chosen),'aria-label':p.name+', '+(p.controlLabel||affiliations[affiliation][0])+(p.blocked?', блокада':'')+(stationed.length?', '+stationed.map(u=>u.name).join(', '):'')});
        node.dataset.world=id;
        this.worldButtons.set(id,node);
        const near=(this.linksByWorld.get(id)||[]).map(link=>this.planets.get(link.other).name+(link.blocked?' (маршрут перекрыт)':''));
        node.setAttribute('aria-description',near.length?'Соседние системы на карте: '+near.join(', '):'На этой карте соседние системы не показаны.');
        node.addEventListener('pointerenter',e=>{
          if(e.pointerType==='touch')return;
          this.hoveredWorld=id;
          this.highlightRoutes(id);
        });
        node.addEventListener('pointerleave',e=>{
          if(e.pointerType==='touch')return;
          this.hoveredWorld=null;
          this.highlightRoutes(this.canvas.contains(document.activeElement)?document.activeElement.dataset.world:null);
        });
        node.append(svg('title',{},p.name+' · '+(p.controlLabel||'Нет подтверждённых данных')));
        node.append(svg('circle',{r:r+13,class:'om-target'}));
        node.append(svg('circle',{r:r+4.5,class:'om-focus-ring'}));
        node.append(svg('circle',{r:r+.8,class:'om-atmosphere'}));
        // Transparent safety padding of the orbital artwork is approximately seven percent.
        const imageRadius=r*1.16;
        if(!names.has(id)) {
          node.append(svg('circle',{r:r*.81,class:'om-neutral-world'}));
          node.append(svg('path',{d:'M'+(-r*.54)+' 0H'+(r*.54)+'M0 '+(-r*.54)+'V'+(r*.54),class:'om-neutral-meridian'}));
        } else node.append(svg('image',{x:-imageRadius,y:-imageRadius,width:imageRadius*2,height:imageRadius*2,href:artUrl(id+'.webp'),'pointer-events':'none'}));
        node.append(svg('circle',{r:r+3.8,class:'om-ownership',pathLength:100,transform:'rotate(42)'}));
        if(chosen) {
          const reticle=svg('g',{class:'om-reticle','aria-hidden':'true'});
          reticle.append(svg('circle',{r:r+8,class:'om-select-ring'}));
          for(let k=0;k<4;k++) reticle.append(svg('path',{d:'M0 '+(-r-9)+'v-3',transform:'rotate('+k*90+')',class:'om-tick'}));
          reticle.append(svg('circle',{r:r+12,class:'om-selection-wave'}));
          node.append(reticle);
        }
        if(p.blocked||p.control==='contested'){
          const signal=svg('g',{class:'om-contact-beacon',transform:'translate('+(r+7)+' '+(-r-7)+')','aria-hidden':'true'});
          signal.append(svg('title',{},p.blocked?'Подтверждена блокада':'Контроль оспаривается'),svg('circle',{r:5.5,class:'om-contact-wave'}),svg('circle',{r:3,class:'om-contact-core'}));
          node.append(signal);
        }
        if(p.blocked) node.append(svg('path',{d:'M-5 -3l10 6m0 -6l-10 6',class:'om-blockade-indicator',transform:'translate('+(r+3)+' '+(-r+1)+')'}));
        for(const [kindIndex,kind] of Object.keys(formationKinds).entries()){
          const groups=groupsHere.filter(g=>g.kind===kind);
          groups.forEach((g, index)=>{
            const edge=x<75?1:-1; const badgeX=edge*(r+(edge>0?24:11)+index*34), badgeY=kindIndex===0?-14:15;
            const badge=svg('g',{transform:'translate('+badgeX+' '+badgeY+')',class:'om-formation om-formation-'+g.side+' om-formation-'+kind,'data-side':g.side,'data-kind':kind});
            const glyph=formationSilhouette(g.side,kind);
            badge.append(svg('title',{},formationSides[g.side]+' · '+formationKinds[kind].label+': '+g.units.map(u=>u.name).join(', ')),
              kind==='fleet'?svg('path',{class:'om-formation-shape',d:'M -16 -3 L -12 -11 H 11 L 16 -5 V 5 L 11 11 H -12 L -16 3Z'}):svg('rect',{class:'om-formation-shape',x:-16,y:-11,width:32,height:22,rx:4}),
              svg('path',{class:'om-unit-body',d:glyph.body}),svg('path',{class:'om-unit-detail',d:glyph.detail}));
            if(g.units.length>1){
              badge.append(svg('rect',{class:'om-unit-count-tab',x:7,y:-15,width:14,height:11,rx:3}),
                svg('text',{class:'om-unit-count','text-anchor':'middle',x:14,y:-6.8},String(g.units.length)));
            }
            node.append(badge);
          });
        }
        const marker=svg('g',{transform:'translate('+(r*.74)+' '+(-r*.74)+')','aria-hidden':'true'});
        marker.append(svg('circle',{r:6.4,class:'om-mark-back'}),affiliationMark(affiliation));
        node.append(marker);
        const upper=this.compact&&id==='ryloth';
        const label=svg('text',{x:0,y:upper?-r-10:r+(chosen?22:18),'text-anchor':'middle',class:'om-planet-label'},p.name||id);
        node.append(label);
        const agreement=(this.opts.agreements||[]).find(a=>a.planet===id&&a.status==='active');
        if(p.isNeutral&&agreement)node.append(svg('text',{x:0,y:r+33,'text-anchor':'middle',class:'om-agreement-label'},'Соглашение · '+(agreement.side==='cis'?'КНС':'Республика')));
        const groups=(this.opts.offensives||[]).filter(g=>g.planet===id&&g.status==='active');
        groups.slice(0,3).forEach((group,i)=>{
          const badge=svg('g',{transform:'translate('+(r+12)+' '+(-r-6+i*25)+')',class:'om-offensive om-offensive-'+group.side,'aria-label':group.title+' · уровень '+group.tier});
          badge.append(svg('circle',{r:12}),svg('text',{'text-anchor':'middle',y:4},'⚔\uFE0E'.repeat(group.tier)));
          node.append(badge);
        });
        if(groups.length>3)node.append(svg('text',{x:r+12,y:-r+80,'text-anchor':'middle',class:'om-agreement-label'},'+'+(groups.length-3)));
        node.addEventListener('click',()=>this.select(id));
        node.addEventListener('keydown',e=>{
          if(e.key==='Enter'||e.key===' '){e.preventDefault();this.select(id);return;}
          const k=['ArrowRight','ArrowDown','ArrowLeft','ArrowUp'].indexOf(e.key);
          if(k>=0){e.preventDefault();this.focusNearest(id,k);}
        });
        this.world.append(node);
      }
      this.drawFlights(drawnEdges);
      this.setTransform();
      this.highlightRoutes(selected);
      this.worldButtons.get(focusedId)?.focus({preventScroll:true});
    }
    highlightRoutes(id){
      const world=id||this.opts.selected?.id||this.opts.selected||null;
      if(world===this.highlightedWorld)return;
      for(const link of this.linksByWorld.get(this.highlightedWorld)||[]){
        link.path.classList.remove('om-adjacent');
        this.worldButtons.get(link.other)?.classList.remove('om-neighbour');
      }
      for(const link of this.linksByWorld.get(world)||[]){
        link.path.classList.add('om-adjacent');
        this.worldButtons.get(link.other)?.classList.add('om-neighbour');
      }
      this.highlightedWorld=world;
    }
    drawFlights(edges) {
      this.flightLabel.replaceChildren();
      const layer=svg('g',{class:'om-flight-layer',role:'group','aria-label':'Подтверждённые перелёты'});
      this.world.append(layer);
      const movements=[];
      for(const unit of this.opts.formations||[]){
        const plan=flightPlan(unit,this.nodes,edges);
        if(!plan)continue;
        const move=addFlight(unit,plan,this.planets,layer,this.flightLabel);
        if(move)movements.push(move);
      }
      this.flightLabel.hidden=!layer.childElementCount;
      if(!movements.length)return;
      const clock=this.opts.now||Date.now;
      const tick=()=>{
        if(!layer.isConnected)return;
        const now=clock(),remaining=Math.min(...movements.map(move=>move(now)));
        if(Number.isFinite(remaining)){
          const interval=window.matchMedia('(prefers-reduced-motion: reduce)').matches?60000:1000;
          this.flightTimer=setTimeout(tick,Math.min(remaining,interval));
        }
      };
      tick();
    }
    affiliation(planet) {
      const key=side(planet);
      return Object.hasOwn(affiliations,key)?key:'unknown';
    }
    revealNode(id) {
      const [x,y]=this.nodes[id], [width,height]=this.space;
      const screenX=(x-width/2)*this.zoom+width/2+this.offset[0];
      const screenY=(y-height/2)*this.zoom+height/2+this.offset[1];
      this.offset[0]+=clamped(screenX,70,width-70)-screenX;
      this.offset[1]+=clamped(screenY,48,height-48)-screenY;
      this.setTransform();
    }
    focusNearest(id,k) {
      const [x,y]=this.nodes[id];const vectors=[[1,0],[0,1],[-1,0],[0,-1]];
      const [vx,vy]=vectors[k]; let best,lowest=Infinity;
      for(const [n] of this.planets) {
        if(n===id||!this.nodes[n])continue;
        const [xx,yy]=this.nodes[n], dx=xx-x,dy=yy-y;
        const across=Math.abs(dx*vy-dy*vx); const ahead=dx*vx+dy*vy;
        if(ahead<=0)continue;
        const score=Math.hypot(dx,dy)+across*1.9;
        if(score<lowest){best=n;lowest=score;}
      }
      if(best) this.world.querySelector('[data-world="'+best+'"]')?.focus();
    }
    select(id) {
      const changed=id!==(this.opts.selected?.id||this.opts.selected);
      if(this.opts.onSelect){this.opts.onSelect(id);}
      else{this.opts={...this.opts,selected:id};this.draw();}
      if(changed&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches){
        this.world.querySelector('.om-active .om-selection-wave')?.animate(
          [{opacity:.9,transform:'scale(.82)'},{opacity:0,transform:'scale(1.28)'}],{duration:320});
      }
    }
    setZoom(next) {
      this.zoom=clamped(next,1,2.45);
      if(this.zoom<1.005){this.zoom=1;this.offset=[0,0];}
      this.setTransform();
    }
    setTransform() {
      const [w,h]=this.space;
      const centerX=w/2, centerY=h/2;
      const limX=centerX*(this.zoom-1),limY=centerY*(this.zoom-1);
      this.offset=[clamped(this.offset[0],-limX,limX),clamped(this.offset[1],-limY,limY)];
      this.world.setAttribute('transform','translate('+(centerX+this.offset[0])+' '+(centerY+this.offset[1])+') scale('+this.zoom+') translate('+-centerX+' '+-centerY+')');
      this.minus.disabled=this.zoom<=1;this.plus.disabled=this.zoom>=2.45;
      this.frame.classList.toggle('om-zoomed',this.zoom>1);
    }
    beginPan(e) {
      if(this.zoom<=1||e.target.closest('.om-node')||e.button!==0)return;
      this.drag={id:e.pointerId,x:e.clientX,y:e.clientY,offset:[...this.offset]};
      this.canvas.setPointerCapture(e.pointerId); this.frame.classList.add('om-dragging');
    }
    movePan(e) {
      if(!this.drag||this.drag.id!==e.pointerId)return;
      const px=this.canvas.getBoundingClientRect();
      const pxScale=Math.min(px.width/this.space[0],px.height/this.space[1]);
      this.offset=[this.drag.offset[0]+(e.clientX-this.drag.x)/pxScale,this.drag.offset[1]+(e.clientY-this.drag.y)/pxScale];
      this.setTransform();
    }
    endPan(e) {
      if(this.drag?.id!==e.pointerId)return;
      this.drag=null;this.frame.classList.remove('om-dragging');
      if(this.canvas.hasPointerCapture(e.pointerId))this.canvas.releasePointerCapture(e.pointerId);
    }
  }
  window.OuterMap={
    projectFormations, formationGroups, formationSilhouette, formationIcon,
    render(el, opts) {
      if(!el)return;
      const current=stateByHost.get(el);
      if(current && el.contains(current.frame)) {current.update(opts);return;}
      current?.watcher.disconnect();
      stateByHost.set(el,new Atlas(el,opts));
    },
    openTransfer(el,origin) {
      const current=el&&stateByHost.get(el);
      const option=current?.opts?.transfers?.find(x=>x.origin===origin);
      if(!option)return;
      current.transferDraft={unit:option.unit};
      current.transferPanel.open=true;
      current.updateTransfers();
      current.transferPanel.scrollIntoView({block:'nearest'});
      current.transferPanel.querySelector('select')?.focus({preventScroll:true});
    },
    planetArt(el,planet) {
      if(!el)return;
      const id=planet?.id||planet;
      el.classList.add('om-art');
      el.classList.toggle('om-neutral-art',!names.has(id));
      if(!names.has(id)){
        el.replaceChildren();
        const mark=html('div','om-neutral-portrait');mark.setAttribute('role','img');mark.setAttribute('aria-label','Условная орбитальная схема · '+(planet?.name||id));el.append(mark);
        return;
      }
      el.querySelector('.om-neutral-portrait')?.remove();
      const existing=el.querySelector('.om-orbit-photo');
      const img=existing||html('img','om-orbit-photo');
      img.src=artUrl(id+'-orbit.webp');
      img.alt=planet?.name?'Орбитальный вид — '+planet.name:'Орбитальный вид';
      img.decoding='async';img.width=570;img.height=250;
      if(!existing)el.prepend(img);
    }
  };
})();
