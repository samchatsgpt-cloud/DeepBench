"""Build a separate NCAA bank. Never writes the existing pro player bank."""
import json, re, time, tempfile, shutil, unicodedata, math, os
from pathlib import Path
from collections import defaultdict
from urllib.request import Request, urlopen
from urllib.error import HTTPError
ROOT=Path(__file__).resolve().parent.parent
BASE='https://github.com/sportsdataverse/sportsdataverse-data/releases/download/'
TAG='espn_mens_college_basketball_player_boxscores'
SEASON=2027
COLS=['game_id','season_type','athlete_id','athlete_display_name','team_id','team_display_name','team_abbreviation','minutes','did_not_play','starter','points','team_score','opponent_team_score']
def norm(s): return ''.join(c for c in unicodedata.normalize('NFKD',s).lower() if c.isascii() and c.isalnum())
def dump(o): return json.dumps(o,ensure_ascii=True,separators=(',',':')).replace('<','\\u003c')
def download(url, path):
    for attempt in range(3):
        try:
            with urlopen(Request(url,headers={'User-Agent':'DeepBench-roster-import/1.0'}),timeout=120) as r, path.open('wb') as f: shutil.copyfileobj(r,f)
            if not path.stat().st_size: raise ValueError('Empty file')
            return
        except HTTPError as e:
            if e.code==404: raise
            if attempt==2: raise
        except Exception:
            if attempt==2: raise
        time.sleep(2**attempt)
def read_json(url):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'response.json';download(url,p);return json.loads(p.read_text())
def current_schools():
    # Current season Division I group; check that the response is not truncated.
    base=f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/seasons/{SEASON}/types/2/groups/50/teams?limit=1000'
    obj=read_json(base); ids=set()
    for row in obj['items']:
        m=re.search(r'/teams/(\d+)(?:\?|/|$)',row['$ref'])
        if not m: raise ValueError('Unrecognized team reference')
        ids.add(m[1])
    if not 350<=len(ids)<=400 or int(obj.get('count',len(ids)))!=len(ids): raise ValueError(f'Unexpected current Division I directory: {len(ids)} teams; refuse partial import')
    return ids

def eligible(r):
    if r.get('season_type') not in (2,3) or r.get('did_not_play') is True: return False
    if r.get('game_id') is None or r.get('athlete_id') is None or not r.get('athlete_display_name'): return False
    if r.get('team_score') is None or r.get('opponent_team_score') is None: return False
    m=r.get('minutes'); points=r.get('points')
    return (m is not None and math.isfinite(m) and m>0) or r.get('starter') is True or (points is not None and points>0) or r.get('did_not_play') is False

def ingest(rows, ids, found, names, seen):
    count=0
    for r in rows:
        t=str(r.get('team_id')); n=str(r.get('athlete_display_name') or '').strip()
        if t not in ids: continue
        if r.get('team_display_name'): names[t]=(str(r['team_display_name']),str(r.get('team_abbreviation') or 'NCAA'))
        if not eligible(r) or not norm(n): continue
        p=str(r['athlete_id']); key=(t,p,r['game_id'])
        if key in seen: continue
        seen.add(key); count+=1
        a=found[t].setdefault(p,{'name':n,'games':0,'aliases':set()})
        if a['name']!=n: a['aliases'].add(a['name']);a['name']=n
        a['games']+=1
    return count

def assemble(ids,found,names):
    missing=ids-set(found)
    if missing: raise ValueError(f'{len(missing)} current teams have no verified game appearances: {sorted(missing)}')
    bank=[]
    for t in sorted(ids,key=int):
        name,code=names[t]; answers=[]
        for p,a in sorted(found[t].items()):
            d={'name':a['name'],'score':35 if a['games']>=80 else 65 if a['games']>=20 else 100}
            aliases=sorted(x for x in a['aliases'] if norm(x)!=norm(a['name']))
            if aliases: d['aliases']=aliases
            answers.append(d)
        bank.append({'id':'NCAA-'+t,'league':'NCAA','code':code,'prompt':name,'answers':answers})
    return bank

def patch_pro(text):
    if 'id="craver"' in text:
        if "$('craver').onclick=" not in text: raise ValueError('College navigation missing')
        return text
    anchor='<div class="home-actions"><button class="mode" id="practice">'
    bind="$('online').onclick=startOnline;"
    if text.count(anchor)!=1 or text.count(bind)!=1: raise ValueError('Unexpected live V7.1 layout; refusing to modify existing pro index')
    button='<button class="secondary" id="craver" style="margin-top:12px;background:#a2c69b;color:#192d21;border-color:#d5e7bc;box-shadow:0 3px #54765d">THE CRAVER CLAUSE ↓<br><small style="font-size:10px;text-transform:none">College Basketball · Daily Challenge</small></button>'
    return text.replace(anchor,button+anchor).replace(bind,"$('craver').onclick=()=>location.href='/data/college.html';"+bind)

def main():
    import pyarrow.parquet as pq
    ids=current_schools(); found=defaultdict(dict);names={}; seasons=[]
    # Only published assets are used. Older missing seasons are reported, not invented.
    release=read_json('https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/tags/'+TAG)
    rid=release['id']; assets={}; page=1
    while True:
        rows=read_json(f'https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/{rid}/assets?per_page=100&page={page}')
        for r in rows:
            m=re.fullmatch(r'player_box_(\d{4})\.parquet',r['name'])
            if m: assets[int(m[1])]=r['browser_download_url']
        if len(rows)<100: break
        page+=1
    if not set(range(2010,SEASON+1)).issubset(assets): raise ValueError('Missing one or more expected recent seasons; inspect release before publishing')
    with tempfile.TemporaryDirectory() as d:
        for y in sorted(assets):
            if not 2003<=y<=SEASON: continue
            path=Path(d)/'season.parquet'; download(assets[y],path)
            pf=pq.ParquetFile(path)
            if not set(COLS).issubset(pf.schema_arrow.names): raise ValueError(f'{y} missing required columns: {set(COLS)-set(pf.schema_arrow.names)}')
            seen=set(); n=0
            for batch in pf.iter_batches(columns=COLS,batch_size=32768): n+=ingest(batch.to_pylist(),ids,found,names,seen)
            if not n: raise ValueError(f'{y}: no eligible appearances')
            print(f'{y}: {n:,} eligible game appearances',flush=True); seasons.append(y);path.unlink()
    bank=assemble(ids,found,names)
    n=sum(len(q['answers']) for q in bank)
    if n<30000: raise ValueError(f'Only {n} player-school entries; review source')
    # Do not silently erase earlier accepted names on a later refresh.
    old=json.loads((ROOT/'scripts/college-bank.json').read_text()); new={(q['id'],norm(a['name'])) for q in bank for a in q['answers']}; new|={(q['id'],norm(alias)) for q in bank for a in q['answers'] for alias in a.get('aliases',[])}
    missing={(q['id'],norm(a['name'])) for q in old for a in q['answers']}-new
    if missing: raise ValueError(f'Refresh would remove {len(missing)} previously accepted names; audit first')
    meta={'expanded':True,'answer_entries':n,'allTimeVerified':False,'seasons':seasons,'school_count':len(bank),'source':TAG}
    t=(ROOT/'scripts/college-template.html').read_text(); html=t.replace('__DATA__',dump(bank)).replace('__META__',dump(meta))
    pro=patch_pro((ROOT/'index.html').read_text())
    # Build output only after all validation passes. Never rebuild or overwrite pro data.
    for p,txt in [('scripts/college-bank.json',dump(bank)),('data/college.html',html),('data/college-manifest.json',dump(meta)),('index.html',pro)]: (ROOT/p).write_text(txt,encoding='utf-8')
    print(f'College mode: {len(bank)} schools, {n:,} entries, seasons {seasons}',flush=True)
if __name__=='__main__': main()
