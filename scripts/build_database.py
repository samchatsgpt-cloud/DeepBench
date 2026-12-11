#!/usr/bin/env python3
"""Build 62 team prompts. Preview is deliberately incomplete; no claim of all-time coverage."""
import argparse,csv,json,sys,unicodedata
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[1]
# Canonical IDs, historical codes (Basketball Reference / nflverse / common aliases).
NBA_ALIAS={'BRK':'BKN','NJN':'BKN','NYN':'BKN','NYA':'BKN','BUF':'LAC','SDC':'LAC','SDR':'HOU','VAN':'MEM','NOH':'NOP','NOK':'NOP','SEA':'OKC','PHO':'PHX','CHH':'CHA','CHO':'CHA','CAP':'WAS','WSB':'WAS','BAL':'WAS','CHP':'WAS','CHZ':'WAS','SYR':'PHI','PHW':'GSW','SFW':'GSW','MNL':'LAL','ROC':'SAC','CIN':'SAC','KCO':'SAC','KCK':'SAC','STL':'ATL','MLH':'ATL','TRI':'ATL','FTW':'DET','NOJ':'UTA','NOK':'NOP','NJ':'BKN','NO':'NOP','GS':'GSW','SA':'SAS','UTAH':'UTA','NY':'NYK','PHILA':'PHI','WSH':'WAS','LA':'LAL'}
NFL_ALIAS={'LAR':'LAR','LA':'LAR','STL':'LAR','RAM':'LAR','SD':'LAC','SDG':'LAC','OAK':'LV','LVR':'LV','RAI':'LV','WSH':'WAS','JAC':'JAX','HST':'HOU','GNB':'GB','KAN':'KC','NWE':'NE','NOR':'NO','SFO':'SF','TAM':'TB','CLT':'IND','CRD':'ARI','OTI':'TEN','RAV':'BAL','HTO':'TEN','HOUO':'TEN','BOS':'NE','PHO':'ARI','STL_CARDS':'ARI','CHI_CARDS':'ARI','BAL_COLTS':'IND','DAL_TEXANS':'KC','NY_TITANS':'NYJ','HOU_OILERS':'TEN','TEN_OILERS':'TEN','CLE_RAMS':'LAR','POR_SPARTANS':'DET','BOS_REDSKINS':'WAS','BOS_BRAVES':'WAS','PIT_PIRATES':'PIT','CHI_STALEYS':'CHI'}
def norm(s):return ''.join(c.lower() for c in unicodedata.normalize('NFD',s) if c.isascii() and c.isalnum())
def seed():
    bank=[]
    for line in (ROOT/'data/preview-rosters.txt').read_text().splitlines():
        l,c,t,n=line.split('|'); names=n.split(';'); bank.append(dict(id=l.lower()+'-'+c.lower(),league=l,team=t,code=c,prompt=t,answers=[dict(name=x,score=35 if i<3 else 65 if i<6 else 100) for i,x in enumerate(names)]))
    # Merge previously curated season rosters, without draft lists.
    return bank

def canonical(league,code,season):
    code=code.strip().upper()
    if league=='NBA':
        if code=='BAL' and season<1964:raise ValueError('Original Baltimore Bullets were a defunct franchise; exclude those rows')
        return NBA_ALIAS.get(code,code)
    if league!='NFL':raise ValueError('Unknown league '+league)
    # Use explicit historically ambiguous franchise codes in normalized CSV.
    if code=='HOU' and season<2002:raise ValueError('Use HOU_OILERS or DAL_TEXANS where applicable; HOU before 2002 is ambiguous')
    if code in ('BAL','BLT') and season<1996:raise ValueError('Use BAL_COLTS for historical Colts, not BAL')
    if code=='STL' and 1960<=season<=1987:raise ValueError('Use STL_CARDS for the historical Cardinals')
    return NFL_ALIAS.get(code,code)

def import_csv(path,bank,merge_preview=False):
    """Require verified positive participation rows, not roster membership."""
    index={(q['league'],q['code']):q for q in bank}; by=defaultdict(dict); counts=defaultdict(set); seen=set(); season_types={'REG','POST'}
    with open(path,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f); required={'league','team_code','season','player_id','player_name','games','season_type','source'}
        if not required<=set(reader.fieldnames or []):raise ValueError('Missing CSV columns: '+str(required-set(reader.fieldnames or [])))
        for row in reader:
            l=row['league'].strip().upper(); y=int(row['season']); t=row['season_type'].strip().upper(); g=int(row['games']); pid=row['player_id'].strip(); n=row['player_name'].strip(); src=row['source'].strip()
            if l not in ('NBA','NFL') or t not in season_types or not pid or not norm(n) or not src.startswith('https://') or not (1920<=y<=2100) or (l=='NBA' and y<1947) or not 0<=g<=100:raise ValueError('Invalid participation row '+str(reader.line_num))
            if not g:continue
            c=canonical(l,row['team_code'],y); key=(l,c)
            if key not in index:raise ValueError(f'Unknown franchise {l}/{c}; remove explicitly defunct franchises or map correctly')
            ident=(l,c,y,pid,t)
            if ident in seen:raise ValueError(f'Duplicate participation row: {ident}')
            seen.add(ident); counts[key].add(y); k=norm(n)
            prev=by[key].get(k)
            if prev:prev['games']+=g;prev['first']=min(prev['first'],y);prev['last']=max(prev['last'],y)
            else:by[key][k]={'name':n,'games':g,'first':y,'last':y,'source':src}
    for k,q in index.items():
        if len(by[k])<20:raise ValueError(f'Insufficient imported names for {k}: {len(by[k])}; refusing to overwrite preview')
        a=[]
        for n,v in by[k].items():
            # estimated tenure proxy, not submission rarity
            v['score']=35 if v['games']>=100 else 65 if v['games']>=20 else 100
            a.append(v)
        if merge_preview:
            a.extend(x for x in q['answers'] if norm(x['name']) not in by[k])
        q['answers']=sorted(a,key=lambda a:a['name'].casefold());q['coverage']={'first':min(counts[k]),'last':max(counts[k]),'seasons':len(counts[k])}
    return bank

def render(bank,mode):
    assert len(bank)==62 and len({q['id'] for q in bank})==62 and sum(q['league']=='NBA' for q in bank)==30 and sum(q['league']=='NFL' for q in bank)==32
    assert all(len({norm(a['name']) for a in q['answers']})==len(q['answers']) and q['answers'] for q in bank)
    meta={'mode':mode,'expanded':mode!='preview','total_teams':62,'nba_teams':30,'nfl_teams':32,'answer_entries':sum(len(q['answers']) for q in bank),'all_time_verified':False}
    dump=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    html=(ROOT/'scripts/template.html').read_text().replace('__DATA__',dump(bank)).replace('__META__',dump(meta))
    (ROOT/'index.html').write_text(html,encoding='utf-8');(ROOT/'scripts/server-bank.json').write_text(dump(bank),encoding='utf-8');(ROOT/'data/manifest.json').write_text(json.dumps(meta,indent=2)+'\n');print(meta)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--participation',type=Path);p.add_argument('--merge-preview',action='store_true');a=p.parse_args(); b=seed();render(import_csv(a.participation,b,a.merge_preview) if a.participation else b,'modern+preview' if a.merge_preview and a.participation else 'imported' if a.participation else 'preview')
