/* Administrator-only counterfactual. Ordinary roles never request a full-state forecast. */
(() => {
  'use strict';
  const root=document.querySelector('#content');
  let generation=0;
  const api=(path,extra={})=>{
    const params=new URLSearchParams(extra),query=new URLSearchParams(location.search),campaign=query.get('campaign');
    if(campaign)params.set('campaign',campaign);
    if(window.RIM_DEMO){params.set('preview_role',query.get('preview_role')||'RC');params.set('preview_phase',query.get('preview_phase')||'active');}
    return '/api/'+path+'?'+params.toString();
  };
  const admin=()=>Boolean(window.OuterShell?.session?.()?.state?.access?.admin);
  function attach(){
    if(!admin()||location.hash!=='#economy'||root.querySelector('[data-forecast]')||!root.querySelector('.stats'))return;
    const panel=document.createElement('details');panel.className='panel forecast-panel gap-top';panel.dataset.forecast='';
    const summary=document.createElement('summary');summary.textContent='Прогноз дохода при смене контроля';
    const main=document.createElement('div');main.className='forecast-body';
    const desc=document.createElement('p');desc.textContent='Сценарный расчёт администратора для исходных миров воюющих сторон: полный контроль, восстановленное производство, снятая блокада и стабильность 3 из 4. Захват не выдаёт новый запас ЕС: без доставленного Q новый мир не приносит доход. Единственный центральный штаб не заменяется автоматически; E-модули и уничтоженные объекты не восстанавливаются прогнозом. Это не фактический результат и не начисление ОР.';
    const choices=document.createElement('div');choices.className='forecast-choices';
    const result=document.createElement('p');result.setAttribute('aria-live','polite');
    const valid=(token,seq)=>admin()&&window.OuterShell.accessKey()===token&&seq===generation&&root.contains(panel);
    const redraw=async()=>{
      const token=window.OuterShell.accessKey(),seq=++generation;if(!token||!admin())return;
      const flip=Array.from(choices.querySelectorAll(':checked'),n=>n.value).join(',');
      try{
        const resp=await fetch(api('forecast',{flip}),{cache:'no-store'});if(!resp.ok)throw Error();
        const {income}=await resp.json();if(valid(token,seq))result.textContent='Расчёт за общие 24 часа · Республика '+income.republic+' ОР · КНС '+income.cis+' ОР';
      }catch{if(valid(token,seq))result.textContent='Не удалось получить прогноз. Повторите выбор.';}
    };
    panel.addEventListener('toggle',async()=>{
      if(!panel.open||choices.children.length||!admin())return;
      const token=window.OuterShell.accessKey(),seq=++generation;if(!token)return;
      try{
        const resp=await fetch(api('state'),{cache:'no-store'});if(!resp.ok)throw Error();
        const {state}=await resp.json();if(!valid(token,seq))return;
        for(const p of (state.planets||[]).filter(p=>!p.originalNeutral&&!p.isNeutral)){
          const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.value=p.id;
          label.append(input,document.createTextNode(p.name));choices.append(label);
        }
        await redraw();
      }catch{if(valid(token,seq))result.textContent='Не удалось загрузить миры.';}
    });
    choices.addEventListener('change',redraw);main.append(desc,choices,result);panel.append(summary,main);root.querySelector('.stats').after(panel);
  }
  new MutationObserver(attach).observe(root,{childList:true});attach();
})();
