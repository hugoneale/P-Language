"""pmo: oP (Motion P-Type), the animation sister. Turns motion declarations into core P calls on lib/op.p.

  slot NAME [COUNT]                        name an animated value (tracks create slots on first use)
  spring NAME stiffness K damping C        a spring preset (mass 1)
  motion NAME ease KIND MS                 an ease preset: motion smooth ease inout_cubic 320
  anim NAME [PARAM ...]                    a choreography; compiles to fn anim_NAME now PARAM ...
    track NAME[N] [from A] to B  spring S | ease KIND MS | motion M   [after MS] [stagger MS]
  endanim
  play NAME NOW [ARG ...]                  start a choreography at time NOW
  x = value NAME[i]                        the current value, rounded, as a plain integer
  x = moving [NAME]                        1 while that slot (or anything at all) is still moving
  tick NOW | set NAME V | stop NAME        advance the clock; jump a slot; freeze a slot

A track with no `from` starts where the slot is now, so an animation that is interrupted turns round
smoothly (a spring keeps its velocity). `stagger` offsets each slot of an array by that many ms.
Every name, ease and range is checked here, at compile time; the output is plain core P that the verifier sees.
"""
import re
from pcore import PError

EASE_FAMILIES = {'linear': 0, 'quad': 1, 'cubic': 2, 'quint': 3, 'sine': 4, 'expo': 5, 'back': 6}
EASE_VARIANTS = {'in': 0, 'out': 1, 'inout': 2}
EASE_SPECIAL = {'elastic': 28, 'bounce': 29, 'smooth': 30, 'linear': 0}
MAX_SLOTS = 128
IDENT = re.compile(r'^[A-Za-z_]\w*$')
NUM = re.compile(r'^-?(0x[0-9a-fA-F]+|\d+)$')
SLOTREF = re.compile(r'^([A-Za-z_]\w*)(?:\[(.+)\])?$')


def ease_names():
    n = sorted(EASE_SPECIAL)
    for f in EASE_FAMILIES:
        if f != 'linear':
            for v in EASE_VARIANTS: n.append(f'{v}_{f}')
    return n


def ease_id(name, n):
    if name in EASE_SPECIAL: return EASE_SPECIAL[name]
    m = re.match(r'^(in|out|inout)_(\w+)$', name)
    if m and m.group(2) in EASE_FAMILIES and m.group(2) != 'linear':
        return EASE_FAMILIES[m.group(2)] * 4 + EASE_VARIANTS[m.group(1)]
    raise PError(f"line {n}: unknown ease '{name}' (have: {', '.join(ease_names())})")


class State:
    def __init__(self):
        self.slots = {}      # name -> (first id, count)
        self.springs = {}    # name -> (k, c)
        self.motions = {}    # name -> (ease id, ms)
        self.next = 0
        self.uid = 0
        self.runtime = False

    def alloc(self, name, count, n):
        if name in self.slots:
            if self.slots[name][1] != count and count != 1:
                raise PError(f"line {n}: slot {name} was declared with {self.slots[name][1]} entries, not {count}")
            return self.slots[name]
        if count < 1: raise PError(f"line {n}: slot {name}[{count}]: a slot array needs at least one entry")
        if self.next + count > MAX_SLOTS:
            raise PError(f"line {n}: out of animation slots ({MAX_SLOTS} in lib/op.p); {name} needs {count} and {MAX_SLOTS - self.next} are left")
        self.slots[name] = (self.next, count); self.next += count
        return self.slots[name]


STATE = State()


def reset():
    global STATE
    STATE = State()


def _int(x, what, n, lo=None, hi=None):
    if not NUM.match(x): raise PError(f"line {n}: {what} must be a whole number, not '{x}'")
    v = int(x, 0)
    if (lo is not None and v < lo) or (hi is not None and v > hi): raise PError(f"line {n}: {what} {v} is outside {lo}..{hi}")
    return v


def _val(x, n):
    """an operand: a whole number or a variable/constant name"""
    if NUM.match(x) or IDENT.match(x) or re.match(r'^[A-Za-z_][\w.]*$', x): return x
    raise PError(f"line {n}: '{x}' is not a number or a name")


def _slotbase(ref, n):
    m = SLOTREF.match(ref)
    if not m: raise PError(f"line {n}: bad slot name '{ref}'")
    return m.group(1), m.group(2)


def declare(t, n, out):
    """slot / spring / motion declarations -> consts"""
    k = t[0]
    S = STATE
    if k == 'slot':
        m = re.match(r'^([A-Za-z_]\w*)(?:\[(\d+)\])?$', t[1]) if len(t) >= 2 else None
        if not m: raise PError(f"line {n}: slot NAME  |  slot NAME[COUNT]")
        cnt = int(m.group(2)) if m.group(2) else (_int(t[2], 'slot count', n, 1, MAX_SLOTS) if len(t) > 2 else 1)
        base, c = S.alloc(m.group(1), cnt, n)
        out.append(f'const mo.{m.group(1)} {base}'); out.append(f'const mo.{m.group(1)}.n {c}')
    elif k == 'spring':
        if len(t) != 6 or t[2] != 'stiffness' or t[4] != 'damping': raise PError(f"line {n}: spring NAME stiffness K damping C")
        kk, cc = _int(t[3], 'stiffness', n, 1, 20000), _int(t[5], 'damping', n, 0, 2000)
        S.springs[t[1]] = (kk, cc)
        out.append(f'const mo.spring.{t[1]}.k {kk}'); out.append(f'const mo.spring.{t[1]}.c {cc}')
    elif k == 'motion':
        if len(t) != 5 or t[2] != 'ease': raise PError(f"line {n}: motion NAME ease KIND MS")
        S.motions[t[1]] = (ease_id(t[3], n), _int(t[4], 'duration', n, 1, 60000))
        out.append(f'const mo.motion.{t[1]}.ease {S.motions[t[1]][0]}'); out.append(f'const mo.motion.{t[1]}.ms {S.motions[t[1]][1]}')


def track(t, n, out):
    """one track line inside an anim -> core lines"""
    S = STATE
    if len(t) < 5 or t[0] != 'track': raise PError(f"line {n}: track NAME [from A] to B  spring S | ease KIND MS | motion M  [after MS] [stagger MS]")
    m = re.match(r'^([A-Za-z_]\w*)(?:\[(\d+|[A-Za-z_]\w*)\])?$', t[1])
    if not m: raise PError(f"line {n}: track NAME  |  track NAME[COUNT]  |  track NAME[var]  (a literal count animates every entry, a name picks one)")
    name, elem = m.group(1), None
    if m.group(2) and not m.group(2).isdigit():
        if name not in S.slots: raise PError(f"line {n}: track {t[1]}: declare the array first with 'slot {name}[N]'")
        elem = m.group(2); count = 1
    else:
        count = int(m.group(2) or 1)
    base, cnt = S.alloc(name, count, n)
    if elem is None and count == 1 and cnt > 1: count = cnt
    r = t[2:]
    frm = None
    if r[0] == 'from':
        frm = _val(r[1], n); r = r[2:]
    if not r or r[0] != 'to' or len(r) < 3: raise PError(f"line {n}: track {t[1]}: expected 'to VALUE' then spring / ease / motion")
    to = _val(r[1], n); r = r[2:]
    kind = r[0]; after, stag = '0', 0
    if kind == 'spring':
        if len(r) < 2 or r[1] not in S.springs: raise PError(f"line {n}: unknown spring '{r[1] if len(r) > 1 else ''}' (have: {', '.join(S.springs) or 'none; declare one with: spring NAME stiffness K damping C'})")
        sp = r[1]; r = r[2:]
    elif kind == 'ease':
        if len(r) < 3: raise PError(f"line {n}: ease KIND MS")
        eid = ease_id(r[1], n)
        dur = _val(r[2], n)
        if NUM.match(dur): _int(dur, 'duration', n, 1, 60000)
        r = r[3:]
    elif kind == 'motion':
        if len(r) < 2 or r[1] not in S.motions: raise PError(f"line {n}: unknown motion '{r[1] if len(r) > 1 else ''}' (have: {', '.join(S.motions) or 'none; declare one with: motion NAME ease KIND MS'})")
        eid, dur = S.motions[r[1]]; r = r[2:]
    else:
        raise PError(f"line {n}: track {t[1]}: expected 'spring', 'ease' or 'motion', not '{kind}'")
    while r:
        if r[0] == 'after' and len(r) >= 2: after = _val(r[1], n); r = r[2:]
        elif r[0] == 'stagger' and len(r) >= 2: stag = _int(r[1], 'stagger', n, 0, 10000); r = r[2:]
        else: raise PError(f"line {n}: unexpected '{r[0]}' (after MS | stagger MS)")
    if stag and count == 1: raise PError(f"line {n}: stagger needs a slot array: track {name}[N] ...")
    S.uid += 1; u = f'_o{S.uid}'
    sid = f'mo.{name}'
    out.append(f'const mo.{name} {base}')
    out.append(f'{u}t = shl {to} 16')
    if count > 1:
        out += [f'for {u}i 0 {count}', f'  {u}s = add {sid} {u}i', f'  {u}d = mul {u}i {stag}', f'  {u}d = add {u}d {after}']
        ind = '  '
    else:
        out += [f'{u}s = add {sid} {elem}' if elem else f'{u}s = {sid}', f'{u}d = {after}']; ind = ''
    if frm is not None: out += [f'{ind}{u}f = shl {frm} 16', f'{ind}call mo_set_raw {u}s {u}f']
    if kind == 'spring':
        k, c = S.springs[sp]; out.append(f'{ind}call mo_spring {u}s {u}t {k} {c} now {u}d')
    else:
        out.append(f'{ind}call mo_tween {u}s {u}t {dur} {eid} now {u}d')
    if count > 1: out.append('end')


def anim_block(name, params, body, n0, out):
    """body: list of (lineno, tokens). Emits fn anim_NAME now params ... endfn"""
    if 'now' in params: raise PError(f"line {n0}: anim {name}: 'now' is always the first parameter; do not list it")
    if len(params) > 5: raise PError(f"line {n0}: anim {name}: at most 5 parameters besides the time")
    head = f'fn anim_{name} now:i64 ' + ' '.join(f'{p}:i64' for p in params)
    tmp = []
    got = 0
    for n, t in body:
        if t[0] == 'track': track(t, n, tmp); got += 1
        elif t[0] in ('slot', 'spring', 'motion'): declare(t, n, out)
        else: raise PError(f"line {n}: in an anim only 'track' lines are allowed, not '{t[0]}'")
    if not got: raise PError(f"line {n0}: anim {name} has no track")
    for l in tmp:                      # consts cannot sit inside a function body: hoist them above it
        if l.startswith('const '): out.append(l)
    out.append(head)
    for l in tmp:
        if not l.startswith('const '): out.append(l)
    out.append('endfn')


def statement(t, n, out):
    """play / value / moving / tick / set / stop. Returns True if handled."""
    S = STATE
    k = t[0]
    if k == 'play':
        if len(t) < 3: raise PError(f"line {n}: play NAME NOW [ARG ...]")
        out.append('call anim_' + t[1] + ' ' + ' '.join(_val(x, n) for x in t[2:])); return True
    if k == 'tick':
        if len(t) != 2: raise PError(f"line {n}: tick NOW")
        out.append(f'call mo_tick {_val(t[1], n)}'); return True
    if k in ('set', 'stop') and len(t) >= 2 and (SLOTREF.match(t[1]) and t[1].split('[')[0] in S.slots):
        nm, ix = _slotbase(t[1], n)
        S.uid += 1; u = f'_o{S.uid}'
        out.append(f'{u}s = ' + (f'add mo.{nm} {_val(ix, n)}' if ix else f'mo.{nm}'))
        if k == 'set':
            if len(t) != 3: raise PError(f"line {n}: set NAME VALUE")
            out.append(f'call mo_set {u}s {_val(t[2], n)}')
        else: out.append(f'call mo_stop {u}s')
        return True
    if len(t) >= 3 and t[1] == '=' and t[2] in ('value', 'moving'):
        if t[2] == 'moving' and len(t) == 3: out.append(f'{t[0]} = call mo_any'); return True
        if len(t) != 4: raise PError(f"line {n}: x = {t[2]} NAME")
        nm, ix = _slotbase(t[3], n)
        if nm not in S.slots: raise PError(f"line {n}: no slot named '{nm}' (known: {', '.join(S.slots) or 'none'}); declare it with 'slot {nm}' or a track")
        S.uid += 1; u = f'_o{S.uid}'
        out.append(f'{u}s = ' + (f'add mo.{nm} {_val(ix, n)}' if ix else f'mo.{nm}'))
        out.append(f'{t[0]} = call mo_{"px" if t[2] == "value" else "busy"} {u}s'); return True
    return False
