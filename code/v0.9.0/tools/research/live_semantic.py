"""P6-001: synchronous in-memory session adapter for the v0.7.2 frozen verifier.
No game actions, filesystem frame reads, network, private labels or fitting here.
Caller owns chronology and supplies genuine fresh observations. Not thread-safe.
"""
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns
from io import BytesIO
import copy, json, re, uuid
import numpy as np
from PIL import Image
import frozen_semantic as f

FREEZE_SHA='6f15e0ae32d4ba39c00f4860c5d9b294171e5e6f52dde40aa213f86629e4e5fa'
COMMIT='c7ced5886ea37d7393a5993a6f494b30faecc9aa'
FRAME_LIMIT=4*1024*1024
FRAME_NAMES={0:'pre_shop',1:'pre_bag',2:'post_shop',3:'inspect_bag',4:'refresh_shop'}
STOP=f.b.r.STOP


def load_frozen(project):
    """Strict historical byte/runtime check; additions allowed on engineering branch.
    Run from project root (same as historical tools). Does not weaken original check().
    """
    project=Path(project).resolve()
    if Path.cwd().resolve()!=project:raise ValueError('run from project root')
    root=project/'data/research';path=root/f.FREEZE/'bundle.json'
    if f.p.sha(path)!=FREEZE_SHA or (path.parent/'COMPLETE').read_text().strip()!=FREEZE_SHA:raise ValueError('frozen bundle hash mismatch')
    d=f.read_json(path)
    if d['commit']!=COMMIT or d['spec']!=f.SPEC or d['runtime']!=f.runtime():raise ValueError('frozen commit/spec/runtime mismatch')
    if f.git('rev-parse','v0.7.2^{}')!=COMMIT:raise ValueError('v0.7.2 tag mismatch')
    import subprocess
    if subprocess.run(['git','merge-base','--is-ancestor',COMMIT,'HEAD']).returncode:raise ValueError('wrong source ancestry')
    for name,h in d['source_sha256'].items():
        path=project/name
        if not path.resolve().is_relative_to(project) or f.p.sha(path)!=h:raise ValueError('historical source changed: '+name)
    templates,tables=f.deserialize(d)
    if len(tables)!=160:raise ValueError('frozen table count')
    return Engine(templates,tables,f.b.e.rel.load_ocr(root))


def validate_action(action):
    # Mirror frozen public request schema; reject bool masquerading as int.
    if type(action) is not dict or set(action)!= {'type','payload'}:raise ValueError('invalid action schema')
    k=action['type'];p=action['payload']
    if type(k) is not str or k not in f.SPEC['actions'] or type(p) is not dict:raise ValueError('unsupported action')
    if k=='buy':ok=set(p)=={'shop_row'} and type(p['shop_row']) is int and p['shop_row']==0
    else:ok=set(p)==({'slot','quick'} if k=='use_potion' else {'slot'}) and type(p['slot']) is int and p['slot'] in f.SPEC['target_slots'] and (k!='use_potion' or p['quick'] is False)
    if not ok:raise ValueError('unsupported action payload')
    return copy.deepcopy(action)


def decode_png(data):
    if type(data) is not bytes or not 0<len(data)<=FRAME_LIMIT:raise ValueError('PNG bytes size limit')
    try:
        with Image.open(BytesIO(data)) as im:
            if im.format!='PNG' or im.size!=(960,540) or getattr(im,'n_frames',1)!=1:raise ValueError('expected single 960x540 PNG')
            return np.asarray(im.convert('RGB')).copy()
    except (OSError,Image.DecompressionBombError) as e:raise ValueError('invalid PNG') from e


@dataclass(frozen=True)
class Status:
    session_id:str
    state:str
    next_frame:str|None
    action:int|None
    bag_queries:int
    shop_queries:int
    prebag_reads:int
    observation_cost:float
    frames:tuple
    processing_ns:int


class Engine:
    def __init__(self,templates,tables,ocr):
        self.templates=templates;self.tables=tables;self.ocr=ocr
    def start(self,action,rep='constraint_vector',policy='active_gate',prior='uniform_p0.5',cost_id=0):
        a=validate_action(action)
        if (rep,policy) not in f.CONFIGS or prior not in f.SPEC['priors'] or type(cost_id) is not int or not 0<=cost_id<4:raise ValueError('invalid configuration')
        return Session(self,a,rep,policy,prior,cost_id)


class Session:
    def __init__(self,engine,action,rep,policy,prior,ci):
        start=perf_counter_ns();self.id=uuid.uuid4().hex;self.rep=rep;self.policy=policy;self.costs=f.SPEC['costs'][ci]
        self._frames={};self._accepted=[];self._history=();self._stage='initial';self._next=None;self._action=None;self._state='waiting';self._ns=0
        self._ev=None
        if rep=='constant':self._finish(STOP[policy])
        else:
            t=engine.tables[rep,'uniform_p0.2' if policy=='legacy_active' else prior,ci]
            if policy=='active_gate' and t['gate']!='active':self._finish(STOP[t['gate']])
            else:
                self._table=t['static' if policy in ('static','fixed_bag') else 'active']
                # Own OCR cache, share only fixed decoder objects. No shared evidence.
                ocr=f.b.e.rel.Model(engine.ocr,f.b.e.rel.Templates())
                self._ev=f.PublicEvidence({'action':action},lambda j:self._frames[j],engine.templates,ocr)
                self._next=1
        self._ns+=perf_counter_ns()-start
    def _release(self):
        self._frames.clear();self._ev=None;self._next=None
    def _finish(self,act):
        self._action=act;self._state='done';self._release()
    def cancel(self):
        if self._state=='waiting':self._state='cancelled';self._release()
        return self.status()
    def status(self):
        n=self._accepted;b=int(3 in n);s=int(4 in n);pre=int(1 in n)
        return Status(self.id,self._state,FRAME_NAMES.get(self._next),self._action,b,s,pre,self.costs[0]*(b+pre)+self.costs[1]*s,tuple(FRAME_NAMES[j] for j in n),self._ns)
    def submit(self,frame,data):
        if self._state!='waiting' or frame!=FRAME_NAMES[self._next]:raise ValueError('unexpected frame or terminal session')
        start=perf_counter_ns();im=decode_png(data);j=self._next
        self._frames[j]=im;self._accepted.append(j)
        try:
            if j==1:self._next=0
            elif j==0:self._next=2
            else:
                if j==3:self._stage='bag'
                elif j==4:self._stage='both' if self._stage=='bag' else 'shop'
                self._history+=(self._ev.token(j,self.rep),)
                act='bag' if self.policy=='fixed_bag' and self._stage=='initial' else self._table[self._stage].get(self._history,{'action':'reject'})['action']
                if act in STOP:self._finish(STOP[act])
                elif act in ('bag','shop') and act in f.p.ACT[self._stage]:self._next=3 if act=='bag' else 4
                else:raise ValueError('illegal frozen query')
        except Exception:
            self._state='error';self._release();raise
        finally:self._ns+=perf_counter_ns()-start
        return self.status()
