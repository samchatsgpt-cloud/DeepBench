#!/usr/bin/env python3
"""Add pre-2011 NBA/BAA regular-season participation to the existing bank.
Source: CC0 mirror of Sumitro Datta's NBA/ABA/BAA season totals.
Never remove existing answers or modify NFL teams; fail before rendering on bad data.
"""
import json, re
from collections import defaultdict
from build_database import ROOT, canonical, norm, render
from fetch_modern import rows

SOURCE = 'https://raw.githubusercontent.com/cse151a-nba-project/data/main/Player%20Totals.csv'
# These franchises ceased operations, and are not ancestors of today's 30 teams.
DEFUNCT = {'AND','BLB','BOM','CHS','CLR','DTF','DNN','INJ','INO','INP','PIT','PRO','SHE','STB','TRH','WAT','WSC'}
# Overrides for historical codes in Basketball Reference; ambiguous codes use era/league.
def franchise(code, year, league, known):
    code = code.strip().upper()
    if code == 'TOT' or re.fullmatch(r'\d+TM', code): return None
    if code == 'BAL' and year < 1964: return None
    if code == 'WAS' and year <= 1951: return None # original Washington Capitols
    if code == 'DEN' and year <= 1950: return None # original Denver Nuggets
    if code == 'IND' and year <= 1953: return None # original Indianapolis Olympians
    if code == 'IND': return 'IND'
    if code in DEFUNCT: return None
    if code == 'TRI': return 'ATL'
    if code == 'WSH' and year <= 1951: return None
    if code == 'CHH': return 'CHA' # original Charlotte Hornets history retained by Charlotte
    mapped = canonical('NBA', code, year)
    if mapped not in known: raise ValueError(f'Unmapped NBA franchise {code} in {year}; review before importing')
    return mapped

def add_history(bank, records):
    teams = {q['code']:q for q in bank if q['league']=='NBA'}
    if len(teams)!=30 or len(bank)!=62: raise ValueError('Expected full existing 62-team bank')
    old_count=sum(len(q['answers']) for q in bank)
    if old_count<18000: raise ValueError('Expected expanded modern bank; refusing to overwrite')
    found=defaultdict(dict); years=defaultdict(set); seen=set(); source_count=0
    for row in records:
        r={k.strip().lower():v for k,v in row.items() if k is not None}
        lg=r['lg'].strip().upper(); year=int(r['season'])
        if lg not in ('NBA','BAA') or not 1947<=year<=2010: continue
        code=(r.get('team') or r.get('tm') or '').strip().upper()
        g=int(float(r['g'])); name=r['player'].strip().rstrip('*').strip(); pid=r['player_id'].strip()
        if g<=0: continue
        if not name or not pid or not 0<g<=100: raise ValueError('Invalid historical participation row')
        team=franchise(code,year,lg,teams)
        if team is None: continue
        identity=(team,year,pid)
        if identity in seen: raise ValueError(f'Duplicate historical record {identity}')
        seen.add(identity); source_count+=1; years[team].add(year)
        key=norm(name)
        if not key: raise ValueError('Missing normalized name')
        d=found[team].setdefault(key,dict(name=name,games=0,first=year,last=year,source=SOURCE))
        d['games']+=g; d['first']=min(d['first'],year); d['last']=max(d['last'],year)
    if source_count<10000 or len(years)!=30 or min(years['BOS'])!=1947 or max(years['BOS'])!=2010:
        raise ValueError('Historical source coverage check failed')
    added=0
    for team,q in teams.items():
        existing={norm(a['name']) for a in q['answers']}
        for key,d in found[team].items():
            if key in existing: continue
            d['score']=35 if d['games']>=100 else 65 if d['games']>=20 else 100
            q['answers'].append(d); added+=1
        q['answers'].sort(key=lambda a:a['name'].casefold())
        q['historical_regular_seasons']={'first':min(years[team]),'last':max(years[team]),'count':len(years[team])}
    print(f'Historical NBA rows: {source_count}; new entries: {added}; total: {old_count+added}')
    return bank

if __name__=='__main__':
    bank=json.loads((ROOT/'scripts/server-bank.json').read_text())
    bank=add_history(bank,rows(SOURCE))
    render(bank,'modern+historical-nba+preview')
