#!/usr/bin/env python3
"""aP-LM and aP-RX: the P-Type integer runtime against the numpy float reference, on a random tiny Qwen2-shaped model.
Checks tokenizer ids, the chat template, greedy generation, and the Reflex model's integer forward against its float forward."""
import os, subprocess, sys, json, struct, tempfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R + '/tools/aplm')
import lm_ref, mkmodel
PC = R + '/bootstrap/pc-x86_64'
t = tempfile.mkdtemp(); nem = t + '/tiny.nem'
mkmodel.tiny(nem)
sz = (os.path.getsize(nem) + 4095) // 4096 * 4096
src = f"static MODEL {sz}\n" + open(R + '/lib/lm.p').read() + open(R + '/examples/lm/lm_main.p').read()
exe = t + '/lm'; open(exe, 'wb').write(subprocess.run([PC], input=src.encode(), capture_output=True, check=True).stdout); os.chmod(exe, 0o755)
def run(n, mode, text): return subprocess.run([exe], input=open(nem, 'rb').read() + f"{n} {mode}\n{text}".encode(), capture_output=True, check=True).stdout.decode().split('\n')
m = lm_ref.Model(nem); fails = 0
for text in ("hello there, the world", "The quick brown fox, it's 42 times!\n\nNew line  here."):
    ids = m.encode(text); got = [int(x) for x in run(0, 0, text)[0].split()]
    ok = ids == got; fails += not ok; print('tokenizer', 'ok' if ok else f'FAIL {ids} {got}')
ids = m.chat_ids('hello', system='hello'); got = [int(x) for x in run(0, 2, 'hello')[0].split()]
ok = ids == got; fails += not ok; print('chat template', 'ok' if ok else f'FAIL {ids} {got}')
ids = m.encode("hello there, the world"); ref = []
for _ in range(6): ref.append(int(m.run(ids + ref).argmax()))
out = run(6, 1, "hello there, the world"); gen = [int(x) for x in out[1:] if x.strip()][:6]
ok = gen == ref; fails += not ok; print('generation', 'ok' if ok else f'FAIL {ref} {gen}')
# Reflex: train, compile, compare
sub = subprocess.run([sys.executable, R + '/tools/aplm/reflex_train.py', t + '/rx'], capture_output=True, text=True, check=True); print(sub.stdout.strip())
rxsrc = open(t + '/rx/reflex_weights.p').read() + open(R + '/lib/rx.p').read() + open(R + '/examples/lm/rx_main.p').read()
rx = t + '/rx_run'; open(rx, 'wb').write(subprocess.run([PC], input=rxsrc.encode(), capture_output=True, check=True).stdout); os.chmod(rx, 0o755)
tests = json.load(open(t + '/rx/reflex_tests.json')); buf = b''.join(struct.pack('<q', v) for tt in tests for v in tt['x'])
lines = subprocess.run([rx], input=buf, capture_output=True, check=True).stdout.decode().strip().split('\n')
for i, tt in enumerate(tests):
    lg = [int(v) for v in lines[8 * i + 7].split()[6:9]]; err = max(abs(a - b) for a, b in zip(lg, tt['logits']))
    ok = err < 600; fails += not ok; print('reflex window', i, 'ok' if ok else 'FAIL', 'max logit error (Q16)', err)
print('FAIL' if fails else 'PASS', 'aP-LM / aP-RX'); sys.exit(1 if fails else 0)
