"""Offline regression tests with fictitious replies in a temporary directory only."""
from tempfile import TemporaryDirectory
from pathlib import Path
from copy import deepcopy
import sys
import decisions as d
from select_material import selected

def reject(fn,*args,expected=None):
    try:fn(*args)
    except ValueError as e:
        if expected:assert expected in str(e),str(e)
        return
    raise AssertionError('unexpected acceptance '+fn.__name__)

def axes(tag):
    return {k:tag+' '+k for k in d.impact()}

def baseline(op):
    data=d.create(op,'opening','egypt',src,'测试片头',[4] if op=='revise' else None,op=='revise')
    data['instruction']='测试指令，保留时长'
    data['impact']=axes('测试')
    for k,row in data['variables'].items():
        for name in row:row[name]='保持|测试稿 '+name
    data['variables']['F07']['时长']='指定|不改时长'
    return data

def ask(data,key,var,domain,after=None):
    k,v=var.split('.')
    data['variables'][k][v]='?'+key
    opts=[dict(text=t,angle=a,refs=[1],changes={var:a},impact=axes(a))
          for t,a in [('父亲松手','释手'),('祭司抽绳','牵引')]]
    data['questions'][key]=dict(title=key+'，第一眼看见谁动？',options=opts,affects=[domain],
                                 after=after or [],based_on={})
def sample(q):
    return dict(question=q['title'],answer='父亲松手')

with TemporaryDirectory() as temp:
    root=Path(temp);src=root/'sample.srt'
    if len(sys.argv)>1:src.write_bytes(Path(sys.argv[1]).read_bytes())
    else:
        src.write_text(''.join(f'{i}\n00:00:{i*2:02d},000 --> 00:00:{i*2+1:02d},440\n三个月前\n动作{i}\n\n' for i in range(1,7)))
    for stage in d.gate.STAGES:
        for profile in d.gate.PROFILES:
            active,deferred=d.template(stage,profile)
            assert set(active)|set(deferred)==set(d.gate.registry()) and not set(active)&set(deferred)
            assert ('E02' in active)==(profile=='egypt' and stage!='audience')
    for op in d.OPS:
        plan=baseline(op)
        d.schedule(plan)
        for key in d.impact():
            broken=deepcopy(plan);broken['impact'][key]=''
            reject(d.schedule,broken,expected=key)
        for k,row in plan['variables'].items():
            for f in row:
                broken=deepcopy(plan);del broken['variables'][k][f]
                reject(d.schedule,broken,expected=k)
    print('OK scopes, five dimensions, four factors, missing fields in all operations')
    path=root/'case.json';data=baseline('select')
    for key,var,domain in [('一','S01.主体','动作'),('二','M01.触发物','动作'),('三','H05.首句','台词'),
                           ('四','F05.节拍','音效'),('五','F07.字形','字形')]:ask(data,key,var,domain)
    ask(data,'六','S02.传递路径','绳',['一'])
    for t in ['A. 先出手','推荐出手','都可以','综合以上','①伸手','（B）敲碗']:
        bad=deepcopy(data);bad['questions']['一']['options'][0]['text']=t;d.save(path,bad)
        reject(d.advance,path)
    bad=deepcopy(data);bad['questions']['一']['options'][0]['impact'].pop('时间');d.save(path,bad)
    reject(d.advance,path)
    bad=deepcopy(data);bad['questions']['一']['after']=['六'];d.save(path,bad)
    reject(d.advance,path,expected='循环')
    d.save(path,data)
    reject(d.ready,path)
    batch=d.advance(path)['questions']
    assert [q['title'][0] for q in batch]==['一','三','四']
    assert all(set(q)=={'title','options'} for q in batch)
    assert d.advance(path)['questions']==batch
    reject(d.reply,path,dict(question=batch[0]['title'],answer='A'))
    d.reply(path,[sample(batch[0])]);reject(d.ready,path)
    assert d.advance(path)['questions']==batch[1:]
    reject(d.reply,path,sample(batch[0]))
    d.reply(path,[sample(q) for q in batch[1:]])
    reject(d.advance,path,expected='前置答复')
    data['questions']['六']['based_on']={'一':'父亲松手'}
    d.save(path,data)
    batch=d.advance(path)['questions']
    assert [q['title'][0] for q in batch]==['二','五','六']
    direct=dict(question=batch[1]['title'],answer='三个月前',direct=dict(source='测试截图',refs=[6],
        impact=axes('指定'),changes={'F07.字形':'手绘原句'}))
    reject(d.reply,path,dict(direct,answer='都行'))
    d.reply(path,[sample(batch[0]),direct,sample(batch[2])])
    assert not d.advance(path)['questions']
    layout=root/'layout.json'
    def title(text):
        return dict(text=text,frames=48,fps=24,starts=[i*2 for i in range(len(text))],
                    max_seconds=2,read_seconds=1,glyphs=[dict(char=c) for c in text])
    d.save(layout,title('三个月前'));assert d.card(path,'五',layout)['seconds']==2
    reject(d.card,path,'一',layout)
    assert d.ready(path)['selected']['五']['text']=='三个月前'
    d.export(path,'一',root/'receipt.json')
    assert selected(root/'receipt.json')['text']=='父亲松手'
    reject(d.export,path,'五',root/'not-original.json')
    data['questions']['一']['title']='换题';d.save(path,data)
    reject(d.ready,path,expected='发生变化')
    print('OK 3+3 batching, same-domain deferral, partial replies, dependencies, stale plans, direct input, legacy export')
    path=root/'revision.json';data=baseline('revise')
    data['variables']['F07']['字幕']='指定|三个月前'
    data['wording']={'4':'F07.字幕'}
    d.save(path,data)
    assert d.card(path,'F07.字幕',layout)['seconds']==2
    reject(d.card,path,'F07.字形',layout)
    assert d.advance(path)=={'questions':[]}
    out=root/'edit.srt';raw=src.read_text()
    cue4=d.cues(src)[3];cue6=d.cues(src)[5]
    assert '三个月前' in cue6[1]
    good=raw.replace(cue4[0]+'\n'+cue4[1],cue4[0]+'\n三个月前',1)
    out.write_text(raw)
    reject(d.compare,path,out,expected='不符定稿')
    out.write_text(good)
    count=d.compare(path,out)['protected']
    out.write_text(good.replace(cue6[0]+'\n三个月前',cue6[0]))
    reject(d.compare,path,out,expected='越界修改 6')
    out.write_text(good.replace(cue4[0],cue4[0].split(' --> ')[0]+' --> 00:00:08,222'))
    reject(d.compare,path,out,expected='锁定时间')
    out.write_text(good);report=root/'after.json'
    reject(d.inspect_result,path,out,report,expected='复查表')
    reject(d.inspect_result,path,out,report)
    r=d.load(report);r['impact']=axes('复查')
    for row in r['evidence'].values():
        for f in row:row[f]='核对|测试 '+f
    d.save(report,r);assert d.inspect_result(path,out,report)['checked']>0
    out.write_text(good+'\n')
    reject(d.inspect_result,path,out,report,expected='成品变化')
    src.write_text(raw+'\n')
    reject(d.ready,path,expected='素材发生变化')
    print('OK protected',count,'cues, regression at',cue6[0],', locked timing and output binding')
