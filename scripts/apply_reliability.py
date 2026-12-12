"""Patch existing Deep Bench source in place; never replace any roster data."""
from pathlib import Path
import re, json
ROOT=Path(__file__).resolve().parent.parent
MARK='DB_RELIABILITY_V1'

def rep(s,a,b):
    if s.count(a)!=1: raise ValueError(f'Expected one occurrence of {a[:120]!r}; found {s.count(a)}')
    return s.replace(a,b,1)

def worker(s, college):
    if MARK in s: return s
    mode='college' if college else 'pro'; runs='college_runs' if college else 'runs'; answers='college_answers' if college else 'answers'
    helper=r'''// DB_RELIABILITY_V1: persisted daily draw; only reveal the active team.
const MODE='@MODE@', GUEST_LIMIT=5;
async function challenge(db,day){
 let row=await db.prepare('SELECT ids,salt FROM daily_challenges WHERE mode=? AND day=?').bind(MODE,day).first();
 if(!row){
   // Keep the legacy draw for a day already in progress at migration time.
   const old=await db.prepare('SELECT id FROM @RUNS@ WHERE day=? LIMIT 1').bind(day).first();
   const seed=crypto.getRandomValues(new Uint32Array(1))[0];
   const ids=old?dailyIDs(day):randomIDs(day,seed);
   if(ids.length!==7||new Set(ids).size!==7)throw Error('Invalid daily team draw');
   await db.prepare('INSERT OR IGNORE INTO daily_challenges(mode,day,ids,salt) VALUES(?,?,?,?)').bind(MODE,day,JSON.stringify(ids),uuid()).run();
   row=await db.prepare('SELECT ids,salt FROM daily_challenges WHERE mode=? AND day=?').bind(MODE,day).first();
 }
 const ids=JSON.parse(row.ids);
 if(ids.length!==7||new Set(ids).size!==7||ids.some(id=>!teams.has(id)))throw Error('Locked daily teams unavailable; restore roster bank');
 return {ids,salt:row.salt};
}
async function networkKey(request,salt){
 const ip=request.headers.get('CF-Connecting-IP')||'unknown';
 const data=new TextEncoder().encode(salt+'|'+ip);
 const hash=await crypto.subtle.digest('SHA-256',data);
 return Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('');
}
function aliasFor(value,id){const a=String(value??'').trim();return /^[A-Za-z0-9 _-]{2,24}$/.test(a)?a:'Scout-'+id.slice(0,8)}
async function admit(db,request,day,body,locked){
 const network=await networkKey(request,locked.salt), id=uuid();
 await db.batch([
 db.prepare(`INSERT OR IGNORE INTO daily_admissions(mode,day,network,guest) SELECT ?,?,?,? WHERE (SELECT count(*) FROM daily_admissions WHERE mode=? AND day=? AND network=?)<?`).bind(MODE,day,network,body.guest,MODE,day,network,GUEST_LIMIT),
 db.prepare(`INSERT OR IGNORE INTO @RUNS@(id,guest,day,alias) SELECT ?,?,?,? WHERE EXISTS(SELECT 1 FROM daily_admissions WHERE mode=? AND day=? AND guest=?)`).bind(id,body.guest,day,aliasFor(body.alias,id),MODE,day,body.guest)]);
 return getRun(db,body.guest,day);
}
'''.replace('@MODE@',mode).replace('@RUNS@',runs)
    draw=("function randomIDs(day,seed){return shuffle(BANK,seed).slice(0,7).map(q=>q.id)}\n" if college else "function randomIDs(day,seed){const a=shuffle(BANK.filter(q=>q.league==='NBA'),seed^0x123abc),b=shuffle(BANK.filter(q=>q.league==='NFL'),seed^0x456def);const parity=Math.floor(Date.parse(day+'T00:00:00Z')/D)%2;let ai=0,bi=0;return Array.from({length:7},(_,i)=>(i+parity)%2===0?a[ai++].id:b[bi++].id)}\n")
    s=rep(s,'const uuid=()=>crypto.randomUUID();','const uuid=()=>crypto.randomUUID();\n'+draw+helper)
    s=rep(s,'async function state(db,run){','async function state(db,run,locked){')
    s=rep(s,'ids:dailyIDs(run.day),deadline:run.deadline,','ids:locked.ids.map((id,i)=>i<results.length||(i===results.length&&run.deadline)?id:null),deadline:run.deadline,serverNow:Date.now(),')
    s=rep(s,'let run=await getRun(db,body.guest,day);','let run=await getRun(db,body.guest,day);\n const locked=await challenge(db,day);')
    old=f"if(!run){{const id=uuid();await db.prepare('INSERT OR IGNORE INTO {runs}(id,guest,day,alias) VALUES(?,?,?,?)').bind(id,body.guest,day,'Scout-'+id.slice(0,8)).run();run=await getRun(db,body.guest,day)}}return json(await state(db,run));"
    s=rep(s,old,"if(!run)run=await admit(db,request,day,body,locked);if(!run)return json({error:'Daily guest limit reached on this network. Use your original browser or practice.'},429);return json(await state(db,run,locked));")
    old='const s=await state(db,run),i=s.results.length;if(i===7)return json(s);'
    new=f'''if(url.pathname==='/api/report'){{
   if(!Number.isInteger(body.round)||body.round<0||body.round>6)return json({{error:'Invalid round'}},400);
   const a=await db.prepare('SELECT team,raw,unverified FROM {answers} WHERE run_id=? AND round=?').bind(run.id,body.round).first();
   if(!a||!a.unverified||!a.raw)return json({{error:'Only unverified answers can be reported'}},400);
   await db.prepare('INSERT OR IGNORE INTO missing_player_reports(mode,day,run_id,round,team,raw,created_at) VALUES(?,?,?,?,?,?,?)').bind(MODE,day,run.id,body.round,a.team,a.raw,Date.now()).run();return json({{reported:true}});
 }}
 const s=await state(db,run,locked),i=s.results.length;if(i===7)return json(s);'''
    s=rep(s,old,new)
    s=s.replace('state(db,await getRun(db,body.guest,day))','state(db,await getRun(db,body.guest,day),locked)')
    s=rep(s,'const timed=Date.now()>run.deadline,','const timed=Date.now()>=run.deadline,')
    s=rep(s,'q=teams.get(s.ids[i]);','q=teams.get(locked.ids[i]);')
    # Restrict valid guest keys to actual UUIDs, existing keys were generated by crypto.randomUUID().
    s=rep(s,'/^[a-f0-9-]{36}$/','/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i')
    s=rep(s,'let run=await getRun(db,body.guest,day);','body.guest=body.guest.toLowerCase();\n let run=await getRun(db,body.guest,day);')
    # Avoid expensive server-side matching on skipped / expired guesses (already returns early).
    return s

def html(s):
    if MARK in s:return s
    s=rep(s,"function onlineState(s){game={...s,mode:'online'};}","// DB_RELIABILITY_V1\nfunction onlineState(s){game={...s,mode:'online',deadline:s.deadline&&Number.isFinite(s.serverNow)?Date.now()+Math.max(0,s.deadline-s.serverNow):s.deadline};}")
    s=rep(s,"if(!r.ok)throw new Error('Online service unavailable');return r.json()","if(!r.ok){let msg='Online service unavailable';try{msg=(await r.json()).error||msg}catch{}throw new Error(msg)}return r.json()")
    s=rep(s,"function onlineFailure(){", "function onlineFailure(error){")
    s=rep(s,"<p>Your server-side round may have been saved. Select Play Daily again to recover your game. Practice remains available.</p>","<p>'+esc(error?.message||'Your server-side round may have been saved.')+' Select Play Daily again to recover your game. Practice remains available.</p>")
    s=s.replace('catch{onlineFailure()','catch(error){onlineFailure(error)')
    s=rep(s,"apiCall('start',{})","apiCall('start',{alias:preferredAlias()})")
    s=rep(s,'async function startOnline(){', '''function preferredAlias(){try{return localStorage.getItem('deepbench-display-name')||''}catch{return ''}}
function editAlias(){modal('<h2>Leaderboard name</h2><p>Choose 2–24 letters, numbers, spaces, underscores or hyphens. Applies to new daily games only; names are not unique or verified.</p><input id="displayAlias" maxlength="24" autocomplete="off" aria-label="Leaderboard name"><button class="primary" id="saveAlias">Save name</button><p id="aliasMessage" role="status" class="fine"></p>');$('displayAlias').value=preferredAlias();$('saveAlias').onclick=()=>{const a=$('displayAlias').value.trim();if(a&&!/^[A-Za-z0-9 _-]{2,24}$/.test(a)){$('aliasMessage').textContent='Use 2–24 allowed characters.';return}try{localStorage.setItem('deepbench-display-name',a);$('modal').close()}catch{$('aliasMessage').textContent='Browser storage unavailable.'}}}
async function startOnline(){''')
    # Add the same name option on both homepages without changing existing controls.
    s=rep(s,'<details class="preview-notice">','<button class="secondary" id="editAlias" style="margin-top:9px">Leaderboard name</button><details class="preview-notice">')
    s=rep(s,'mountScene(0);',"mountScene(0);$('editAlias').onclick=editAlias;")
    # Use server ambiguity in online mode; local practice keeps matching as before.
    s=rep(s,'if(Date.now()<game.deadline&&resolveName(q,val).ambiguous)',"if(game.mode!=='online'&&Date.now()<game.deadline&&resolveName(q,val).ambiguous)")
    s=s.replace('More than one player matches. Enter a first and last name.','More than one player matches. Try a full name or suffix; if still ambiguous, skip this team.')
    s=rep(s,'<button id="next" class="primary next">', '''${game.mode==='online'&&r.unverified?'<button class="mode" id="reportMissing">Report missing player</button><p class="fine" id="reportStatus" role="status"></p>':''}<button id="next" class="primary next">''')
    s=rep(s,"$('next').onclick=()=>{", "if($('reportMissing'))$('reportMissing').onclick=async()=>{const btn=$('reportMissing'),status=$('reportStatus');btn.disabled=true;try{await apiCall('report',{date:game.date,round:game.results.length-1});status.textContent='Reported for review. Points unchanged.'}catch(e){btn.disabled=false;status.textContent=e.message}};$('next').onclick=()=>{")
    # Make non-final totals obvious without redesigning the UI.
    s=s.replace('${total()} / 700 ft</span>','${total()} / 700 ft${game.mode===\'online\'?\' · provisional\':\'\'}</span>')
    s=rep(s,'<p class="descent-callout">','${game.mode===\'online\'?\'<p class="fine">Provisional depth · daily rankings may change until midnight Eastern.</p>\':\'\'}<p class="descent-callout">')
    s=s.replace('Guest accounts and incomplete coverage mean this is not a verified competition.', 'Guest names are not verified. New guest identities are limited to five per IP address per mode per day; a daily salted hash of the IP is stored for abuse prevention. Shared networks may reach the limit. Historical coverage is incomplete.')
    # Older clients can be on a different team bank; avoid silently finishing a game.
    s=rep(s,'if(!q){finish();return}',"if(!q){if(game.mode==='online'){onlineFailure(new Error('Team data changed. Refresh the website.'));return}finish();return}")
    return s

def main():
    paths=[('worker.mjs',lambda s:worker(s,False)),('college-worker.mjs',lambda s:worker(s,True))]+[(p,html) for p in ['scripts/template.html','scripts/college-template.html','index.html','data/college.html']]
    pending=[]
    for p,f in paths:
        path=ROOT/p; old=path.read_text(); new=f(old);pending.append((path,new))
    # Structural roster audit only; never edit the banks or claim historical completeness.
    import collections, unicodedata
    def norm(v):return re.sub('[^a-z0-9]','',unicodedata.normalize('NFD',v).lower())
    for name in ['server-bank.json','college-bank.json']:
        bank=json.loads((ROOT/'scripts'/name).read_text())
        ids=[q['id'] for q in bank]
        if len(set(ids))!=len(ids) or any(not q['answers'] for q in bank):raise ValueError(f'{name}: duplicate or empty team')
        counts=collections.Counter(q['league'] for q in bank)
        if name=='server-bank.json' and counts!={'NBA':30,'NFL':32}:raise ValueError(f'Unexpected pro team counts: {counts}')
        if name=='college-bank.json' and not 350<=len(bank)<=400:raise ValueError('College bank incomplete; refusing to publish')
        n=sum(len(q['answers']) for q in bank)
        if n<55000:raise ValueError(f'{name}: unexpected count {n}; check current expanded bank')
        dup=sum(sum(v-1 for v in collections.Counter(norm(a['name']) for a in q['answers']).values() if v>1) for q in bank)
        print(f'{name}: {len(bank)} teams, {n:,} entries; {dup} extra normalized same-name entries (review only)')
    for path,new in pending:
        if path.suffix=='.html':
            old=path.read_text()
            for marker in ['BANK','META']:
                pattern=r'^const '+marker+r'=.*?;$'
                before=re.findall(pattern,old,re.M);after=re.findall(pattern,new,re.M)
                if len(before)!=1 or before!=after:raise ValueError(f'{path}: {marker} changed or missing')
    # Parse all modified JavaScript before publishing any file.
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as temp:
        for i,(path,new) in enumerate(pending):
            if path.suffix=='.html':
                scripts=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',new,re.S)
                if not scripts:raise ValueError(f'{path}: missing script')
                for j,source in enumerate(scripts):
                    tmp=Path(temp)/f'{i}-{j}.js';tmp.write_text(source);subprocess.run(['node','--check',str(tmp)],check=True)
            else:
                tmp=Path(temp)/f'{i}.mjs';tmp.write_text(new);subprocess.run(['node','--check',str(tmp)],check=True)
    for path,new in pending:path.write_text(new,encoding='utf-8')
    print('Reliability patch applied to both workers, templates and deployed HTML; roster data unchanged.')
if __name__=='__main__':main()
