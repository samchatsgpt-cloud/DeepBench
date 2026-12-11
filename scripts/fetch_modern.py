#!/usr/bin/env python3
"""Download documented modern participation sources; never claim all-time coverage.
No requests to scrape Sports Reference. Outputs normalized, deduplicated evidence.
"""
import argparse,csv,gzip,io,re,urllib.request, tempfile, time, http.client
from pathlib import Path
from collections import defaultdict
from build_database import canonical,seed,ROOT
NBA='https://raw.githubusercontent.com/NocturneBear/NBA-Data-2010-2024/main/'
NFL='https://github.com/nflverse/nflverse-data/releases/download/snap_counts/'
FIELDS=['league','team_code','season','player_id','player_name','games','season_type','source']
NBA_FILES=[(f'regular_season_box_scores_2010_2024_part_{i}.csv','REG') for i in range(1,4)]+[('play_off_box_scores_2010_2024.csv','POST')]
TEAMS={(q['league'],q['code']) for q in seed()}
def rows(url):
    # Finish and validate each download before yielding rows, so retries never
    # contribute partial records. Use plain CSV for NFL to avoid bad gzip assets.
    with tempfile.TemporaryFile() as downloaded:
        for attempt in range(1, 4):
            try:
                downloaded.seek(0); downloaded.truncate()
                print(f'Downloading {url} (attempt {attempt}/3)', flush=True)
                request=urllib.request.Request(url, headers={
                    'User-Agent':'DeepBench data importer', 'Accept-Encoding':'identity'})
                with urllib.request.urlopen(request, timeout=90) as response:
                    expected=response.headers.get('Content-Length')
                    while chunk:=response.read(1024*1024):
                        downloaded.write(chunk)
                    if expected is not None and downloaded.tell()!=int(expected):
                        raise EOFError(f'Incomplete download: {downloaded.tell()} of {expected} bytes')
                if downloaded.tell()==0:raise EOFError('Empty download')
                downloaded.seek(0)
                if url.endswith('.gz'):
                    # Verify the complete gzip stream including its checksum.
                    with gzip.GzipFile(fileobj=downloaded) as gz:
                        while gz.read(1024*1024):pass
                    downloaded.seek(0)
                break
            except (OSError, EOFError, http.client.HTTPException) as exc:
                print(f'Download failed: {url}: {exc}', flush=True)
                if attempt==3:raise
                time.sleep(2**attempt)
        stream=gzip.GzipFile(fileobj=downloaded) if url.endswith('.gz') else downloaded
        with io.TextIOWrapper(stream, encoding='utf-8-sig', newline='') as text:
            yield from csv.DictReader(text)
def minutes(v):
    v=str(v or '').strip()
    if not v:return 0
    try:return float(v)
    except ValueError:pass
    if re.fullmatch(r'\d+:\d+(?:\.\d+)?',v):
        m,s=v.split(':');return float(m)+float(s)/60
    if re.fullmatch(r'PT(?:\d+M)?(?:\d+(?:\.\d+)?S)?',v):
        m=re.search(r'(\d+)M',v);s=re.search(r'(\d+(?:\.\d+)?)S',v);return (float(m[1]) if m else 0)+(float(s[1])/60 if s else 0)
    raise ValueError('Unrecognized minutes '+v)
def nba_row(r,kind):
    if str(r['comment'] or '').strip().lower() not in ('','nan','none'):return None
    if minutes(r['minutes'])<=0:return None
    year=str(r['season_year']).strip();m=re.fullmatch(r'(\d{4})(?:-(\d{2}|\d{4}))?',year)
    if not m:raise ValueError('Unexpected NBA season '+year)
    # Official NBA game IDs encode the season's starting year. Prefer this to a bare calendar-year label.
    gid=str(r['gameId']).strip().removesuffix('.0').zfill(10)
    if not re.fullmatch(r'\d{10}',gid) or gid[:3] != ('002' if kind=='REG' else '004'):
        raise ValueError('Unexpected NBA game identifier '+gid)
    y=2001+int(gid[3:5])
    if int(m[1]) not in (y-1,y):raise ValueError('NBA season/game ID mismatch')
    return ('NBA',canonical('NBA',r['teamTricode'],y),y,str(r['personId']).strip(),r['personName'].strip(),kind,str(r['gameId']).strip())
def nfl_row(r):
    if not any(float(r[k] or 0)>0 for k in ('offense_snaps','defense_snaps','st_snaps')):return None
    y=int(r['season']);t=r['game_type'].upper();kind='REG' if t=='REG' else 'POST' if t in ('POST','WC','DIV','CON','SB') else None
    if not kind:raise ValueError('Unknown NFL game type '+t)
    return ('NFL',canonical('NFL',r['team'],y),y,r['pfr_player_id'].strip(),r['player'].strip(),kind,r['game_id'].strip())
def run(out):
    groups=defaultdict(set); sources={}; names={}
    def add(iterator,convert,url):
        count=0
        for r in iterator:
            v=convert(r)
            if not v:continue
            l,c,y,p,n,t,g=v
            if (l,c) not in TEAMS or not p or not n or not g:raise ValueError('Unknown/missing participation identity: '+str(v))
            key=(l,c,y,p,t);groups[key].add(g);sources[key]=url;names[key]=n;count+=1
        if count<1000:raise ValueError('Suspiciously small source '+url)
        print(url,count,flush=True)
    for file,kind in NBA_FILES:
        url=NBA+file;add(rows(url),lambda r:nba_row(r,kind),url)
    for year in range(2013,2026):
        url=NFL+f'snap_counts_{year}.csv';add(rows(url),nfl_row,url)
    coverage=defaultdict(set)
    for l,c,y,p,t in groups:coverage[l,c].add(p)
    if any(len(coverage[k])<100 for k in TEAMS):raise ValueError('Incomplete modern download; not overwriting roster')
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp=out.with_suffix('.tmp')
    with tmp.open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(FIELDS)
        for key,g in sorted(groups.items()):
            l,c,y,p,t=key;w.writerow([l,c,y,p,names[key],len(g),t,sources[key]])
    tmp.replace(out);print('Wrote',len(groups),'participation rows')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=ROOT/'data/modern-participation.csv');run(p.parse_args().output)
