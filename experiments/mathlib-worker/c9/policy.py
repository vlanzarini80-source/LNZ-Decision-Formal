"""C9 frozen compositional search. No theorem identifiers or expected proofs."""
import re
from selector import select
# Finite repertoire of bounded compositions. Shared by matched controls.
POOL=(
 'intros; omega', 'intros; ring', 'tauto', 'simp', 'aesop',
 'intros; linarith', 'intros; positivity', 'intros; norm_num',
 'intros; constructor <;> first | omega | linarith | ring | simp_all | assumption',
 'intros; simp_all <;> first | omega | linarith | ring | positivity | assumption',
 'intros; constructor <;> intro <;> simp_all <;> first | omega | linarith | ring | assumption',
 'intros; first | (apply le_antisymm <;> omega) | (apply le_antisymm <;> linarith)',
 'intros; first | (ext <;> simp_all) | (ext <;> ring)',
 'intros; nlinarith',
 'intros; first | (induction n <;> simp_all <;> omega) | (induction n <;> simp_all <;> ring)',
)
MODES=('F0','F3','F4','F4_NO_DIAG','FIXED_POOL','F3_PLUS_POOL')
BUDGET=3
HEARTBEATS=100000
# Freeze global fixed order. No per-problem expected result.
FIXED=(9,8,4,0,1,2,3,5,6,7,10,11,12,13,14)
def rank(statement,diagnostic=''):
    # The last reported Lean goals can override lexical priors, but never execute diagnostic text.
    goals='\n'.join(x.strip()[1:].strip() for x in diagnostic.splitlines() if x.strip().startswith('⊢'))
    g=goals or statement
    if '↔' in g: head=(10,8,9,2,4)
    elif '∧' in g: head=(8,9,10,2,4)
    elif any(x in g for x in ('∀','∃')) and ('Set' in g or '∈' in g): head=(12,9,4,8)
    elif any(x in g for x in ('≤','≥',' < ',' > ')):
        head=(9,13,5,0,8) if any(x in g for x in (' ^ ',' * ')) else (9,0,5,11,8)
    elif any(x in g for x in ('List','Finset','Set','Array','∈')): head=(12,9,3,4,8)
    elif any(x in g for x in (' * ',' ^ ',' - ')): head=(9,1,13,8,5)
    elif 'Prop' in g or '→' in g or '∨' in g: head=(10,8,2,4,9)
    else: head=(9,8,3,0,4)
    if diagnostic and ('unsolved goals' in diagnostic.lower() or 'tactic' in diagnostic.lower()):
        if '∧' in goals or '↔' in goals: head=(8,10)+head
        elif '≤' in goals or ' < ' in goals: head=(5,0,13)+head
        elif '=' in goals: head=(1,9,12)+head
    return tuple(dict.fromkeys(head+FIXED))
def choose(statement,mode,previous,diagnostic):
    if len(previous)>=BUDGET: raise ValueError('budget')
    if mode in ('F0','F3'): return select(statement,mode,previous,diagnostic)
    if mode=='FIXED_POOL': order=FIXED
    elif mode=='F4_NO_DIAG': order=rank(statement)
    elif mode=='F4': order=rank(statement,diagnostic)
    elif mode=='F3_PLUS_POOL':
        # Same pool, C8 lexical prior projected onto available compositions.
        t=select(statement,'F3',[],'')
        first={'tauto':2,'intros; omega':0,'simp':3,'intros; ring':1}.get(t,4)
        order=(first,)+FIXED
    else: raise ValueError(mode)
    return next(POOL[i] for i in order if POOL[i] not in previous)
