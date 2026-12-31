#!/usr/bin/env python3
"""Per-unit production decisions. stdout of next is the native host payload only."""
import argparse, hashlib, json, random, re, sys
from pathlib import Path
import gate
from select_material import check_layout, digest, live, lineset, need, save, clean

# Keys map directly to the original evidence gates. Planning is never a PASS.
FIELDS = {
 'S01':'主体 身份 区域 边界 控制方向 另一种读法',
 'S02':'发起者 受益者 承受者 传递路径',
 'S03':'空间分离 主次 遮挡 缩图可读性',
 'M01':'触发物 感受记忆 满足体验',
 'M02':'想得到 想免除 特权',
 'M03':'熟悉经验 矛盾 障碍 理解成本',
 'E01':'身份辨识 权力来源 强制命令 无权拒绝者 史实与虚构',
 'E02':'主持者 付出者 生效动作 交换物 禁忌 后果',
 'M04':'欲望 难度 禁忌或代价 视听 共同作用 排斥风险',
 'B01':'刺激 反常 诱因 同窗区间 声画分工',
 'B02':'起止站位 动作过程 受力 物件去向 镜头承接',
 'B03':'首次停留 当次满足 剩余矛盾 下次反馈 等待风险',
 'B04':'兑现 反转 反噬 首尾呼应',
 'H01':'刺激对象 刺激时点 状态变化',
 'H02':'正常预期 实际偏差 异常时点',
 'H03':'具体好处 记忆触发 欲望时点',
 'H04':'半秒交集 同一事件 时间精度',
 'H05':'前三秒景别 空间叙事 首句 字幕遮挡',
 'H06':'前五秒兑现 未决代价 下一步',
 'H07':'动作动因 接触时点 镜头跟随 声源 反应 稳定性',
 'F01':'起止时间 反馈时点 强弱依据 首次预留 后续预留 验证',
 'F02':'预期 悬念 重复动作 新信息',
 'F03':'视线 表情 口型 重心 脚步 接触 受力 绳链端点 背景层',
 'F04':'前后帧 主体延续 位置 轴向 遮挡来源 运镜动因',
 'F05':'节拍 音效 环境声 配音情绪 语速 字幕时机 高潮峰值',
 'F06':'初始特权 实际获利 代价累积 反转触发 最终代价 循环含义',
 'F07':'画幅 时长 语言 字幕 内容来源 景别 节律 字形 声音 禁用项 其他锁定项',
 'A01':'版本 样本 人数 暴露 对照 排除',
 'A02':'定向 异常识别 记忆提及 愿望 好感 联合命中',
 'A03':'即时满足 后续等待 切走 留存 中断 控制变量 反例',
 'A04':'比较条件 指标 差异 不确定性 因果边界'
}
AXES = '空间分配 基础记忆 反馈 时间 节律'.split()
FACTORS = '欲望 难度 禁忌或代价 视听'.split()
OPS = ('select','create','revise')
def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'),object_pairs_hook=gate.unique)

def impact():
    return {k:'' for k in AXES+FACTORS}

def review(d,place):
    need(set(d)==set(impact()),place+' 需逐项检查五维和四个反馈因素')
    for name,v in d.items():
        need(gate.nonempty(v),place+' 缺少 '+name)
    need(len(set(d.values()))==len(d),place+' 不可用同一句代填多项')

def template(stage,profile):
    reg=gate.registry()
    need(set(reg)==set(FIELDS),'变量表与逐关判据不同步')
    # Planning checks downstream effects too. Only evidence grading stays stage-specific.
    active=set(gate.gates(stage,profile))|{'F07'}
    if stage!='audience':
        active.update(k for k,(_,pr,_) in reg.items()
                      if not k.startswith('A') and (not pr or pr==profile))
    rows={}; later={}
    for k,(stages,pr,name) in reg.items():
        if k in active:
            rows[k]={x:'' for x in FIELDS[k].split()}
        else:
            later[k]=dict(name=name,fields=FIELDS[k].split(),
                          reason='非该系列' if pr and pr!=profile else '留到'+'/'.join(stages))
    return rows,later

def create(op,stage,profile,source,target,editable=None,timing=False):
    src=live(source)
    need(op in OPS and gate.nonempty(target),'缺少操作或具体对象')
    variables,deferred=template(stage,profile)
    if editable is not None:
        need(op=='revise' and all(type(i)==int and 1<=i<=len(src['rows']) for i in editable),'局部修改行号无效')
    need(not timing or editable is not None,'锁时间需指定局部修改行号')
    return dict(operation=op,stage=stage,profile=profile,source=src['source'],
                revision=src['revision'],target=target,editable=editable,lock_time=timing,wording={},
                instruction='',impact=impact(),variables=variables,deferred=deferred,questions={})

def schedule(p):
    src=live(p['source'])
    need(src['revision']==p['revision'],'素材发生变化，重新取材并核对原决定')
    base=create(p['operation'],p['stage'],p['profile'],p['source'],p['target'],p['editable'],p['lock_time'])
    need(set(p)==set(base) and p['deferred']==base['deferred'],'阶段记录不完整')
    need(gate.nonempty(p['instruction']),'填入用户原话与已锁定条件')
    review(p['impact'],p['target'])
    rows=p['variables'];qs=p['questions'];owners={}
    need(set(rows)==set(base['variables']),'缺失或新增关卡')
    for k,fields in rows.items():
        need(set(fields)==set(base['variables'][k]),k+' 缺少变量')
        for var,v in fields.items():
            key=k+'.'+var
            need(gate.nonempty(v),key+' 未判定，请核对素材或关联问题')
            if v.startswith('?'):
                need(not k.startswith('A'),'试映事实需取证')
                owners.setdefault(v[1:],[]).append(key)
            else:
                mode,_,note=v.partition('|')
                need(mode in ('指定','保持','事实','执行','不涉及','缺证') and gate.nonempty(note),key+' 缺少处理依据')
                need(mode!='缺证',key+' 需先取证 '+note)
    need(p['stage']=='audience' or owners or any(v.startswith('指定|') for row in rows.values() for v in row.values()),
         '当前操作没有用户指定依据或真实问题，不能默认替选')
    need(set(qs)==set(owners),'所有待选变量必须与问题一一关联 '+str(set(qs)^set(owners)))
    need(len({clean(q['title']) for q in qs.values() if q['title']})==sum(bool(q['title']) for q in qs.values()),
         '不同问题必须能区分，避免旧回复落到新问题')
    for index,key in p['wording'].items():
        need(index in {str(r) for r in p['editable'] or []},'定稿绑定须指向允许修改的段号')
        if key not in qs:
            group,_,field=key.partition('.')
            need(rows[group][field].startswith('指定|'),'绑定须为问题键或指定原句')
    for name,q in qs.items():
        need(gate.nonempty(name) and set(q)=={'after','affects','based_on','title','options'},'问题字段错误 '+name)
        for key in ['after','affects']:
            a=q[key]
            need(isinstance(a,list) and all(gate.nonempty(i) for i in a) and len(set(a))==len(a),name+' 的依赖或影响范围无效')
        need(q['affects'] and set(q['after'])<=qs.keys(),name+' 缺少影响范围或引用未知前置问题')
    order=[]
    while len(order)<len(qs):
        available=[k for k in qs if k not in order and set(qs[k]['after'])<=set(order)]
        need(available,'问题存在循环依赖')
        order+=available
    return src,owners,order

def validate_question(q,src,fields,basis):
    need(q['based_on']==basis,'先按本轮前置答复重新构思后续问题 '+str(basis))
    title=q['title']
    need(gate.nonempty(title) and not re.search(r'推荐|默认|综合以上|\n',title),'问题需具体中立')
    items=[]
    for opt in q['options']:
        need(set(opt)=={'text','angle','refs','impact','changes'},'候选字段不完整')
        review(opt['impact'],opt['text'])
        need(set(opt['changes'])==set(fields) and all(gate.nonempty(x) for x in opt['changes'].values()),'每项要落实所有关联变量')
        need(not re.search(r'^(?:[（(]?[A-DＡ-Ｄ][）).、：:]|[①-⑩])|以上都|全部方案|默认|都可以|优先选|建议选|[→\n]',opt['text']),'只保留当下动作或成句')
        items.append({k:opt[k] for k in ('text','angle','refs')})
    lineset(src,items)
    need(len({digest(x['changes']) for x in q['options']})==len(items),'候选对变量没有真实区别')
    return items

def session(path):
    p=load(path);src,owners,order=schedule(p)
    receipt=path.with_name(path.name+'.answers.json')
    fixed=digest({k:v for k,v in p.items() if k not in ('questions','impact')})
    state=load(receipt) if receipt.exists() else dict(fixed=fixed,sent={},answers={})
    need(state['fixed']==fixed,'对象、指令或变量范围变化，需要新记录')
    qs=p['questions'];answers=state['answers'];sent=state['sent']
    need(not (answers.keys() & sent.keys()) and (answers.keys()|sent.keys())<=qs.keys(),'答复状态错误')
    need(len(sent)<=3,'本轮问题数超过三题')
    for key,old in {**sent,**answers}.items():
        q=qs[key]
        need(old['id']==digest(q),'已推送的问题发生变化 '+key)
        validate_question(q,src,owners[key],{k:answers[k]['answer'] for k in q['after']})
        need(sorted(old['options'])==sorted(x['text'] for x in q['options']),'推送选项不符')
        if key in answers:
            need(old['question']==q['title'],'答复不对应')
            if 'direct' in old:
                validate_direct(old,src,owners[key])
            else:need(old['answer'] in old['options'],'答案不在原选项内')
    return p,src,owners,order,receipt,state

def advance(path):
    p,src,owners,order,file,state=session(path)
    sent=state['sent'];answers=state['answers'];qs=p['questions']
    if not sent:
        used=set();seen=set()
        for key in order:
            q=qs[key]
            if key in answers or not set(q['after'])<=answers.keys():continue
            domains=set(q['affects'])|{i.split('.')[0] for i in owners[key]}
            if used & domains:continue
            basis={k:answers[k]['answer'] for k in q['after']}
            opts=validate_question(q,src,owners[key],basis)
            need(clean(q['title']) not in seen,'本轮问题重复')
            seen.add(clean(q['title']))
            texts=[i['text'] for i in opts];random.SystemRandom().shuffle(texts)
            sent[key]=dict(id=digest(q),options=texts)
            used.update(domains)
            if len(sent)==3:break
        save(file,state)
    return dict(questions=[dict(title=qs[k]['title'],options=v['options']) for k,v in sent.items()])

def validate_direct(record,src,fields):
    # Free text or a transcription of a user-supplied screenshot, never a synthetic choice.
    obj=record['direct'];value=record['answer']
    need(set(obj)=={'source','refs','changes','impact'} and gate.nonempty(obj['source']),'缺少原始指令出处')
    need(gate.nonempty(value) and clean(value) and not re.fullmatch(
        r'[a-z]|[0-9]+|第?[一二三四五六]个?|都行|都可以|随便|继续|是|好|这个|不选|你选',clean(value)),'无法确认具体内容')
    review(obj['impact'],'用户另给的内容')
    need(set(obj['changes'])==set(fields) and all(gate.nonempty(x) for x in obj['changes'].values()),'新指令需要重新落实影响')
    need(isinstance(obj['refs'],list) and obj['refs'] and all(type(i)==int and 1<=i<=len(src['rows']) for i in obj['refs']),'来源行号错误')

def reply(path,records):
    p,src,owners,_,file,state=session(path)
    if isinstance(records,dict):records=[records]
    need(isinstance(records,list) and records,'等待真实答复')
    for record in records:
        need({'answer','question'}<=record.keys()<= {'answer','question','questionItemId','direct'},'答复字段错误')
        keys=[k for k in state['sent'] if p['questions'][k]['title']==record['question']]
        need(len(keys)==1,'未推送、已选过或问题不一致')
        k=keys[0];sent=state['sent'][k]
        if 'direct' in record:
            validate_direct(record,src,owners[k])
        else:need(record['answer'] in sent['options'],'非原选项，明确新指令请走指定流程，含糊回答继续等待')
        state['answers'][k]=dict(state['sent'].pop(k),**record)
    save(file,state)
    return dict(accepted=list(state['answers']),waiting=list(state['sent']))

def ready(path):
    p,src,owners,order,file,state=session(path)
    answers=state['answers']
    need(set(answers)==set(order) and not state['sent'],'尚未选完，请执行 next，等待真实答复')
    selected={};variables=p['variables']
    for key in order:
        ans=answers[key]
        if 'direct' in ans:
            opt=dict(ans['direct'],text=ans['answer'])
        else:
            opt=next(x for x in p['questions'][key]['options'] if x['text']==ans['answer'])
        selected[key]=opt
        for var,value in opt['changes'].items():
            k,f=var.split('.',1);variables[k][f]='用户选择|'+value
    return dict(target=p['target'],instruction=p['instruction'],selected=selected,
                variables=variables,impact=p['impact'],ticket=digest([p,answers]))

def cues(source):
    path=Path(source);text=path.read_text(encoding='utf-8-sig')
    if path.suffix.lower() in ('.srt','.vtt'):
        out=[]
        for block in re.split(r'\n\s*\n',text.strip()):
            parts=block.splitlines()
            for i,line in enumerate(parts):
                if '-->' in line:
                    out.append((line,'\n'.join(parts[i+1:])));break
        return out
    return [(r['at'],r['text']) for r in live(path)['rows']]

def compare(path,output):
    approved=ready(path);p=load(path)
    need(p['editable'] is not None,'局部比对需在 new 指定 --edit')
    before=cues(p['source']);after=cues(output)
    need(len(before)==len(after),'行数或字幕段数改变')
    for i,(a,b) in enumerate(zip(before,after),1):
        if i not in p['editable']:need(a==b,'越界修改 '+str(i)+' '+a[0])
        elif p['lock_time']:need(a[0]==b[0],'锁定时间改变 '+str(i))
        if str(i) in p['wording']:
            need(b[1]==wording(approved,p['wording'][str(i)]),'第 '+str(i)+' 段不符定稿')
    return dict(ticket=approved['ticket'],protected=len(before)-len(set(p['editable'])),time_locked=p['lock_time'])

def export(path,key,out):
    ready(path);p,src,owners,_,_,state=session(path)
    need(not out.exists(),'请另存新记录')
    q=p['questions'][key];r=state['answers'][key]
    need('direct' not in r,'用户另给定稿，保留原始指令，不冒充原候选')
    options=validate_question(q,src,owners[key],q['based_on'])
    req=dict(source=src['source'],revision=src['revision'],title=q['title'],choices=options)
    save(out,dict(request=req,id=digest(req),reply=dict(question=q['title'],answer=r['answer'])))
    return dict(selection=str(out))

def wording(approved,key):
    if key in approved['selected']:
        text=approved['selected'][key]['text']
    else:
        group,_,field=key.partition('.')
        mode,_,text=approved['variables'][group][field].partition('|')
        need(mode=='指定','逐字稿必须是明确指定或实际答复')
    return text

def card(path,key,layout):
    approved=ready(path)
    return check_layout(dict(id=approved['ticket'],text=wording(approved,key)),load(layout))

def fingerprint(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1048576),b''):h.update(block)
    return h.hexdigest()

def inspect_result(path,artifact,report):
    approved=ready(path);p=load(path)
    need(artifact.stat().st_size>0,'空文件')
    need(artifact.resolve()!=Path(p['source']).resolve(),'成品请另存，保留原稿')
    if p['editable'] is not None:compare(path,artifact)
    blank={k:{x:'' for x in row} for k,row in approved['variables'].items()}
    check=dict(ticket=approved['ticket'],artifact=str(artifact.resolve()),sha256=fingerprint(artifact),
               impact=impact(),evidence=blank)
    if not report.exists():
        save(report,check)
        raise ValueError('已创建复查表，按实物逐项填入位置与结果，再运行 finish')
    got=load(report)
    for k in ('ticket','artifact','sha256'):
        need(got[k]==check[k],'决定或成品变化，请重新复查')
    review(got['impact'],'完成后复查')
    rows=got['evidence']
    need(set(rows)==set(blank),'复查范围错误')
    for k,row in rows.items():
        need(set(row)==set(blank[k]),k+' 遗漏复查变量')
        for name,v in row.items():
            status,_,fact=v.partition('|')
            need(status in ('核对','不涉及') and gate.nonempty(fact),k+'.'+name+' 未核对或未解决')
    return dict(action='REVIEW_RECORDED',artifact=check['artifact'],ticket=check['ticket'],
                checked=sum(len(r) for r in rows.values()))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='cmd',required=True)
    n=sub.add_parser('new')
    n.add_argument('operation',choices=OPS);n.add_argument('stage',choices=gate.STAGES)
    n.add_argument('profile',choices=gate.PROFILES);n.add_argument('source');n.add_argument('target')
    n.add_argument('plan',type=Path);n.add_argument('--edit',nargs='+',type=int);n.add_argument('--lock-time',action='store_true')
    for cmd in ('next','reply','ready','compare','export','finish','card'):
        a=sub.add_parser(cmd);a.add_argument('plan',type=Path)
        if cmd=='finish':a.add_argument('artifact',type=Path);a.add_argument('report',type=Path)
        if cmd in ('export','card'):a.add_argument('key')
        if cmd in ('reply','compare','export','card'):a.add_argument('file',type=Path)
    a=cli.parse_args();path=a.plan
    if a.cmd=='new':
        need(not path.exists() and not path.with_name(path.name+'.answers.json').exists(),'请另建新版本')
        data=create(a.operation,a.stage,a.profile,a.source,a.target,a.edit,a.lock_time)
        save(path,data)
        return dict(plan=str(path),active=list(data['variables']),deferred=list(data['deferred']))
    if a.cmd=='finish':return inspect_result(path,a.artifact,a.report)
    if a.cmd=='card':return card(path,a.key,a.file)
    if a.cmd=='next':return advance(path)
    if a.cmd=='reply':return reply(path,load(a.file))
    if a.cmd=='ready':return ready(path)
    if a.cmd=='compare':return compare(path,a.file)
    if a.cmd=='export':return export(path,a.key,a.file)

if __name__=='__main__':
    try:print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (KeyError,TypeError,ValueError,AttributeError,IndexError,OSError) as e:
        print(json.dumps(dict(action='HOLD',reason=str(e)),ensure_ascii=False),file=sys.stderr)
        sys.exit(3)
