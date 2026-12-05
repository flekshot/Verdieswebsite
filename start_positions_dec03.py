"""One-time, operator-approved pre-start disposition for the sector campaign."""
from datetime import datetime, timezone
import json
import os

import council
import store

START={'cis':'geonosis','republic':'orto-plutonia'}
MARK='startingDisposition20261203'
BACKUP='before-starting-disposition-20261203.json'

def _blocked(state, at):
    turn=state.get('turn') or {}
    cadence=state.get('cadence') or {}
    if cadence.get('activatedAt') or state.get('ended') or turn.get('number',1)>1 or turn.get('status') not in ('ready',None):
        return True
    anchor=cadence.get('anchor')
    if anchor and council.instant(anchor)<=at:
        return True
    return any(op.get('status') not in ('draft','published') for op in state.get('operations',[])) or bool(state.get('council',{}).get('actions'))

def _backup(path, payload):
    raw=store.pack(payload).encode('utf-8')
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        if path.read_bytes()!=raw:
            raise RuntimeError('A prior backup exists and does not match the current state.')
        return
    with os.fdopen(fd,'wb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())

def apply(at=None):
    at=at or datetime.now(timezone.utc)
    if at >= datetime(2026,12,3,12,tzinfo=timezone.utc):
        return {'outcome':'window-closed'}
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT game,version,office FROM campaign WHERE id=?',(store.DEFAULT,)).fetchone()
        if not row:
            return {'outcome':'no-campaign'}
        state=json.loads(row['game'])
        if state.get(MARK):
            return {'outcome':'already-applied'}
        if json.loads(row['office']).get('archived') or _blocked(state,at):
            return {'outcome':'campaign-started'}
        worlds={x['id']:x for x in state.get('planets',[])}
        if any(worlds.get(planet,{}).get('owner')!=side for side,planet in START.items()):
            return {'outcome':'wrong-planet-owner'}
        model=state.get('council') or {}
        units={i:u for i,u in model.get('units',{}).items() if u.get('kind') in ('army','fleet') and u.get('side') in START}
        if not all(any(u['side']==side for u in units.values()) for side in START):
            return {'outcome':'missing-rosters'}
        targets={i:START[u['side']] for i,u in units.items()
                 if u.get('status')=='unplaced' and not u.get('planet') and not u.get('objective')
                 and not u.get('activeAction') and not u.get('lastSlot') and i not in model.get('standingOrders',{})}
        already=sum(u.get('planet')==START[u['side']] for u in units.values())
        preserved=len(units)-len(targets)-already
        if not targets:
            return {'outcome':'no-unplaced','already':already,'preserved':preserved}
        _backup(store.DB_PATH.parent/BACKUP,{'version':row['version'],'game':state})
        model.setdefault('log',[])
        totals={side:0 for side in START}
        for uid,planet in targets.items():
            u=units[uid]
            u.update(planet=planet,status='ready',at=council.stamp(at))
            totals[u['side']]+=1
            council.record(model,at,u['side'],planet,u['name']+' · стартовая позиция','start-position',uid)
        state[MARK]={'at':council.stamp(at),'counts':totals}
        c.execute('UPDATE campaign SET game=?, version=version+1 WHERE id=? AND version=?',
                  (store.pack(state),store.DEFAULT,row['version']))
        if c.execute('SELECT changes()').fetchone()[0]!=1:
            raise RuntimeError('Campaign version changed during maintenance.')
        saved=json.loads(c.execute('SELECT game FROM campaign WHERE id=?',(store.DEFAULT,)).fetchone()['game'])
        if not all(saved['council']['units'][i]['planet']==planet and saved['council']['units'][i]['status']=='ready'
                   for i,planet in targets.items()):
            raise RuntimeError('Start positions were not saved.')
        c.execute('COMMIT')
        return {'outcome':'applied','counts':totals,'already':already,'preserved':preserved}

if __name__=='__main__':
    print('START_POSITIONS_DEC03 '+json.dumps(apply(),separators=(',',':')),flush=True)

