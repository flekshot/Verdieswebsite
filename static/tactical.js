/* Tactical HQ: presentation of the existing per-session campaign projection. */
(function(root){
  "use strict";
  const layers=Object.freeze([["all","Сектор"],["front","Фронт"],["blocked","Снабжение"]].map(x=>Object.freeze(x)));
  const layerOf=value=>layers.some(([id])=>id===value)?value:null;
  function roleCue(access={}){
    if(access.republicCommander&&access.side==="republic")return ["Голосование по действиям","council"];
    if(access.cisCommander&&access.side==="cis")return ["Приказы КНС","council"];
    return null;
  }
  function summarize(state,units,access,isFront){
    const worlds=state.planets||[];
    return [worlds.length,worlds.filter(isFront).length,units.filter(u=>!u.sighting&&(!access.side||u.side===access.side)).length];
  }
  function recent(history,planets){
    const known=new Set((planets||[]).map(p=>p.id));
    return (history||[]).filter(e=>e&&typeof e.text==="string"&&e.text.trim()).slice(-3).reverse()
      .map(e=>({text:e.text,time:e.time,planet:known.has(e.planet)?e.planet:null}));
  }
  const api=Object.freeze({layers,layerOf,roleCue,summarize,recent});
  if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.RimTactical=api;
})(typeof window==="object"?window:globalThis);
