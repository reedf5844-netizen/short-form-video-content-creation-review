#!/usr/bin/env python3
"""Validate an AI/author evidence ledger. This does not infer meaning from pixels."""
from pathlib import Path
import argparse, json, math, sys
TOPICS={'#spatial-composition': 'S01 S02 S03', '#pleasure-linked-memory': 'M01 M02 M03', '#royal-authority-and-ritual': 'E01 E02', '#feedback-intensity': 'M04', '#half-second-feedback': 'B01 H01 H02 H03 H04 H05 H06', '#action-and-transitions': 'B02 H07 F03 F04 F05 F07', '#reserved-viewing-time': 'B03 F01 F02', '#cost-and-reversal': 'B04 F06', '#audience-testing': 'A01 A02 A03 A04'}
STAGES=('idea','board','opening','film','audience')
PROFILES=('general','egypt')
HERE=Path(__file__).resolve().parent
TABLE=HERE.parent/'references'/'gates.md' if HERE.name=='scripts' else HERE/'gates.md'
def need(cond,reason):
    if not cond: raise ValueError(reason)
def nonempty(v):
    return isinstance(v,str) and v.strip().lower() not in ('','...','…','review','Invalid evidence or timing','Invalid evidence or timing','todo','pass','Invalid evidence or timing','n/a','-','Invalid evidence or timing','Invalid evidence or timing','Invalid evidence or timing')
def number(x):
    return type(x) in (int,float) and math.isfinite(x)
def registry():
    out={}
    for row in TABLE.read_text(encoding='utf-8').splitlines():
        if not row.startswith('|') or row.startswith(('|ID','|---')): continue
        k,scope,name,rule,example=row.strip('|').split('|')
        stages,_,profile=scope.partition('@')
        need(k not in out and set(stages.split('/'))<=set(STAGES) and profile in ('',*PROFILES),'Invalid gate ID or scope')
        out[k]=(stages.split('/'),profile,name)
    need(len(out)==31 and list(out)[0]=='S01','Missing criteria or invalid first gate')
    return out
def gates(stage,profile):
    need(stage in STAGES and profile in PROFILES,'Unknown stage or profile')
    return {k:n for k,(s,p,n) in registry().items() if stage in s and (not p or p==profile)}
def topic_map():
    return {k: topic for topic, keys in TOPICS.items() for k in keys.split()}
def new(title,stage,profile):
    topics=topic_map()
    result=dict(version=title,stage=stage,profile=profile,source='',constraints='',checks={})
    if stage in ('opening','film'):result.update(duration=None)
    if stage=='film':result.update(events=[],transitions=[],no_transition_reason='',max_gap=None)
    for k,n in gates(stage,profile).items():
        row=dict(name=n,tag=topics[k],status='PENDING',at='',fact='',reason='')
        if k in ('H01','H02','H03'):row.update(window=[])
        if k=='M04':row['factors']={x:'' for x in ('desire','difficulty','taboo_or_cost','audiovisual')}
        if k=='A02':row.update(joint=None,total=None)
        result['checks'][k]=row
    return result
def interval(x,limit):
    return isinstance(x,list) and len(x)==2 and all(number(n) for n in x) and 0<=x[0]<x[1]<=limit
def fields(d,keys):
    return isinstance(d,dict) and all(nonempty(d.get(k)) for k in keys.split())
def coverage(d,k):
    dur=d['duration']
    if k=='F01':
        es=d.get('events')
        need(isinstance(es,list) and es,'Missing event table')
        end=0
        for e in es:
            need(fields(e,'evidence payoff next strength') and interval(e.get('span'),dur),'Invalid event evidence or span')
            a,b=e['span']
            need(abs(a-end)<0.00001,'Event spans have gaps, overlaps or incorrect order')
            need(e.get('beat') is None or (number(e['beat']) and a<=e['beat']<b),'Payoff time outside event')
            end=b
        need(abs(end-dur)<0.00001,'Event table does not cover the entire film')
    if k in ('F02','F03','F05'):
        key={'F02':'change','F03':'motion','F05':'sound'}[k]
        need(all(fields(e,key) for e in d['events']),'Missing event field: '+key)
    if k=='F04':
        ts=d.get('transitions')
        need(isinstance(ts,list) and (ts or nonempty(d.get('no_transition_reason'))),'Missing transitions or continuity explanation')
        prev=-1
        for t in ts:
            need(fields(t,'before carrier after sound') and number(t.get('t')) and prev<t['t']<dur,'Invalid transition evidence or time')
            prev=t['t']
    if k=='F07' and d.get('max_gap') is not None:
        gap=d['max_gap']
        need(number(gap) and gap>0,'max_gap must be positive')
        beats=[e['beat'] for e in d['events'] if e.get('beat') is not None]
        need(beats,'Invalid evidence or timing')
        pts=[0]+beats+[dur]
        largest=max(y-x for x,y in zip(pts,pts[1:]))
        if largest>gap+0.00001:return ('FAIL','Payoff gap %.3f exceeds limit %.3f seconds'%(largest,gap))
def check(d):
    need(isinstance(d,dict) and fields(d,'version stage profile'),'Missing version or scope')
    expected=gates(d['stage'],d['profile'])
    topics=topic_map()
    rows=d.get('checks')
    need(isinstance(rows,dict) and set(rows)==set(expected),'Gate set differs from the selected stage')
    need(fields(d,'source constraints'),'Provide source and constraints')
    timed=d['stage'] in ('opening','film')
    if timed:need(number(d.get('duration')) and d['duration']>0,'Provide actual duration')
    for k,n in expected.items():
        r=rows[k]
        need(isinstance(r,dict) and r.get('name')==n,k+': invalid or incomplete record')
        need(r.get('tag',topics[k])==topics[k],k+': invalid or incomplete record')
        state=r.get('status')
        need(state in ('PASS','FAIL','UNKNOWN','PENDING'),k+': invalid or incomplete record')
        if state=='PENDING': return k,'PENDING','Next gate pending'
        if state=='UNKNOWN':
            need(nonempty(r.get('reason')),k+': invalid or incomplete record')
            return k,state,r['reason']
        need(fields(r,'at fact reason'),k+': invalid or incomplete record')
        if state=='FAIL':return k,state,r['reason']
        if k=='M04':
            need(fields(r.get('factors'),'desire difficulty taboo_or_cost audiovisual'),k+': invalid or incomplete record')
        if k in ('H01','H02','H03'):
            w=r.get('window')
            need(interval(w,d['duration']),k+': invalid or incomplete record')
            if w[0]>=0.5:return k,'FAIL','Invalid evidence or timing'
        if k=='H04':
            windows=[rows[j]['window'] for j in ('H01','H02','H03')]
            if max(w[0] for w in windows)>=min([.5]+[w[1] for w in windows]):
                return k,'FAIL','Invalid evidence or timing'
        if k in ('H05','H06') and d['duration']+1e-6 < (3 if k=='H05' else 5):
            return k,'UNKNOWN','Invalid evidence or timing'
        if k.startswith('F'):
            issue=coverage(d,k)
            if issue:return k,*issue
        if k=='A02':
            a,b=r.get('joint'),r.get('total')
            need(type(a) is int and type(b) is int and b>0 and 0<=a<=b,'Invalid evidence or timing')
    return None,'PASS','The current stage ledger passed structural validation'
def unique(pairs):
    obj={}
    for k,v in pairs:
        need(k not in obj,'Duplicate JSON key '+k)
        obj[k]=v
    return obj
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='cmd',required=True)
    sub.add_parser('tags')
    p=sub.add_parser('new')
    p.add_argument('version');p.add_argument('stage',choices=STAGES);p.add_argument('profile',choices=PROFILES)
    p=sub.add_parser('check');p.add_argument('ledger',type=Path)
    args=parser.parse_args()
    if args.cmd=='tags':
        print(json.dumps(topic_map(),ensure_ascii=False,indent=2))
        return 0
    if args.cmd=='new':
        print(json.dumps(new(args.version,args.stage,args.profile),ensure_ascii=False,indent=2))
        return 0
    d=json.loads(args.ledger.read_text(encoding='utf-8'),object_pairs_hook=unique)
    k,s,reason=check(d)
    action={'FAIL':'STOP','UNKNOWN':'HOLD','PENDING':'NEXT','PASS':'STAGE_OK'}[s]
    keys=list(gates(d['stage'],d['profile']))
    ignored=keys[keys.index(k)+1:] if k else []
    print(json.dumps(dict(version=d['version'],stage=d['stage'],action=action,gate=k,tag=topic_map().get(k),status=s,reason=reason,not_evaluated=ignored),ensure_ascii=False))
    return {'FAIL':2,'UNKNOWN':3,'PENDING':4,'PASS':0}[s]
if __name__=='__main__':
    try:sys.exit(main())
    except (ValueError,TypeError,OSError,KeyError,OverflowError) as e:
        print(json.dumps(dict(action='INVALID',error=str(e)),ensure_ascii=False),file=sys.stderr)
        sys.exit(1)
