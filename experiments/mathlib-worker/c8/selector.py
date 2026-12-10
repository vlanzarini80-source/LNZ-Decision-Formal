"""Frozen C8 selector: deterministic, no network, no expected proofs."""
import re
BASE=('rfl','simp','omega','ring','norm_num','linarith','aesop','tauto')

def select(statement, mode, previous=(), diagnostic=''):
    if mode=='F0' or mode=='F2': ranked=BASE
    elif mode=='F1':
        goal=next((x.strip() for x in reversed(diagnostic.splitlines()) if x.strip().startswith('⊢')), '')
        single=bool(re.fullmatch(r'⊢ ∀ \([^\s():]+\s*:\s*[^()]+\),\s*[^∀→↔]+ = [^∀→↔]+',goal))
        ranked=('intro; rfl',)+BASE if len(previous)==1 and single and re.search('Expected the goal to be a binary relation',diagnostic,re.I) else BASE
    elif mode=='F3':
        # Structural features only. No theorem names, problem IDs or expected outputs.
        goal=statement
        if 'Prop' in goal or '↔' in goal or '∧' in goal or '∨' in goal:
            ranked=('tauto','aesop','simp')
        elif any(t in goal for t in ('≤','≥',' < ',' > ')):
            ranked=('intros; omega','intros; linarith','intros; positivity')
        elif any(t in goal for t in ('List','Finset','Set','Array','Option')):
            ranked=('simp','intros; simp','aesop')
        elif any(t in goal for t in (' * ',' ^ ',' - ')):
            ranked=('intros; ring','simp','intros; omega')
        else:
            ranked=('simp','intros; rfl','intros; omega')
        # Use the actual diagnostic only to reorder untried candidates, never to inject code.
        if 'omega could not prove' in diagnostic.lower():
            ranked=tuple(t for t in ranked if 'omega' not in t)+tuple(t for t in ranked if 'omega' in t)
    else: raise ValueError('mode')
    if len(previous)>=3: raise ValueError('budget exhausted')
    return next(t for t in ranked if t not in previous)
