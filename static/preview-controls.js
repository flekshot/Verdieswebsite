/* Loaded only by the separate synthetic preview server. */
(() => {
  'use strict';
  const params = new URLSearchParams(location.search);
  const role = document.getElementById('preview-role');
  const phase = document.getElementById('preview-phase');
  role.value = params.get('preview_role') || 'RC';
  phase.value = params.get('preview_phase') || 'active';
  function change() {
    const target = new URL(location.href);
    target.searchParams.set('preview_role', role.value);
    target.searchParams.set('preview_phase', phase.value);
    target.searchParams.delete('campaign');
    location.assign(target.href);
  }
  role.addEventListener('change', change);
  phase.addEventListener('change', change);
})();
