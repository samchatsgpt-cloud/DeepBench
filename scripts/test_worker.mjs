import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import {readFileSync} from 'node:fs';
import worker,{dailyIDs,score} from '../worker.mjs';
const bank=JSON.parse(readFileSync(new URL('./server-bank.json',import.meta.url)));
const sqlite=new DatabaseSync(':memory:');sqlite.exec(readFileSync(new URL('../schema.sql',import.meta.url),'utf8'));
const db={prepare(sql){const stmt=sqlite.prepare(sql);return {bind(...args){return {first:async()=>stmt.get(...args)||null,all:async()=>({results:stmt.all(...args)}),run:async()=>stmt.run(...args)}}}},async batch(stmts){sqlite.exec('BEGIN');try{const r=[];for(const s of stmts)r.push(await s.run());sqlite.exec('COMMIT');return r}catch(e){sqlite.exec('ROLLBACK');throw e}}};
const guest1=crypto.randomUUID(),guest2=crypto.randomUUID();
async function call(path,body,guest=guest1){const r=await worker.fetch(new Request('https://deepbench.test/api/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({guest,...body})}),{DB:db});const data=await r.json();assert.equal(r.status,200,JSON.stringify(data));return data}
assert.equal(score(0,0),100);assert.equal(score(1,1),1);assert.equal(score(1,4),75);
const status=await call('status');assert.equal(status.entries,496);const s=await call('start',{});assert.equal(s.ids.length,7);assert.equal(new Set(s.ids).size,7);assert.deepEqual(s.ids,dailyIDs(s.date));let first=s;
for(let i=0;i<7;i++){
 let r=await call('round',{date:s.date});assert.ok(r.deadline>Date.now());const q=bank.find(q=>q.id===s.ids[i]);const raw=q.answers.find(a=>!first.results.some(x=>x.canonical===a.name)).name;
 first=await call('submit',{date:s.date,round:i,raw});assert.equal(first.results.length,i+1);assert.equal(first.results[i].points,100);assert.equal(first.deadline,null);
 let replay=await call('submit',{date:s.date,round:i,raw});assert.equal(replay.results.length,i+1);
}
let second=await call('start',{},guest2);assert.deepEqual(second.ids,s.ids);
for(let i=0;i<7;i++){await call('round',{date:s.date},guest2);second=await call('submit',{date:s.date,round:i,raw:first.results[i].canonical},guest2);assert.equal(second.results[i].points,1)}
const b=await call('leaderboard');assert.equal(b.rows.length,2);assert.equal(b.rows[0].score,7);assert.equal(b.rows[1].score,7);
const guest3=crypto.randomUUID();await call('start',{},guest3);await call('round',{date:s.date},guest3);sqlite.prepare('UPDATE runs SET deadline=0 WHERE guest=?').run(guest3); // use negative deadline (truthy) for expiration
sqlite.prepare('UPDATE runs SET deadline=1 WHERE guest=?').run(guest3);
const timeout=await call('submit',{date:s.date,round:0,raw:first.results[0].canonical},guest3);assert.equal(timeout.results[0].timed,true);assert.equal(timeout.results[0].points,0);
console.log('Worker integration passed: daily team order, seven rounds, two guests, frequency, replay protection, recalculated leaderboard and server timeout.');
