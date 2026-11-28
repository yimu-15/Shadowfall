"""Terminal-only hierarchical evidence backoff. Inputs are observed tokens, not labels.
No claim of a calibrated probability bound or safety certification.
"""
import json

STOP={'reject':2,'failure':0,'success':1}
METHODS=('gold_receipt','fused','naive_backoff','supported_backoff','sensitivity_backoff')
GAMMA=2.0
MIN_CONDITIONAL_GROUPS=2

def coarse(stage,history):
    h=list(history)
    if stage in ('bag','both'):
        t=json.loads(h[1])
        if len(t)!=2:raise ValueError("invalid fused bag token")
        h[1]=json.dumps(t[:1],separators=(',',':'))
    return tuple(h)

def missing(stage,history):
    return stage in ('bag','both') and json.loads(history[1])[1]=='unknown'

def risk(action,interval):
    lo,hi=(min(1.,max(0.,v)) for v in interval)
    return {'reject':.2,'failure':hi,'success':5*(1-lo)}[action]

def tilt(p,gamma):
    p=min(1.,max(0.,p));return gamma*p/(1-p+gamma*p)

def choose(method,stage,history,fine,base):
    """Never override known/conflicting quantity, nonreject decision, or query.
    Coarse posterior is a marginal over quantity, not automatically conditional
    on missingness. Sensitivity policy assumes bounded missingness odds tilt.
    Empirical endpoint probabilities remain endpoints: not population bounds.
    """
    tab=base if method=='gold_receipt' else fine
    entry=tab[stage].get(tuple(history)); act=entry['action'] if entry else 'reject'
    meta={'known':entry is not None,'reason':'original','candidate':None,'conditional_groups':None,'guard_risk':None}
    if method in ('gold_receipt','fused') or act!='reject' or not missing(stage,history):return act,meta
    c=base[stage].get(coarse(stage,history)); meta['reason']='coarse_unavailable'
    if not c or c['groups']<3 or c['action'] not in ('failure','success'):return act,meta
    candidate=c['action'];meta['candidate']=candidate;meta['conditional_groups']=entry['groups'] if entry else 0
    if method=='naive_backoff':meta['reason']='naive_accept';return candidate,meta
    if method=='supported_backoff':
        if not entry or entry['groups']<MIN_CONDITIONAL_GROUPS:meta['reason']='insufficient_conditional_support';return act,meta
        bound=max(risk(candidate,c['posterior_interval']),risk(candidate,entry['posterior_interval']))
    elif method=='sensitivity_backoff':
        lo,hi=c['posterior_interval'];bound=risk(candidate,(tilt(lo,1/GAMMA),tilt(hi,GAMMA)))
        if entry:bound=max(bound,risk(candidate,entry['posterior_interval']))
    else:raise ValueError(method)
    meta['guard_risk']=bound
    if bound<.2-1e-12:meta['reason']='guard_accept';return candidate,meta
    meta['reason']='guard_reject';return act,meta

def execute(method, fine,base, reveal,cost):
    stage='initial';history=[reveal('initial')];qs=[];trace=[]
    while True:
        act,meta=choose(method,stage,history,fine,base)
        trace.append(dict(stage=stage,history=history[:],action=act,**meta))
        if act in STOP:return dict(action=STOP[act],queries=qs,spent=sum(cost[0 if q=='bag' else 1] for q in qs),trace=trace)
        if not (stage=='initial' and act in ('bag','shop') or stage=='bag' and act=='shop'):raise ValueError('invalid query path')
        qs.append(act);stage='bag' if act=='bag' else 'both' if len(qs)==2 else 'shop';history.append(reveal(stage))
