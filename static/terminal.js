/* Orbital command deck: decorative only. It never requests or mutates game state. */
(()=>{
 "use strict";
 const screens=Object.freeze({
  hq:["Командная палуба","","orbits","M-70 13C-42-37 14-50 67-13S90 27 36 42-46 54-70 13Z M-18-17A28 28 0 1 0 36-9A28 28 0 0 0-18-17Z M-62 12 74-15"],
  council:["Канал командования","Выбери приказ, направление или разведданные.","relay","M0-51 49-18 29 47H-29L-49-18Z M0-51V35 M-49-18 29 47 M49-18-29 47 M-39 6H39 M-20-10A21 21 0 0 1 20-10 M-30-20A35 35 0 0 1 30-20"],
  front:["Тактическая обстановка","Проверь угрозы, атаки и готовность резервов.","radar","M-60-30 0-49 61-30 54 28 0 53-54 28Z M-44-22 0-36 45-22 36 21 0 37-36 21Z M-48 21-27 4-10 14 9-21 26-9 49-30 M-3 15H3V21H-3Z"],
  ops:["Оперативная палуба","","jump","M-65 33-16-2 2-36 30-57 52-56 49-32 28-4-7 11-27 31Z M-63 7-14-14 M-44 53-6 28 M21 1 10 34-17 42-6 17 M-11-3-31 6-25-24 8-35 M17-28A9 9 0 1 0 35-28A9 9 0 0 0 17-28"],
  armies:["Реестр соединений","Открой состав, позиции и задачи доступных тебе сил.","ranks","M-66 37-53 20H-18L-6 26H25V33H-5L-9 43H-44L-49 49H-64L-59 40Z M-27 3-8-44 14-52 46-5 17-11 0-4-10-10Z M2-38V-16 M34 36 49 23 62 30 55 47 39 48Z"],
  economy:["Финансовый терминал","Проверь, откуда поступают ресурсы и на что они уходят.","credits","M-52 23V-11H-34V23 M-22 23V-34H-4V23 M8 23V-23H26V23 M38 23V-53H56V23 M-62 33H66 M-53 47H57"],
  resources:["Логистический узел","Проверь маршруты, запасы и развитие планет.","cargo","M-70 12-55-10-6-10 1 2H58L72 14 58 26H-59Z M-42-10V-27H-22V-10 M-18-10V-27H1V-10 M10 2V-16H30V2 M34 2V-16H54V2 M-58 42H54 M-50 18H39"],
  commerce:["Торговый терминал","Открой предложение и проверь цену перед заказом.","crates","M-59-27-33-45-5-27V7L-33 24-59 7Z M-59-27-33-11-5-27 M-33-11V24 M-4-8 22-26 51-8V27L22 44-4 27Z M-4-8 22 9 51-8 M22 9V44 M-46-34-20-17 M8-17 35 2"],
  journal:["Архив кампании","Посмотри, какие решения приняты и что изменилось.","archive","M-61 36H53L66 48H-52Z M-59 28V-35L-17-48 19-36 56-46V26L19 39-17 28Z M-17-48V28 M19-36V39 M-50-21-26-29 M-50-7-26-15 M-50 6-26-2 M27-18 47-24 M27-4 47-10"],
  reference:["Бортовой справочник","Открой нужное правило или игровую механику.","databank","M-52-43H45L58-29V41H-52Z M-37-29H37V22H-37Z M-27-17H25 M-27-4H25 M-27 9H8 M-33 34H-25 M-17 34H-9 M-1 34H7"],
  admin:["Консоль ведущего","Управление кампанией и доступом игроков.","secure","M0-58 50-37V8L36 33 0 54-36 33-50 8V-37Z M-25-8H25V23H-25Z M-15-8V-21A15 15 0 0 1 15-21V-8 M0 3V13"]
 });
 const rail=Object.freeze({hq:"field",council:"field",front:"field",ops:"field",armies:"field",economy:"base",resources:"base",commerce:"base",journal:"archive",reference:"archive",admin:"archive"});
 const skin=(access)=>access?.admin===true?"staff":access?.side==="republic"?"republic":access?.side==="cis"?"cis":"neutral";
 const label={staff:"Канал ведущего",republic:"Республиканский канал",cis:"Канал КНС",neutral:"Канал штаба"};
 function artwork(view){
  const row=Object.hasOwn(screens,view)&&screens[view];
  if(!row)return "";
  return '<svg class="terminal-art" viewBox="0 0 320 156" preserveAspectRatio="xMidYMid meet" aria-hidden="true" focusable="false"><g class="terminal-engraving"><path d="M17 25h30l8-8h154l12 12h74M24 128h69l16 11h133l8-11h45"/><circle cx="206" cy="79" r="63"/><circle cx="206" cy="79" r="51"/><path d="M206 7v144M111 79h182" stroke-dasharray="3 7"/><circle cx="108" cy="79" r="2"/><circle cx="293" cy="79" r="2"/><circle cx="62" cy="46" r="1.5"/><circle cx="87" cy="100" r="1.5"/><circle cx="285" cy="43" r="1.5"/></g><g transform="translate(206 79)" class="terminal-glyph terminal-glyph-'+row[2]+'"><path class="terminal-holo-back" d="'+row[3]+'"/><path class="terminal-holo-front" d="'+row[3]+'"/></g></svg>';
 }
 function scene(view,access,part){
  const row=Object.hasOwn(screens,view)&&screens[view];
  if(!row)return "";
  const band='<div class="terminal-scope"><span class="terminal-kicker"><i aria-hidden="true"></i>'+row[0]+'</span><span class="terminal-scope-label">'+label[skin(access)]+'</span></div>';
  const cue=row[1]?'<p class="terminal-cue">'+row[1]+'</p>':"";
  return part==='kicker'?band:part==='cue'?cue:artwork(view)+band+cue;
 }
 window.RimTerminal=Object.freeze({scene,artwork,skin,group:view=>Object.hasOwn(rail,view)?rail[view]:"archive"});
})();

