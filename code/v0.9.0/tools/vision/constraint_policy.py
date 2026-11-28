"""RGB-only action constraints. Supervised templates fit on training visible states only."""
import json
from collections import defaultdict
import action_conditioned_policy as old
import relational_policy as rel
import robust_policy as r
import active_policy as a

REPS=('generic','conditioned','conjunctive','constraint_vector')
POLICIES=('always_failure','reject_all','uniform_static','uniform_active','robust50','fixed_bag','fixed_shop','fixed_both')
S,V,U='satisfied','violated','unknown'

def key(im,box):
    x0,y0,x1,y1=box
    return a.sha(im[2*y0:2*y1,2*x0:2*x1].tobytes())

def bag_keys(im):
    return {**{f'row{i}':key(im,(64,90+15*i,242,104+15*i)) for i in range(8)},
            'weapon':key(im,(255,90,419,105)), 'armor':key(im,(255,122,419,137))}

def annotations(state):
    return {**{f'row{i}':(state['inventory_items'][i],state['inventory_quantities'][i]) for i in range(8)},
            'weapon':state['equipped_weapon'],'armor':state['equipped_armor']}

class Templates:
    def __init__(self,values=None):self.values=values or {}
    @classmethod
    def fit(cls,train):
        bins=defaultdict(lambda:defaultdict(set))
        for z in train:
            for i in (1,3):
                for name,value in annotations(z['states'][i]).items():
                    bins[name,z['bag_keys'][i][name]][value].add(z['group'])
        return cls({k:next(iter(v)) for k,v in bins.items() if len(v)==1 and len(next(iter(v.values())))>=2})
    def decode(self,keys):return {k:self.values.get((k,h)) for k,h in keys.items()}
    def export(self):return [dict(field=k[0],sha256=k[1],value=v) for k,v in sorted(self.values.items())]

def eq(x,y):return U if x is None or y is None else S if x==y else V

def AND(*values):return V if V in values else U if U in values else S

def diff(x,y):return None if x is None or y is None else y-x

def count_potions(bag):
    if bag is None:return None
    rows=[bag[f'row{i}'] for i in range(8)]
    if any(z is None for z in rows):return None
    return sum(n for item,n in rows if item=='health_potion')

def constraints(action,e,before,after):
    kind=action['type']; slot=action['payload'].get('slot');g=diff(e['gold_before'],e['gold_after'])
    q=diff(count_potions(before),count_potions(after))
    if kind in ('buy','sell'):
        return (eq(g, -10 if kind=='buy' else 5),eq(q,1 if kind=='buy' else -1))
    if kind=='use_potion':
        hp=old.hp_relation(e['hp_before'],e['hp_after'])
        return (AND(eq(g,0),U if hp=='unknown' else S if hp=='consistent' else V),eq(q,-1))
    a.req(kind=='equip' and type(slot) is int and 0<=slot<8,'unsupported action')
    target=before.get(f'row{slot}') if before else None
    item=target[0] if target else None
    gear={'rusted_blade':'weapon','leather_armor':'armor'}.get(item)
    # Request slot is public; requested identity comes only from decoded pre-bag RGB.
    identity=U
    if gear and after:
        other='armor' if gear=='weapon' else 'weapon'
        identity=AND(eq(after[gear],item),eq(after[other],before[other]))
    removed=U if target is None or after is None or not gear else eq(after[f'row{slot}'],('',0))
    return (AND(eq(g,0),identity),removed)

def tokens(action,e,before,after):
    c=constraints(action,e,before,after)
    return {'generic':e['generic'],'conditioned':e['conditioned'],'conjunctive':AND(*c),'constraint_vector':list(c)}

def histories(features,rep):
    i,b,s=(token(features[j],rep) for j in (2,3,4))
    return {'initial':[i],'bag':[i,b],'shop':[i,s],'both':[i,b,s]}

def token(e,rep):return json.dumps(e[rep],separators=(',',':'))

def fit(train):
    tables={}
    for rep in REPS:
        rows=[dict(label=z['label'],group=z['group'],scenario=rel.SCENARIO[z['mode']],history=histories(z['features'],rep)) for z in train]
        for p in ('uniform_static','uniform_active','robust50'):
            for ci,c in enumerate(a.COSTS):tables[rep,p,ci]=r.solve(rows,c,*rel.SPEC[p])
    return tables

def execute(read,rep,policy,ci,table):
    stage='initial';qs=[];reads=[];trace=[]
    def reveal(j):reads.append(j);return token(read(j),rep)
    if policy in ('always_failure','reject_all'):
        # No query evidence needed. Common prebag cost still standardized in evaluator.
        return dict(action=0 if policy=='always_failure' else 2,queries=[],reads=[],trace=[],spent=0.)
    h=[reveal(2)];forced={'fixed_bag':['bag'],'fixed_shop':['shop'],'fixed_both':['bag','shop']}.get(policy,[])
    while True:
        e=table[stage].get(tuple(h));act=forced[len(qs)] if len(qs)<len(forced) else e['action'] if e else 'reject'
        trace.append(dict(stage=stage,history=h[:],action=act,known=e is not None))
        if act in r.STOP:break
        a.req(act in ('bag','shop') and (stage=='initial' or stage=='bag' and act=='shop'),'invalid query path')
        qs.append(act);stage='bag' if act=='bag' else 'both' if len(qs)==2 else 'shop';h.append(reveal(3 if act=='bag' else 4))
    return dict(action=r.STOP[act],queries=qs,reads=reads,trace=trace,spent=sum(a.COSTS[ci][q=='shop'] for q in qs))
