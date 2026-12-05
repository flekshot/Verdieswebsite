/* Uses a server-verified session. Only the application server contacts Discord APIs. */
(() => {
  'use strict';
  const label = {republic:'Республика',cis:'КНС'};
  const esc = v => String(v || '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[ch]);
  const href = (session, path) => path + '?' + new URLSearchParams({campaign:session.campaign || 'sector'});
  function login(session) {
    if (!session?.discord || window.RIM_OFFLINE) return '';
    if (!session.discord.enabled) return '<p class="note">Вход через Discord станет доступен после настройки приложения владельцем сайта.</p>';
    return '<p><a class="btn primary" href="' + esc(href(session,'/api/discord/start')) + '">Войти через Discord</a></p>';
  }
  function profile(session) {
    const d=session?.discord;
    const admin=Boolean(session?.state?.access?.admin);
    const service = admin ? (session.role === 'owner'
      ? 'Владелец. Управляет доступом и может открыть полный архив кампании.'
      : 'Ведущий кампании. Видит обе стороны, ведёт операции и подтверждает результаты.') : 'Административных прав нет.';
    let body='<p><strong>Права управления штабом</strong><br>'+service+'</p>';
    const side=label[d?.side];
    body+='<p><strong>Игровая сторона</strong><br>'+(side||'Не назначена')+'.</p>';
    if(!d?.connected && !(window.RIM_DEMO && d?.demo))return body+(admin?'<p class="note">Для фракционного голосования нужна игровая роль.</p>':login(session));
    if(d.message)return body+'<p class="note">'+esc(d.message)+'</p>'+login(session);
    if (d.needsSide) {
      body += '<p class="note">Подтверждено членство в обоих серверах. Администратор кампании должен назначить одну игровую сторону. '+(admin?'Это не ограничивает управление штабом; фракционные действия от лица игрока пока недоступны.':'До назначения доступны профиль и опубликованный справочник.')+'</p>';
    } else if (d.side) {
      const role=d.gameRole || session.state?.access?.gameRole;
      const descriptions={
        KC:'Командир КНС. Вы определяете цели, назначаете получателей заводских партий и принимаете решения о расходах.',
        KT:'Войска КНС. Вы видите сведения своей стороны и можете голосовать за мелкие полевые покупки, предложенные командованием.',
        RC:'Командир Республики. Голосует в Военном совете, предлагает задачи для 4-й армии и составляет закупочные планы.',
        RT:'Войска Республики. Вам доступны события, операции и разведданные, открытые Республике.'
      };
      if (descriptions[role]) body += '<p class="note">'+descriptions[role]+'</p>';
    } else {
      body += '<p class="note">'+(admin?'Можно управлять штабом без стороны. Для фракционного голоса или приказа от лица игрока нужна игровая роль.':'Проверьте членство в Discord-сервере своей фракции.')+'</p>';
    }
    return body;
  }
  window.OuterDiscord={login,profile};
})();
