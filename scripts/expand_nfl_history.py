#!/usr/bin/env python3
"""Add historical NFL/AFL player game-log evidence to Deep Bench.
Source: Zack Thoutt, NFL Football Player Stats (2017), Kaggle listing CC0.
Historical coverage is incomplete. No roster-only or draft-only records accepted.
"""
import argparse, collections, io, json, re, tempfile, time, urllib.request, zipfile, subprocess
from pathlib import Path
from build_database import ROOT, norm, render

SOURCE='https://www.kaggle.com/datasets/zynicide/nfl-football-player-stats'
DOWNLOAD='https://www.kaggle.com/api/v1/datasets/download/zynicide/nfl-football-player-stats'
# Earliest eligible seasons in the NFL/AFL for today's franchises.
START={'ARI':1920,'ATL':1966,'BAL':1996,'BUF':1960,'CAR':1995,'CHI':1920,'CIN':1968,'CLE':1950,'DAL':1960,'DEN':1960,'DET':1930,'GB':1921,'HOU':2002,'IND':1953,'JAX':1995,'KC':1960,'LAC':1960,'LAR':1937,'LV':1960,'MIA':1966,'MIN':1961,'NE':1960,'NO':1967,'NYG':1925,'NYJ':1960,'PHI':1933,'PIT':1933,'SEA':1976,'SF':1950,'TB':1976,'TEN':1960,'WAS':1932}
ALIASES={'CRD':'ARI','PHO':'ARI','PHX':'ARI','GNB':'GB','KAN':'KC','NWE':'NE','NOR':'NO','SFO':'SF','TAM':'TB','CLT':'IND','OTI':'TEN','RAI':'LV','SDG':'LAC','SD':'LAC','OAK':'LV','RAM':'LAR','JAC':'JAX','WSH':'WAS','HTX':'HOU','RAV':'BAL','BLT':'BAL','LVR':'LV','DTX':'KC','BOS':'NE','NYT':'NYJ','HOUO':'TEN','HTO':'TEN','LA':'LAR'}
def franchise(code, year):
    c=code.strip().upper()
    # PFR's franchise-based codes are preferred; city abbreviations need era checks.
    if c=='BUF' and year<1960: return None
    if c=='STL': c='ARI' if 1960<=year<=1987 else 'LAR' if 1995<=year<=2015 else ''
    elif c=='BAL' and year<1996: c='IND' if 1953<=year<=1983 else ''
    elif c=='HOU' and year<2002: c='TEN' if 1960<=year<=1996 else ''
    elif c=='BOS' and year<1960: c='' # defunct Boston teams in this time range
    elif c=='DTX' and not 1960<=year<=1962: c='' # 1952 Texans were unrelated
    elif c=='NYT' and not 1960<=year<=1962: c=''
    else: c=ALIASES.get(c,c)
    return c if c in START and year>=START[c] else None

def json_records(binary):
    """Stream a top-level JSON array without loading the huge game file in memory."""
    with io.TextIOWrapper(binary,encoding='utf-8-sig') as f:
        decoder=json.JSONDecoder(); buf=''; pos=0; eof=False
        def refill():
            nonlocal buf,pos,eof
            buf=buf[pos:];pos=0;chunk=f.read(1<<20);buf+=chunk;eof=not chunk
        def char():
            nonlocal pos
            while True:
                while pos<len(buf) and buf[pos].isspace():pos+=1
                if pos<len(buf):return buf[pos]
                if eof:return ''
                refill()
        if char()!='[':raise ValueError('Expected a JSON array')
        pos+=1
        if char()==']':pos+=1;return
        while True:
            if not char():raise ValueError('Truncated JSON array')
            while True:
                try: obj,end=decoder.raw_decode(buf,pos);break
                except json.JSONDecodeError:
                    if eof or len(buf)-pos>8*1024*1024:raise
                    refill()
            if not isinstance(obj,dict):raise ValueError('Expected JSON object')
            pos=end;yield obj
            c=char();pos+=1
            if c==']':
                if char():raise ValueError('Unexpected trailing data')
                return
            if c!=',':raise ValueError('Invalid JSON array separator')

def download(path):
    for attempt in range(1,4):
        try:
            print(f'Downloading historical NFL archive (attempt {attempt}/3)',flush=True)
            req=urllib.request.Request(DOWNLOAD,headers={'User-Agent':'DeepBench data importer','Accept-Encoding':'identity'})
            with urllib.request.urlopen(req,timeout=120) as response, path.open('wb') as out:
                expected=response.headers.get('Content-Length');size=0
                while chunk:=response.read(1024*1024):
                    size+=len(chunk)
                    if size>1024*1024*1024:raise ValueError('Archive exceeds 1 GB safety limit')
                    out.write(chunk)
                if expected and size!=int(expected):raise EOFError('Incomplete archive download')
            if not zipfile.is_zipfile(path):raise ValueError('Expected a ZIP from Kaggle; access may require sign-in')
            return
        except Exception as exc:
            print(f'Download failed: {exc}',flush=True)
            if attempt==3:raise
            time.sleep(2**attempt)

def load_archive(path):
    with zipfile.ZipFile(path) as z:
        def member(prefix):
            names=[n for n in z.namelist() if Path(n).name.lower().startswith(prefix) and n.lower().endswith('.json')]
            if len(names)!=1:raise ValueError(f'Expected one {prefix} JSON file; archive has {z.namelist()[:20]}')
            return names[0]
        profiles=member('profiles'); games=member('games')
        people={}
        for r in json_records(z.open(profiles)):
            pid=str(r['player_id']);name=str(r['name'] or '').strip().rstrip('*').strip()
            if not norm(name):continue
            if pid in people and people[pid]!=name:raise ValueError('Conflicting player ID')
            people[pid]=name
        if len(people)<5000:raise ValueError('Suspiciously small historical profile file')
        yield people,json_records(z.open(games))

def game_key(r, year):
    """Use documented game-log fields, even when export omits the boxscore ID."""
    number=str(r.get('game_number') or '').strip()
    if not number.isdigit() or not 1<=int(number)<=25:
        return None
    opponent=str(r.get('opponent') or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9]{2,5}',opponent):
        return None
    if any(not re.fullmatch(r'\d{1,3}',str(r.get(k,'')).strip()) for k in ('player_team_score','opponent_score')):
        return None
    # The source defines game_number as the sequential game in a season.
    # Use a consistent composite key for all rows so a missing ID cannot
    # create duplicate game counts for the same player.
    return (year,int(number),opponent)

def add_history(bank, people, games, *, min_rows=100000, min_new=1000):
    teams={q['code']:q for q in bank if q['league']=='NFL'}
    if len(teams)!=32 or len(bank)!=62:raise ValueError('Expected all 62 teams')
    old=sum(len(q['answers']) for q in bank)
    if old<26692:raise ValueError(f'Expected at least 26,692 existing entries, got {old}')
    found=collections.defaultdict(dict); seen=set(); skipped=collections.Counter(); years=collections.defaultdict(set); n=0; logged_schema=False
    for r in games:
        if not logged_schema:
            print('Historical game fields:', ', '.join(sorted(r)),flush=True)
            logged_schema=True
        try: y=int(r['year'])
        except (KeyError,ValueError,TypeError):
            skipped['invalid season']+=1;continue
        if not 1940<=y<=2012:continue
        pid=str(r.get('player_id') or '');name=people.get(pid);code=str(r.get('team') or '').strip().upper()
        if not name:skipped['missing profile']+=1;continue
        gid=game_key(r,y)
        if gid is None:
            skipped['invalid game record']+=1;continue
        if str(r.get('status','')).strip().lower() in {'inactive','did not play','dnp','did not dress'}:
            skipped['inactive']+=1;continue
        team=franchise(code,y)
        if team not in teams:skipped[f'unmapped {code}']+=1;continue
        ident=(pid,team,gid)
        if ident in seen:continue
        seen.add(ident);n+=1;years[team].add(y)
        v=found[team].setdefault(norm(name),dict(name=name,games=0,first=y,last=y,source=SOURCE))
        v['games']+=1;v['first']=min(v['first'],y);v['last']=max(v['last'],y)
    print('Skipped records:',dict(skipped),flush=True)
    if n<min_rows or len(years)!=32 or min(years['GB'])>1970 or max(years['NE'])<2010:
        raise ValueError(f'Historical source coverage check failed: {n} game rows, {len(years)} teams')
    added=0
    for code,q in teams.items():
        existing={norm(a['name']) for a in q['answers']}
        for key,d in found[code].items():
            if key in existing:continue
            d['score']=35 if d['games']>=100 else 65 if d['games']>=20 else 100
            q['answers'].append(d);added+=1
        q['answers'].sort(key=lambda a:a['name'].casefold())
        q['historical_nfl_game_logs']={'first':min(years[code]),'last':max(years[code]),'seasons':len(years[code])}
    if added<min_new:raise ValueError(f'Only {added} new entries; review data before publishing')
    print(f'Historical NFL game records: {n}; new entries: {added}; total: {old+added}',flush=True)
    return bank

def keys(bank):return {(q['id'],norm(a['name'])) for q in bank for a in q['answers']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path);args=p.parse_args()
    bank=json.loads((ROOT/'scripts/server-bank.json').read_text())
    previous=json.loads(subprocess.check_output(['git','show','HEAD:scripts/server-bank.json'],cwd=ROOT,text=True))
    baseline=keys(previous)|keys(bank)
    with tempfile.TemporaryDirectory() as tmp:
        path=args.archive or Path(tmp)/'nfl-history.zip'
        if not args.archive:download(path)
        for people,games in load_archive(path):bank=add_history(bank,people,games,min_new=0 if any(q.get('historical_nfl_game_logs') for q in previous) else 1000)
    missing=baseline-keys(bank)
    if missing:raise ValueError(f'Refusing to remove {len(missing)} previously accepted entries')
    render(bank,'modern+historical-nba+historical-nfl+preview')

if __name__=='__main__':main()
