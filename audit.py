#!/usr/bin/env python3
"""Evidence-bound short-film review. Requires Python 3, ffmpeg and ffprobe."""
import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import gate
import motion

VISUAL = {'S01','S02','S03','M01','M02','M03','E01','E02','M04',
          'B01','B02','B03','B04','H01','H02','H03','H04','H05','H06',
          'H07','F01','F02','F03','F04','F05','F06','F07'}
TEMPORAL = {'B02','H07','F03','F04','F05','F06'}
AUDIO = {'H01','H04','H05','H07','F05'}
EPS = 0.001


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def run(args):
    p = subprocess.run(args, capture_output=True, text=True, errors='replace')
    require(p.returncode == 0, p.stderr[-1200:] or 'Media command failed')
    return p


def write_new(path, data):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write('\n')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'),
                      object_pairs_hook=gate.unique)


def valid_time(t, duration):
    return gate.number(t) and 0 <= t < duration


def scan(source, folder, motion_analysis=True):
    source = source.resolve(strict=True)
    require(source.is_file(), 'Source must be a local file')
    info = json.loads(run(['ffprobe','-v','error','-show_format','-show_streams',
                           '-of','json',str(source)]).stdout)
    streams = info['streams']
    require(any(s['codec_type']=='video' for s in streams), 'Video stream required')
    audio = any(s['codec_type']=='audio' for s in streams)
    duration = float(info['format']['duration'])
    require(math.isfinite(duration) and duration > 0, 'Invalid media duration')
    folder.mkdir(parents=True, exist_ok=False)
    # Detector thresholds produce candidates for review, never semantic verdicts.
    cmd = ['ffmpeg','-nostdin','-hide_banner','-i',str(source),'-map','0:v:0',
           '-vf','blackdetect=d=0.08:pix_th=0.10,freezedetect=n=-50dB:d=0.30,select=gt(scene\\,0.30),showinfo']
    if audio:
        cmd += ['-map','0:a:0','-af','silencedetect=n=-45dB:d=0.25,volumedetect']
    cmd += ['-f','null','-']
    log = run(cmd).stderr
    flags = []
    def flag(kind, start, end=None):
        if valid_time(start, duration):
            flags.append(dict(id='D%04d' % (len(flags)+1), kind=kind,
                              start=start, end=min(end, duration) if end is not None else None))
    for line in log.splitlines():
        if 'Parsed_showinfo' in line:
            m = re.search(r'pts_time:([\d.eE+-]+)', line)
            if m: flag('scene_candidate', float(m.group(1)))
        if 'black_start:' in line:
            m = re.search(r'black_start:([\d.]+).*black_end:([\d.]+)', line)
            if m: flag('black_interval', float(m.group(1)), float(m.group(2)))
        for label, kind in [('freeze_start:', 'freeze_start'), ('silence_start:', 'silence_start')]:
            if label in line:
                m = re.search(re.escape(label)+r'\s*([\d.]+)', line)
                if m: flag(kind, float(m.group(1)))
    if motion_analysis:
        for f in motion.analyze(source,duration):
            flag(f['kind'],f['start'],f['end'])
    peak = re.search(r'max_volume:\s*(-?[\d.]+|\-inf) dB', log)
    peak_db = float(peak.group(1)) if peak and peak.group(1) != '-inf' else None
    data = dict(schema=1, source=str(source), sha256=digest(source), duration=duration,
                motion_analysis=motion_analysis, audio=audio, video=next(s for s in streams if s['codec_type']=='video'), peak_db=peak_db, detector_settings=dict(scene=0.30,
                black_min_s=0.08, freeze_min_s=0.30, silence_min_s=0.25),
                flags=flags, samples=[])
    write_new(folder/'scan.json', data)
    return data


def sample(folder, times):
    manifest = read(folder/'scan.json')
    source = Path(manifest['source'])
    require(digest(source)==manifest['sha256'], 'Source changed; rescan')
    for t in times:
        require(valid_time(t, manifest['duration']), 'Sample time outside media')
        index = len(manifest['samples']) + 1
        stem = 'sample-%05d' % index
        image = folder/(stem+'.jpg')
        require(not image.exists(), 'Sample output already exists')
        run(['ffmpeg','-nostdin','-v','error','-ss',str(t),'-i',str(source),
             '-map','0:v:0','-frames:v','1','-vf','scale=960:-2','-q:v','2',str(image)])
        require(image.is_file(), 'No video frame at requested time')
        record = dict(id=stem, time=t, image=image.name, image_sha256=digest(image))
        if manifest['audio']:
            start=max(0,t-0.25)
            length=min(0.5,manifest['duration']-start)
            wav=folder/(stem+'.wav')
            require(not wav.exists(), 'Audio output already exists')
            run(['ffmpeg','-nostdin','-v','error','-ss',str(start),'-i',str(source),
                 '-t',str(length),'-map','0:a:0','-ac','1','-ar','24000',str(wav)])
            require(wav.is_file(), 'No audio sample')
            record.update(audio=wav.name, audio_sha256=digest(wav),
                          audio_span=[start,start+length])
        manifest['samples'].append(record)
    # Atomic replacement keeps the prior manifest intact on interruption.
    tmp=folder/'scan.json.tmp'
    write_new(tmp, manifest)
    tmp.replace(folder/'scan.json')


def local_file(folder, name):
    require(isinstance(name,str) and Path(name).name == name, 'Invalid evidence filename')
    p=(folder/name).resolve()
    require(p.parent==folder.resolve() and p.is_file(), 'Missing or unsafe evidence file')
    return p


def verify_manifest(folder):
    m=read(folder/'scan.json')
    require(m.get('schema')==1, 'Unsupported manifest schema')
    require(digest(Path(m['source']))==m['sha256'], 'Source hash mismatch')
    require(gate.number(m['duration']) and m['duration']>0, 'Invalid duration')
    samples={}
    for s in m['samples']:
        require(s['id'] not in samples and valid_time(s['time'],m['duration']),
                'Duplicate sample or invalid timestamp')
        require(digest(local_file(folder,s['image']))==s['image_sha256'], 'Image hash mismatch')
        if m['audio']:
            require(digest(local_file(folder,s['audio']))==s['audio_sha256'], 'Audio hash mismatch')
            require(gate.interval(s['audio_span'],m['duration']+EPS), 'Invalid audio span')
        samples[s['id']]=s
    return m,samples


HERE = Path(__file__).resolve().parent
DEFAULT_POLICY = HERE.parent/'policies'/'default.json' if HERE.name=='scripts' else HERE/'default.json'


def policy_check(policy, media, ledger):
    require(policy.get('schema')==1, 'Unsupported policy schema')
    require(ledger.get('policy_sha256')==hashlib.sha256(
        json.dumps(policy,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        'Policy changed; create a new ledger or explicitly rebind after review')
    if policy.get('require_motion_analysis',True):
        require(media.get('motion_analysis') is True, 'Motion analysis required by policy')
    if policy.get('require_audio'):
        require(media['audio'], 'Policy requires an audio stream')
    limits=policy.get('duration_s')
    if limits is not None:
        require(isinstance(limits,list) and len(limits)==2 and
                all(gate.number(x) for x in limits) and 0<limits[0]<=limits[1],
                'Invalid duration policy')
        require(limits[0]<=media['duration']<=limits[1], 'Duration violates policy')
    ratio=policy.get('aspect_ratio')
    if ratio is not None:
        require(isinstance(ratio,list) and len(ratio)==2 and
                all(gate.number(x) and x>0 for x in ratio), 'Invalid aspect policy')
        v=media['video']
        require(abs(v['width']/v['height']-ratio[0]/ratio[1])<=0.01,
                'Aspect ratio violates policy')
    peak_limit=policy.get('max_peak_db')
    if peak_limit is not None:
        require(gate.number(peak_limit) and peak_limit<=0, 'Invalid peak policy')
        require(media['peak_db'] is not None and media['peak_db']<=peak_limit,
                'Audio peak exceeds policy or audio measurement unavailable')
    gap=policy.get('max_payoff_gap_s')
    if gap is not None and ledger['stage']=='film':
        require(gate.number(gap) and gap>0, 'Invalid payoff gap policy')
        beats=[e['beat'] for e in ledger.get('events',[]) if e.get('beat') is not None]
        require(beats and all(gate.number(t) and 0<=t<media['duration'] for t in beats),
                'Payoff timestamps required')
        points=[0]+beats+[media['duration']]
        require(all(a<=b for a,b in zip(points,points[1:])), 'Payoffs out of order')
        require(max(b-a for a,b in zip(points,points[1:]))<=gap+EPS,
                'Payoff interval exceeds policy')


def policy_hash(policy):
    return hashlib.sha256(json.dumps(policy,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def audit(ledger, folder, policy):
    m,samples=verify_manifest(folder)
    require(ledger.get('source_sha256')==m['sha256'], 'Ledger source hash mismatch')
    stage=ledger['stage']
    policy_check(policy,m,ledger)
    require(stage in ('opening','film'), 'Media audit requires opening or film stage')
    require(gate.number(ledger.get('duration')) and abs(ledger['duration']-m['duration'])<=0.05,
            'Ledger duration differs from media')
    k,status,reason=gate.check(ledger)
    if status!='PASS':
        return dict(action='STOP', gate=k, status=status, reason=reason), {'FAIL':2,'UNKNOWN':3,'PENDING':4}[status]
    checks=ledger['checks']
    for key,row in checks.items():
        if key not in VISUAL: continue
        ids=row.get('evidence_ids')
        require(isinstance(ids,list) and ids and all(i in samples for i in ids),
                key+': missing evidence IDs')
        require(gate.nonempty(row.get('reviewer')), key+': reviewer required')
        t=row.get('time_s')
        require(valid_time(t,m['duration']), key+': valid time_s required')
        require(any(abs(samples[i]['time']-t)<=0.25+EPS for i in ids),
                key+': evidence does not match time_s')
        if stage=='opening':
            require(t<min(5,m['duration']), key+': evidence outside opening')
        if key in ('H01','H02','H03'):
            a,b=row['window']
            require(any(a-EPS<=samples[i]['time']<=b+EPS for i in ids),
                    key+': evidence outside cue window')
        if key in TEMPORAL:
            require(len({samples[i]['time'] for i in ids})>=2,
                    key+': at least two distinct times required')
        if key in AUDIO and m['audio']:
            require(any('audio' in samples[i] for i in ids), key+': audio evidence required')
    if stage=='film':
        # Require three ordered, nearby samples for each declared handoff.
        for event in ledger.get('events',[]):
            ids=event.get('evidence_ids')
            require(isinstance(ids,list) and ids and all(i in samples for i in ids),
                    'Each event needs evidence IDs')
            a,b=event['span']
            require(any(a-EPS<=samples[i]['time']<b+EPS for i in ids),
                    'Event evidence outside span')
            if event.get('beat') is not None:
                require(any(abs(samples[i]['time']-event['beat'])<=0.25+EPS for i in ids),
                        'Payoff evidence must be near beat')
        for tr in ledger.get('transitions',[]):
            ids=tr.get('evidence_ids')
            require(isinstance(ids,list) and len(ids)>=3 and all(i in samples for i in ids),
                    'Transition needs before, handoff and after evidence')
            ts=[samples[i]['time'] for i in ids]
            require(all(a<b for a,b in zip(ts,ts[1:])) and ts[0]<tr['t']<ts[-1]
                    and ts[-1]-ts[0]<=2.0, 'Transition evidence must bracket handoff within 2 seconds')
    # Every automated flag needs a human disposition. Scene cuts and freezes can be intentional.
    dispositions=ledger.get('detector_review',{})
    require(isinstance(dispositions,dict), 'Invalid detector review')
    for flag in m['flags']:
        if stage=='opening' and flag['start']>=5: continue
        d=dispositions.get(flag['id'],{})
        require(d.get('decision') in ('intentional','false_positive','issue'),
                flag['id']+': detector disposition required')
        require(gate.nonempty(d.get('reason')) and gate.nonempty(d.get('reviewer')),
                flag['id']+': reason and reviewer required')
        if d['decision']=='issue':
            return dict(action='STOP', status='FAIL', flag=flag['id'], reason=d['reason']),2
    peak=m.get('peak_db')
    if peak is not None and peak>=-0.1:
        d=dispositions.get('audio_peak',{})
        require(d.get('decision') in ('intentional','false_positive','issue')
                and gate.nonempty(d.get('reason')) and gate.nonempty(d.get('reviewer')),
                'Audio peak near full scale requires review')
        if d['decision']=='issue':
            return dict(action='STOP',status='FAIL',flag='audio_peak',reason=d['reason']),2
    return dict(action='EVIDENCE_CHECKED',status='PASS',
                scope=stage,source_sha256=m['sha256'],
                note='Evidence integrity and declared constraints checked. Visual judgments remain reviewer-dependent.'),0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='cmd',required=True)
    p=sub.add_parser('scan');p.add_argument('video',type=Path);p.add_argument('folder',type=Path);p.add_argument('--skip-motion',action='store_true')
    p=sub.add_parser('sample');p.add_argument('folder',type=Path);p.add_argument('times',type=float,nargs='+')
    p=sub.add_parser('template');p.add_argument('folder',type=Path)
    p.add_argument('version');p.add_argument('stage',choices=('opening','film'))
    p.add_argument('profile',choices=gate.PROFILES);p.add_argument('--policy',type=Path,default=DEFAULT_POLICY)
    p=sub.add_parser('check');p.add_argument('ledger',type=Path);p.add_argument('folder',type=Path)
    p.add_argument('--policy',type=Path,default=DEFAULT_POLICY)
    args=parser.parse_args()
    if args.cmd=='scan':
        m=scan(args.video,args.folder,not args.skip_motion)
        print(json.dumps(dict(sha256=m['sha256'],duration=m['duration'],flags=len(m['flags']))))
    elif args.cmd=='sample':
        sample(args.folder,args.times)
        print('Samples saved in '+str(args.folder))
    elif args.cmd=='template':
        m,_=verify_manifest(args.folder)
        policy=read(args.policy)
        ledger=gate.new(args.version,args.stage,args.profile)
        ledger.update(source=m['source'],source_sha256=m['sha256'],duration=m['duration'],
                      policy_sha256=policy_hash(policy),detector_review={})
        for row in ledger['checks'].values():
            row.update(evidence_ids=[],reviewer='',time_s=None)
        print(json.dumps(ledger,indent=2,ensure_ascii=False))
    else:
        result,code=audit(read(args.ledger),args.folder,read(args.policy))
        print(json.dumps(result,indent=2,ensure_ascii=False))
        return code
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except (ValueError,TypeError,KeyError,IndexError,OSError) as exc:
        print(json.dumps(dict(action='HOLD',status='INVALID_EVIDENCE',reason=str(exc)),
                         ensure_ascii=False),file=sys.stderr)
        sys.exit(3)
