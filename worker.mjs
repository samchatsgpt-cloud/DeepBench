import BANK from './scripts/server-bank.json' with {type:'json'};
const D=86400000, ROUND=25000;
const teams=new Map(BANK.map(q=>[q.id,q]));
const norm=s=>String(s??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]/g,'');
function dateKey(){const p=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());const v=t=>p.find(x=>x.type===t).value;return `${v('year')}-${v('month')}-${v('day')}`}
function shuffle(items,seed){let a=items.slice(),x=seed>>>0;function rand(){x=(x+0x6D2B79F5)>>>0;let z=x;z=Math.imul(z^(z>>>15),z|1);z^=z+Math.imul(z^(z>>>7),z|61);return ((z^(z>>>14))>>>0)/4294967296}for(let i=a.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a}
export function dailyIDs(d){const n=Math.floor(Date.parse(d+'T00:00:00Z')/D),parity=((n%2)+2)%2,a=shuffle(BANK.filter(q=>q.league==='NBA'),n^0x123abc),b=shuffle(BANK.filter(q=>q.league==='NFL'),n^0x456def);let ai=0,bi=0;return Array.from({length:7},(_,i)=>(i+parity)%2===0?a[ai++].id:b[bi++].id)}
export function score(same,peers){return peers?Math.max(1,Math.round(100*(1-same/peers))):100}
const json=(v,status=200)=>Response.json(v,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
const uuid=()=>crypto.randomUUID();
async function state(db,run){const {results}=await db.prepare('SELECT * FROM answers WHERE run_id=? ORDER BY round').bind(run.id).all();return {date:run.day,alias:run.alias,ids:dailyIDs(run.day),deadline:run.deadline,results:results.map(r=>({id:r.team,raw:r.raw,canonical:r.canonical,points:r.points,timed:!!r.timed,duplicate:!!r.duplicate,unverified:!!r.unverified,peers:r.peers,same:r.same})),phase:results.length===7?'finished':run.deadline?'question':results.length?'feedback':'question'}}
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
 if(!body||typeof body.guest!=='string'||!/^[a-f0-9-]{36}$/.test(body.guest))return json({error:'Invalid guest key'},400);
 let run=await getRun(db,body.guest,day);
 if(url.pathname==='/api/start'){
   if(!run){const id=uuid();await db.prepare('INSERT OR IGNORE INTO runs(id,guest,day,alias) VALUES(?,?,?,?)').bind(id,body.guest,day,'Scout-'+id.slice(0,8)).run();run=await getRun(db,body.guest,day)}return json(await state(db,run));
 }
 if(!run||body.date!==day)return json({error:'Start today’s game again'},409);
 const s=await state(db,run),i=s.results.length;if(i===7)return json(s);
 if(url.pathname==='/api/round'){
   if(!run.deadline)await db.prepare('UPDATE runs SET deadline=? WHERE id=? AND deadline IS NULL AND (SELECT count(*) FROM answers WHERE run_id=?)=?').bind(Date.now()+ROUND,run.id,run.id,i).run();
   return json(await state(db,await getRun(db,body.guest,day)));
 }
 if(url.pathname!=='/api/submit')return json({error:'Not found'},404);
 if(body.round!==i||!run.deadline)return json(s);
 const timed=Date.now()>run.deadline,raw=timed?'':String(body.raw??'').trim().slice(0,90),q=teams.get(s.ids[i]);
 const candidates=q.answers.filter(a=>[a.name,...(a.aliases||[])].some(n=>norm(n)===norm(raw)));const a=candidates.length===1?candidates[0]:null;
 const duplicate=!!a&&s.results.some(r=>r.points>0&&teams.get(r.id).league===q.league&&norm(r.canonical)===norm(a.name));
 const player=a&&!duplicate?norm(a.name):'';
 // One atomic insert computes frequency inside the database and guards against duplicate submissions.
 const sql=`INSERT OR IGNORE INTO answers(run_id,round,day,team,league,player,canonical,raw,points,timed,duplicate,unverified,peers,same) SELECT ?,?,?,?,?,?,?,?,CASE WHEN ?='' THEN 0 WHEN freq.peers=0 THEN 100 ELSE max(1,round(100.0*(freq.peers-freq.same)/freq.peers)) END,?,?,?,freq.peers,freq.same FROM (SELECT count(*) peers,coalesce(sum(CASE WHEN player=? THEN 1 ELSE 0 END),0) same FROM answers WHERE day=? AND team=? AND player<>'') freq WHERE EXISTS(SELECT 1 FROM runs WHERE id=? AND deadline=?) AND (SELECT count(*) FROM answers WHERE run_id=?)=?`;
 await db.batch([db.prepare(sql).bind(run.id,i,day,q.id,q.league,player,a?.name||'',raw,player,+timed,+duplicate,+(!!raw&&!a),player,day,q.id,run.id,run.deadline,run.id,i),db.prepare('UPDATE runs SET deadline=NULL WHERE id=? AND deadline=? AND EXISTS(SELECT 1 FROM answers WHERE run_id=? AND round=?)').bind(run.id,run.deadline,run.id,i)]);
 return json(await state(db,await getRun(db,body.guest,day)));
}
export default {async fetch(request,env){const u=new URL(request.url);if(!u.pathname.startsWith('/api/'))return env.ASSETS?env.ASSETS.fetch(request):new Response('Not found',{status:404});try{return await api(request,env,u)}catch(e){console.error('Deep Bench API',e.message);return json({error:'Online beta unavailable; try again or use practice.'},503)}}};
