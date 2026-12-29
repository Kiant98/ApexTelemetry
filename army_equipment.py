"""Equipment coverage, capped separately for each required archetype."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import math
import hashlib
import re
import struct

from design_data import LEX,unit_keys


def coverage(issued,required):
    if not required:return None
    credited=total=0
    for key,n in required.items():
        if not isinstance(n,(int,float)) or not math.isfinite(n) or n<0:return None
        if not n:continue
        count=issued.get(key,0)
        if not isinstance(count,(int,float)) or not math.isfinite(count) or count<0:return None
        credited+=min(count,n)
        total+=n
    return (round(credited,6),total) if total else None


def probe_coverage(shot,keys):
    if any(shot.get(k+'_USED') and k+'_NEED' not in shot for k in keys):return None
    required={k:shot[k+'_NEED'] for k in keys if k+'_NEED' in shot}
    issued={k:shot.get(k+'_USED') for k in required}
    return coverage(issued,required)


def parse_needs(text):
    stack=[];prev=last=''
    for m in LEX.finditer(text):
        token=m[0]
        if token.startswith('#'):continue
        key=prev if last=='=' else ''
        if token=='{':
            stack.append(key)
            if len(stack)==3 and key=='need':needs=Counter()
        elif token=='}' and stack:
            if len(stack)==3 and stack[2]=='need':
                yield stack[1],needs
            stack.pop()
        elif len(stack)==3 and stack[2]=='need' and key and needs is not None:
            if token.isdigit():needs[key]+=int(token)
            else:needs=None
        prev,last=last,token


@lru_cache(maxsize=4)
def _requirements(files):
    result={}
    for file,_,_ in files:
        result.update(parse_needs(file.read_text(encoding='utf-8-sig',errors='replace')))
    return result


def unit_files(game):
    if not game:return ()
    try:
        files=sorted((Path(game)/'common/units').glob('*.txt'))
        return tuple((p,s.st_mtime_ns,s.st_size) for p in files for s in [p.stat()])
    except OSError:return ()


def definition_key(game):
    return hashlib.sha256(repr(unit_files(game)).encode()).hexdigest()[:20]


def requirements(game):
    try:return _requirements(unit_files(game))
    except OSError:return {}


def template_need(template,unit_needs):
    from dossier import get
    counts=Counter()
    # Combat battalions, support companies and 1.20 regimental support slots.
    for slot in (0x2fa3,0x2f9c,0x41e7):
        for key in unit_keys(get(template,slot)):
            if not unit_needs.get(key):return None
            counts.update(unit_needs[key])
    return counts or None


def division_coverage(quantities,models,need):
    if not need:return None
    issued=Counter()
    for mid,n in quantities.items():
        code=models.get(mid)
        if not code or n<0:return None
        # Combine different generations before capping. Do not mix tank roles.
        kind=code if code in need else re.sub(r'_\d+$','',code)
        # A recently converted division can still carry gear outside the template.
        if kind in need:issued[kind]+=n
    return coverage(issued,need)


def save_index(b,stop,game):
    """Read the two shared lookup tables once, outside the country loop."""
    from dossier import read,obj,many,val
    needs=requirements(game)
    if not needs:return None
    try:
        i=b.find(obj(0x2f5a),0,stop)
        if i<0:return None
        equipment,end=read(b,i+4)
        i=b.find(obj(0x3439),end,stop)
        if i<0:return None
        templates,_=read(b,i+4)
        codes={val(v,11,11):k for k,v in equipment if k and isinstance(v,list)}
        targets={str(val(v,11,11)):template_need(v,needs) for v in many(templates,0x2f50)}
        return (codes,targets) if codes and targets else None
    except (IndexError,RecursionError,struct.error,ValueError):return None


def saved_division(part,template,index):
    from dossier import obj,read,quantities
    if not index:return None
    codes,targets=index
    try:
        end=part.find(obj(0x36fa))
        if end<0:return None
        i=part.find(obj(0x2f4e),0,end)
        if i<0:return None
        equipment,_=read(part,i+4)
        return division_coverage(quantities(equipment),codes,targets.get(template))
    except (IndexError,RecursionError,struct.error,ValueError):return None
