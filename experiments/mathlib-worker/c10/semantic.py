"""C10 development policy. Only elaborated state features; no problem IDs."""
POOL=('rfl','simp','omega','ring','norm_num','linarith','nlinarith','aesop','tauto','positivity','simp_all','constructor')
def rank(state):
    heads=set(state['heads']); target=state['target']; hyps=set(state['hypHeads'])
    arithmetic=bool(heads & {'Nat','Int','Real','Rat','HAdd.hAdd','HMul.hMul','HPow.hPow','HSub.hSub','LE.le','LT.lt'})
    if target in ('And','Iff'): first=['constructor','tauto','aesop']
    elif target in ('Or','Exists'): first=['aesop','tauto','simp']
    elif arithmetic:
        if heads & {'Real','Rat'}: first=['linarith','nlinarith','ring','norm_num'] if hyps else ['norm_num','ring','linarith']
        else: first=['omega','norm_num','simp']
    else: first=['rfl','simp','aesop']
    return tuple(dict.fromkeys(first+list(POOL)))
def choose(state, tried, mode='semantic'):
    order=rank(state) if mode=='semantic' else POOL
    return next(t for t in order if t not in tried)
def outcome(response):
    msgs=response.get('messages',[])
    if any(m['severity']=='error' for m in msgs):return 'error'
    if response.get('sorries'):return 'sorry'
    if type(response.get('env')) is not int:return 'no_env'
    if any(m['severity']=='warning' for m in msgs):return 'warning_only'
    return 'strict_candidate'
