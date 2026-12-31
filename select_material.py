#!/usr/bin/env python3
"""Live source -> evidence -> host question -> explicit selection -> guarded render."""
import argparse, hashlib, json, os, random, re, sys, tempfile, unicodedata
from difflib import SequenceMatcher
from pathlib import Path

def need(ok,msg):
    if not ok: raise ValueError(msg)

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def save(path,data):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,encoding='utf-8',delete=False) as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
    os.replace(f.name,path)

def clean(text):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',text).casefold())

def live(source):
    path=Path(source).resolve(strict=True)
    raw=path.read_text(encoding='utf-8-sig')
    lines=[]
    if path.suffix.lower() in ('.srt','.vtt'):
        for block in re.split(r'\n\s*\n',raw.strip()):
            parts=block.splitlines()
            for i,part in enumerate(parts):
                if '-->' in part:
                    lines.append((part.split('-->')[0].strip(),' '.join(parts[i+1:])));break
    else:
        for i,line in enumerate(raw.splitlines(),1):
            if line.strip():lines.append((str(i),line.strip()))
    need(lines,'未找到有效素材')
    rows=[]; echoes={}
    for i,(at,line) in enumerate(lines,1):
        key=clean(re.sub(r'^.*?「','',re.sub(r'^-?[\d.]+\s+[\d.]+\s+\S+\s+','',line)))
        if len(key)>2: echoes.setdefault(key,[]).append(i)
        rows.append(dict(id=i,at=at,text=line))
    repeated=[x for x in echoes.values() if len(x)>1]
    cues={'愿望':r'想|求|活|要|得到|逃|免|长生|want|wish|survive','控制':r'王|法老|命令|祭司|下令|押|罪|king|order|priest','代价':r'献|葬|祭|痛|死|失去|牺牲|换命|die|sacrifice|pain','转嫁':r'替|代替|应声|骗|轮到|答一次|instead|trade|swap','代际':r'爹|娘|儿子|母亲|孩子|女儿|孙|father|mother|daughter|son'}
    hits={key:[row['id'] for row in rows if re.search(pattern,row['text'],re.I)] for key,pattern in cues.items()}
    windows=[]
    for i in range(1,len(rows)+1):
        refs=set(range(max(1,i-1),min(len(rows),i+1)+1))
        axes=[k for k,ids in hits.items() if refs.intersection(ids)]
        if len(axes)>1 and ('代价' in axes or '转嫁' in axes):
            windows.append(dict(refs=sorted(refs),cues=axes))
    return dict(source=str(path),revision=digest(raw),rows=rows,echoes=repeated,hits=hits,windows=windows)

def lineset(src,choices):
    need(isinstance(choices,list) and 2<=len(choices)<=6,'需要不同的可选内容')
    unique=[]; angles=set()
    for opt in choices:
        need(isinstance(opt,dict) and set(opt)=={'text','angle','refs'},'候选只接受 text、angle、refs')
        s=opt['text']; refs=opt['refs']; angle=opt['angle']
        need(isinstance(s,str) and s.strip()==s and clean(s) and '\n' not in s,'候选必须是正文')
        need(not re.search(r'^(?:[A-ZＡ-Ｚa-z]|\d+)[\s.、:：)）]|推荐|综合以上|以上皆|全都要|默认选|混合方案|都选',s),'去掉编号、推荐和组合项')
        need(isinstance(angle,str) and clean(angle) and clean(angle) not in angles,'每项需要独立冲突')
        angles.add(clean(angle))
        need(isinstance(refs,list) and refs and all(type(r)==int and 1<=r<=len(src['rows']) for r in refs),'引文不在当前稿件内')
        need(all(SequenceMatcher(None,clean(s),other).ratio()<.85 for other in unique),'选项近似重复')
        unique.append(clean(s))
    return choices

def ask(source,candidates,title,path):
    src=live(source)
    need(not path.exists(),'请为新选择使用新记录，勿覆写已提交的选择')
    need(title.strip() and not re.search('推荐|默认选|综合以上',title),'问题需保持中立')
    items=lineset(src,candidates)
    random.SystemRandom().shuffle(items)
    req=dict(source=src['source'],revision=src['revision'],title=title,choices=items)
    save(path,dict(request=req,id=digest(req),reply=None))
    return dict(questions=[dict(title=title,options=[x['text'] for x in items])])

def verify(path):
    state=read(path);req=state['request']
    need(digest(req)==state['id'],'候选内容已改变，请重新提问')
    src=live(req['source'])
    need(src['revision']==req['revision'],'素材已更新，请重新选材')
    lineset(src,req['choices'])
    return state

def answer(path,reply):
    state=verify(path)
    need(state['reply'] is None,'已经选择，如需更改请使用新记录')
    need(set(reply)=={'question','answer'} and reply['question']==state['request']['title'],'回答对应的问题不一致')
    raw=reply['answer']
    need(isinstance(raw,str) and clean(raw),'缺少用户选择')
    matches=[x for x in state['request']['choices'] if clean(x['text'])==clean(raw)]
    need(len(matches)==1,'等待明确选中的原文，不能用序号、超时或猜测代选')
    state['reply']=reply
    save(path,state)
    return selected(path)

def selected(path):
    state=verify(path)
    req=state['request'];reply=state['reply']
    need(reply is not None,'尚未收到用户选择，停止渲染')
    need(reply['question']==req['title'],'问题已改变')
    text=reply['answer']
    match=[x for x in req['choices'] if clean(x['text'])==clean(text)]
    need(len(match)==1,'选择与候选不符')
    return dict(text=text,refs=match[0]['refs'],id=state['id'])

def card(path,plan):
    return check_layout(selected(path),plan)

def check_layout(choice,plan):
    need(choice['text']==plan['text'],'逐字稿必须等于用户定稿')
    fps=plan['fps'];n=plan['frames'];starts=plan['starts']
    need(type(fps) in (float,int) and 0<fps<=240 and type(n)==int and 0<n<=fps*plan['max_seconds'],'黑幕时长越界')
    need(len(starts)==len(choice['text']) and all(type(x)==int and 0<=x<n for x in starts),'逐字时点缺失')
    need(all(a<b for a,b in zip(starts,starts[1:])),'逐字时点必须递增')
    need(n-starts[-1]>=fps*plan['read_seconds'],'全句停留时间不足')
    glyphs=plan['glyphs']
    need(''.join(x['char'] for x in glyphs)==choice['text'],'排版顺序与定稿不符')
    end=starts[-1]
    if plan.get('handdrawn'):
        ends=plan['ends']
        need(len(ends)==len(starts),'缺收笔时间')
        for glyph,on,off in zip(glyphs,starts,ends):
            paths=glyph.get('paths')
            need(not glyph.get('font') and paths and type(off)==int and off<=n and off-on>=len(paths),'每笔至少单独显示一帧，手绘模式禁用字库')
            for width,pts in paths:
                need(width>0 and len(pts)>1 and all(len(pt)==2 for pt in pts),'笔宽或笔迹缺失')
        end=max(ends)
        need(n-end>=fps*plan['read_seconds'],'收笔后停留不足')
    elif plan.get('expressive'):
        need(len({x['font'] for x in glyphs})>=2,'需要不同的字形')
    if plan.get('expressive'):
        need(len({x['size'] for x in glyphs})>=3 and len({x['y'] for x in glyphs})>=3,'检查字号和错落位置')
    return dict(choice,seconds=n/fps,hold=(n-end)/fps)

def main():
    cli=argparse.ArgumentParser(description=__doc__);s=cli.add_subparsers(dest='cmd',required=True)
    p=s.add_parser('scan');p.add_argument('source')
    p=s.add_parser('ask');p.add_argument('source');p.add_argument('choices');p.add_argument('title');p.add_argument('state',type=Path)
    for name in ('reply','ready','card'):
        p=s.add_parser(name);p.add_argument('state',type=Path)
        if name!='ready':p.add_argument('file')
    a=cli.parse_args()
    if a.cmd=='scan':out=live(a.source)
    if a.cmd=='ask':out=ask(a.source,read(a.choices),a.title,a.state)
    if a.cmd=='reply':out=answer(a.state,read(a.file))
    if a.cmd=='ready':out=selected(a.state)
    if a.cmd=='card':out=card(a.state,read(a.file))
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:main()
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as e:
        print(json.dumps({'action':'HOLD','reason':str(e)},ensure_ascii=False),file=sys.stderr);sys.exit(3)
