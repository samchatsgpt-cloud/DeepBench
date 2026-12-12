import collegeWorker from './college-worker.mjs';
import BANK from './scripts/server-bank.json' with {type:'json'};
const D=86400000, ROUND=25000;
const teams=new Map(BANK.map(q=>[q.id,q]));
const norm=s=>String(s??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]/g,'');
// Team-scoped name matching: exact names first, then unique surnames, then conservative typos.
function nameWords(value){return String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/['’‘.]/g,'').trim().split(/\s+/).filter(Boolean)}
function nameForms(a){const full=new Set(),last=new Set();for(const n of [a.name,...(a.aliases||[])]){let w=nameWords(n);const original=norm(n);if(original)full.add(original);while(w.length>1&&/^(jr|sr|ii|iii|iv|v)$/.test(w.at(-1)))w.pop();if(w.length){full.add(norm(w.join(' ')));last.add(norm(w.at(-1)));if(w.length>2&&/^(de|del|da|dos|van|von|la|le|st)$/.test(w.at(-2)))last.add(norm(w.slice(-2).join(' ')));}}return {full:[...full].filter(Boolean),last:[...last].filter(Boolean)}}
function nameDistance(a,b){const d=Array.from({length:a.length+1},(_,i)=>[i]);for(let j=0;j<=b.length;j++)d[0][j]=j;for(let i=1;i<=a.length;i++)for(let j=1;j<=b.length;j++){d[i][j]=Math.min(d[i-1][j]+1,d[i][j-1]+1,d[i-1][j-1]+(a[i-1]===b[j-1]?0:1));if(i>1&&j>1&&a[i-1]===b[j-2]&&a[i-2]===b[j-1])d[i][j]=Math.min(d[i][j],d[i-2][j-2]+1)}return d[a.length][b.length]}
function resolveName(q,raw){const s=norm(String(raw??''));if(!s||s.length>90)return {answer:null,ambiguous:false};const rows=q.answers.map(a=>({a,...nameForms(a)}));const resolve=matches=>({answer:matches.length===1?matches[0].a:null,ambiguous:matches.length>1});let m=rows.filter(r=>r.full.includes(s));if(m.length)return resolve(m);m=rows.filter(r=>r.last.includes(s));if(m.length)return resolve(m);if(s.length<4)return resolve([]);const single=nameWords(raw).length===1;const limit=s.length>=9?2:1;let best=Infinity,winners=[];for(const r of rows){const forms=single?[...r.full,...r.last]:r.full;let distance=Infinity;for(const f of forms){if(Math.abs(f.length-s.length)>limit||f.length<4)continue;distance=Math.min(distance,nameDistance(s,f))}if(distance>limit)continue;if(distance<best){best=distance;winners=[r]}else if(distance===best)winners.push(r)}return resolve(winners)}
function match(q,raw){return resolveName(q,raw).answer}
function dateKey(){const p=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());const v=t=>p.find(x=>x.type===t).value;return `${v('year')}-${v('month')}-${v('day')}`}
function shuffle(items,seed){let a=items.slice(),x=seed>>>0;function rand(){x=(x+0x6D2B79F5)>>>0;let z=x;z=Math.imul(z^(z>>>15),z|1);z^=z+Math.imul(z^(z>>>7),z|61);return ((z^(z>>>14))>>>0)/4294967296}for(let i=a.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a}
export function dailyIDs(d){const n=Math.floor(Date.parse(d+'T00:00:00Z')/D),parity=((n%2)+2)%2,a=shuffle(BANK.filter(q=>q.league==='NBA'),n^0x123abc),b=shuffle(BANK.filter(q=>q.league==='NFL'),n^0x456def);let ai=0,bi=0;return Array.from({length:7},(_,i)=>(i+parity)%2===0?a[ai++].id:b[bi++].id)}
export function score(same,peers){return peers?Math.max(1,Math.round(100*(1-same/peers))):100}
const json=(v,status=200)=>Response.json(v,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
const uuid=()=>crypto.randomUUID();
function randomIDs(day,seed){const a=shuffle(BANK.filter(q=>q.league==='NBA'),seed^0x123abc),b=shuffle(BANK.filter(q=>q.league==='NFL'),seed^0x456def);const parity=Math.floor(Date.parse(day+'T00:00:00Z')/D)%2;let ai=0,bi=0;return Array.from({length:7},(_,i)=>(i+parity)%2===0?a[ai++].id:b[bi++].id)}
// DB_RELIABILITY_V1: persisted daily draw; only reveal the active team.
const MODE='pro', GUEST_LIMIT=5;
async function challenge(db,day){
 let row=await db.prepare('SELECT ids,salt FROM daily_challenges WHERE mode=? AND day=?').bind(MODE,day).first();
 if(!row){
   // Keep the legacy draw for a day already in progress at migration time.
   const old=await db.prepare('SELECT id FROM runs WHERE day=? LIMIT 1').bind(day).first();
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
 db.prepare(`INSERT OR IGNORE INTO runs(id,guest,day,alias) SELECT ?,?,?,? WHERE EXISTS(SELECT 1 FROM daily_admissions WHERE mode=? AND day=? AND guest=?)`).bind(id,body.guest,day,aliasFor(body.alias,id),MODE,day,body.guest)]);
 return getRun(db,body.guest,day);
}

async function state(db,run,locked){const {results}=await db.prepare('SELECT * FROM answers WHERE run_id=? ORDER BY round').bind(run.id).all();return {date:run.day,alias:run.alias,ids:locked.ids.map((id,i)=>i<results.length||(i===results.length&&run.deadline)?id:null),deadline:run.deadline,serverNow:Date.now(),results:results.map(r=>({id:r.team,raw:r.raw,canonical:r.canonical,points:r.points,timed:!!r.timed,duplicate:!!r.duplicate,unverified:!!r.unverified,peers:r.peers,same:r.same})),phase:results.length===7?'finished':run.deadline?'question':results.length?'feedback':'question'}}
async function getRun(db,guest,day){return db.prepare('SELECT * FROM runs WHERE guest=? AND day=?').bind(guest,day).first()}
async function api(request,env,url){
 const db=env.DB,day=dateKey(); if(!db)return json({error:'Online beta not configured'},503);
 if(url.pathname==='/api/status'){await db.prepare('SELECT id FROM runs LIMIT 1').bind().first();return json({available:true,day,entries:BANK.reduce((s,q)=>s+q.answers.length,0),allTimeVerified:false})}
 if(url.pathname==='/api/leaderboard'&&request.method==='GET'){
   const yesterday=new Date(Date.parse(day+'T00:00:00Z')-D).toISOString().slice(0,10), target=url.searchParams.get('day')===yesterday?yesterday:day;
   // All valid guesses on that date, excluding the player's own guess in each frequency calculation.
   const sql=`WITH freq AS (SELECT team,player,count(*) n FROM answers WHERE day=? AND player<>'' GROUP BY team,player), totals AS (SELECT team,sum(n) n FROM freq GROUP BY team), ranked AS (SELECT a.run_id, sum(CASE WHEN a.player='' THEN 0 WHEN t.n<=1 THEN 100 ELSE max(1,round(100.0*(t.n-f.n)/(t.n-1))) END) score,count(*) rounds FROM answers a LEFT JOIN freq f ON f.team=a.team AND f.player=a.player LEFT JOIN totals t ON t.team=a.team WHERE a.day=? GROUP BY a.run_id HAVING count(*)=7) SELECT r.alias,cast(ranked.score AS INTEGER) score FROM ranked JOIN runs r ON r.id=ranked.run_id ORDER BY ranked.score DESC,r.alias ASC LIMIT 50`;
   const {results}=await db.prepare(sql).bind(target,target).all();return json({date:target,final:target!==day,rows:results});
 }
 if(request.method!=='POST')return json({error:'Not found'},404);
 const origin=request.headers.get('Origin');if(origin&&origin!==url.origin)return json({error:'Invalid origin'},403);
 if(!request.headers.get('Content-Type')?.startsWith('application/json'))return json({error:'JSON required'},415);
 const text=await request.text();if(text.length>2048)return json({error:'Request too large'},413);let body;try{body=JSON.parse(text)}catch{return json({error:'Invalid JSON'},400)};
 if(!body||typeof body.guest!=='string'||!/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(body.guest))return json({error:'Invalid guest key'},400);
 body.guest=body.guest.toLowerCase();
 let run=await getRun(db,body.guest,day);
 const locked=await challenge(db,day);
 if(url.pathname==='/api/start'){
   if(!run)run=await admit(db,request,day,body,locked);if(!run)return json({error:'Daily guest limit reached on this network. Use your original browser or practice.'},429);return json(await state(db,run,locked));
 }
 if(!run||body.date!==day)return json({error:'Start today’s game again'},409);
 if(url.pathname==='/api/report'){
   if(!Number.isInteger(body.round)||body.round<0||body.round>6)return json({error:'Invalid round'},400);
   const a=await db.prepare('SELECT team,raw,unverified FROM answers WHERE run_id=? AND round=?').bind(run.id,body.round).first();
   if(!a||!a.unverified||!a.raw)return json({error:'Only unverified answers can be reported'},400);
   await db.prepare('INSERT OR IGNORE INTO missing_player_reports(mode,day,run_id,round,team,raw,created_at) VALUES(?,?,?,?,?,?,?)').bind(MODE,day,run.id,body.round,a.team,a.raw,Date.now()).run();return json({reported:true});
 }
 const s=await state(db,run,locked),i=s.results.length;if(i===7)return json(s);
 if(url.pathname==='/api/round'){
   if(!run.deadline)await db.prepare('UPDATE runs SET deadline=? WHERE id=? AND deadline IS NULL AND (SELECT count(*) FROM answers WHERE run_id=?)=?').bind(Date.now()+ROUND,run.id,run.id,i).run();
   return json(await state(db,await getRun(db,body.guest,day),locked));
 }
 if(url.pathname!=='/api/submit')return json({error:'Not found'},404);
 if(body.round!==i||!run.deadline)return json(s);
 const timed=Date.now()>=run.deadline,raw=timed?'':String(body.raw??'').trim().slice(0,90),q=teams.get(locked.ids[i]);
 const resolved=resolveName(q,raw);if(!timed&&resolved.ambiguous)return json({...s,ambiguous:true});const a=resolved.answer;
 const duplicate=!!a&&s.results.some(r=>r.points>0&&teams.get(r.id).league===q.league&&norm(r.canonical)===norm(a.name));
 const player=a&&!duplicate?norm(a.name):'';
 // One atomic insert computes frequency inside the database and guards against duplicate submissions.
 const sql=`INSERT OR IGNORE INTO answers(run_id,round,day,team,league,player,canonical,raw,points,timed,duplicate,unverified,peers,same) SELECT ?,?,?,?,?,?,?,?,CASE WHEN ?='' THEN 0 WHEN freq.peers=0 THEN 100 ELSE max(1,round(100.0*(freq.peers-freq.same)/freq.peers)) END,?,?,?,freq.peers,freq.same FROM (SELECT count(*) peers,coalesce(sum(CASE WHEN player=? THEN 1 ELSE 0 END),0) same FROM answers WHERE day=? AND team=? AND player<>'') freq WHERE EXISTS(SELECT 1 FROM runs WHERE id=? AND deadline=?) AND (SELECT count(*) FROM answers WHERE run_id=?)=?`;
 await db.batch([db.prepare(sql).bind(run.id,i,day,q.id,q.league,player,a?.name||'',raw,player,+timed,+duplicate,+(!!raw&&!a),player,day,q.id,run.id,run.deadline,run.id,i),db.prepare('UPDATE runs SET deadline=NULL WHERE id=? AND deadline=? AND EXISTS(SELECT 1 FROM answers WHERE run_id=? AND round=?)').bind(run.id,run.deadline,run.id,i)]);
 return json(await state(db,await getRun(db,body.guest,day),locked));
}
export default {async fetch(request,env){const u=new URL(request.url);if(u.pathname.startsWith('/api/college/'))return collegeWorker.fetch(request,env);if(!u.pathname.startsWith('/api/'))return env.ASSETS?env.ASSETS.fetch(request):new Response('Not found',{status:404});try{return await api(request,env,u)}catch(e){console.error('Deep Bench API',e.message);return json({error:'Online beta unavailable; try again or use practice.'},503)}}};
