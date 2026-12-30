#!/usr/bin/env python3
"""Write evidence for the first five seconds of a local video. No scoring."""
import sys,re,subprocess,json,shutil
from decimal import Decimal
from pathlib import Path
def collect(path,dest):
    if not path.is_file():raise ValueError('A local video file is required')
    if not all(shutil.which(t) for t in ['ffmpeg','ffprobe']):raise ValueError('ffmpeg and ffprobe are required')
    src=str(path.resolve())
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=start_time,duration:stream=index,codec_type,start_time,avg_frame_rate,duration','-of','json',src]))
    dest.mkdir(parents=True,exist_ok=False)
    # Preserve source cadence. showinfo follows the trim so output numbering and PTS align.
    cmd=['ffmpeg','-nostdin','-hide_banner','-loglevel','info','-i',src,'-map','0:v:0','-an','-vf','trim=end=5,showinfo,scale=640:-2','-fps_mode','passthrough','-q:v','2','-start_number','0',str(dest/'f%05d.jpg')]
    r=subprocess.run(cmd,capture_output=True,text=True,errors='replace')
    if r.returncode:raise ValueError(r.stderr[-500:])
    pts=re.findall(r'Parsed_showinfo[^\n]*?\bn:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:\s*([^\s]+)',r.stderr)
    if not pts or len(pts)!=len(list(dest.glob('f*.jpg'))):raise ValueError('Frame timestamps do not match extracted frames')
    rows=[]
    for n,raw,stamp in pts:
        fname='f%05d.jpg'%int(n)
        if not (dest/fname).is_file():raise ValueError('Missing frame')
        s=Decimal(stamp)
        rows.append(dict(file=fname,pts=int(raw),time_s=stamp,first_half=0<=s<Decimal('0.5')))
    if any(Decimal(a['time_s'])>=Decimal(b['time_s']) for a,b in zip(rows,rows[1:])):raise ValueError('Non-increasing timestamps')
    out=dict(source=path.name,metadata=meta,frames=rows)
    (dest/'frames.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(path.name,len(rows),'frames,',sum(x['first_half'] for x in rows),'before 0.5 s')
if __name__=='__main__':
    try:
        if len(sys.argv)!=3:raise ValueError('Usage: frames.py local-video new-directory')
        collect(*map(Path,sys.argv[1:]))
    except (OSError,ValueError,ArithmeticError,subprocess.CalledProcessError) as e:
        sys.exit(str(e) or 'Use a new evidence directory')
