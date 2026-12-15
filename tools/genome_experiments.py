#!/usr/bin/env python3
"""Genome-inspired ideas for Pith, tested honestly. Pure stdlib. Run: python3 genome_experiments.py
G1 codon dictionary (shared 'genetic code' learned from other programs, leave-one-function-out)
G2 repair (DNA-repair style single-bit error detection and correction on the PTH1 binary)
G3 unfolding (compact source forms that expand deterministically: for/while sugar)
"""
import os, sys, math, zlib, re, collections, random
V1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'v1')
sys.path.insert(0, V1)
from pith1 import *

srcs = {'core': V1 + '/examples/core.pith', 'caps': V1 + '/examples/caps.pith', 'bench': V1 + '/examples/bench_sugar.pith'}
mods = {k: parse(open(p).read()) for k, p in srcs.items()}
bodies = [(f"{k}.{f.name}", body_bytes(f)) for k, m in mods.items() for f in m.funcs]
raw_total = sum(len(b) for _, b in bodies)
print(f"corpus: {len(bodies)} functions, {raw_total} body bytes\n")

# ---------------- G1: codon dictionary
def deflate(b):
    c = zlib.compressobj(9, zlib.DEFLATED, -15); return len(c.compress(b) + c.flush())

def learn_bpe(train, nmerges):
    seqs = [list(b) for b in train]; merges = []; nxt = 256
    for _ in range(nmerges):
        cnt = collections.Counter()
        for s in seqs:
            for a, b in zip(s, s[1:]): cnt[(a, b)] += 1
        if not cnt or cnt.most_common(1)[0][1] < 2: break
        (a, b), _ = cnt.most_common(1)[0]
        merges.append(((a, b), nxt))
        for i, s in enumerate(seqs):
            out, j = [], 0
            while j < len(s):
                if j + 1 < len(s) and s[j] == a and s[j + 1] == b: out.append(nxt); j += 2
                else: out.append(s[j]); j += 1
            seqs[i] = out
        nxt += 1
    return merges

def apply_bpe(b, merges):
    s = list(b)
    for (a, c), nid in merges:
        out, j = [], 0
        while j < len(s):
            if j + 1 < len(s) and s[j] == a and s[j + 1] == c: out.append(nid); j += 2
            else: out.append(s[j]); j += 1
        s = out
    return s

def cost_order0(train_syms, test_syms, alphabet):
    cnt = collections.Counter(train_syms); tot = len(train_syms) + alphabet
    return sum(-math.log2((cnt[x] + 1) / tot) for x in test_syms) / 8

def cost_order1(train_pairs, test_syms, alphabet):
    c1 = collections.Counter(train_pairs); c0 = collections.Counter(a for a, _ in train_pairs)
    bits, prev = 0, -1
    for x in test_syms:
        bits += -math.log2((c1[(prev, x)] + 1) / (c0[prev] + alphabet)); prev = x
    return bits / 8

res = collections.defaultdict(float)
for i, (name, b) in enumerate(bodies):
    train = [x for j, (_, x) in enumerate(bodies) if j != i]
    res['raw'] += len(b)
    res['deflate per function'] += deflate(b)
    syms = [y for x in train for y in x]
    res['static order-0 (byte)'] += cost_order0(syms, list(b), 256)
    pairs = [(-1, train[0][0])] + [(p, q) for x in train for p, q in zip((-1,) + tuple(x), x)]
    res['static order-1 (byte|prev)'] += cost_order1(pairs, list(b), 256)
    for nm in (32, 128):
        mg = learn_bpe(train, nm)
        ts = [y for x in train for y in apply_bpe(x, mg)]
        res[f'codons: {nm} merges + order-0'] += cost_order0(ts, apply_bpe(b, mg), 256 + len(mg))
print("G1  codon dictionary (shared table, leave-one-function-out; table itself is free because the loader ships it)")
for k, v in res.items():
    print(f"    {k:32s} {v:8.0f} B  ({100 * v / raw_total:5.1f}% of raw)")
print(f"    whole-corpus deflate (one stream)  {deflate(b''.join(b for _, b in bodies)):8d} B   (needs the decompressor + all functions together)")

# ---------------- G2: repair
def crc16(data, crc=0):
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc

def flips(blob):
    for i in range(len(blob)):
        for b in range(8):
            x = bytearray(blob); x[i] ^= 1 << b; yield i, bytes(x)

def outcome(blob):
    try:
        verify(decode(blob)); return 'accepted'
    except PError: return 'rejected'
    except Exception: return 'rejected'

blob = encode(mods['core'])
cnt = collections.Counter(outcome(x) for _, x in flips(blob))
n = sum(cnt.values())
print(f"\nG2  repair: every single-bit flip of the {len(blob)} B core module ({n} flips)")
print(f"    no protection: {cnt['rejected']} rejected by decode+verify ({100*cnt['rejected']/n:.1f}%), "
      f"{cnt['accepted']} ({100*cnt['accepted']/n:.1f}%) silently accepted as a different valid program")
# CRC16 appended; syndromes of every single-bit error give 1-bit correction
framed = blob + crc16(blob).to_bytes(2, 'big')
synd = {}
for i in range(len(framed)):
    for b in range(8):
        x = bytearray(framed); x[i] ^= 1 << b
        synd[crc16(bytes(x[:-2])) ^ int.from_bytes(x[-2:], 'big')] = (i, b)
detected = corrected = 0
for i, x in flips(framed):
    s = crc16(x[:-2]) ^ int.from_bytes(x[-2:], 'big')
    if s: detected += 1
    if s in synd:
        j, b = synd[s]; y = bytearray(x); y[j] ^= 1 << b
        corrected += (bytes(y) == framed)
tot = len(framed) * 8
print(f"    + CRC16 (2 B, {100*2/len(blob):.2f}% size): detected {detected}/{tot}, corrected back to the original {corrected}/{tot}")
print("    note: this is ordinary ECC. It fixes bit rot, it is not security (an attacker recomputes it; sign or hash for integrity).")

# ---------------- G3: unfolding
tok = lambda s: len(re.findall(r"[A-Za-z_][A-Za-z_0-9.]*|0x[0-9a-fA-F]+|\d+|[^\sA-Za-z_0-9]", s))
plain_p = os.path.join(V1, 'examples', 'bench_plain.pith')
plain = open(plain_p).read(); sugar = open(srcs['bench']).read()
same = all(a.body == b.body for a, b in zip(parse(plain).funcs, parse(sugar).funcs))
print(f"\nG3  unfolding: for/while sugar expands to plain loop/if/break (identical IR: {same})")
print(f"    benchmark kernels, plain {tok(plain)} tokens / {len(plain.splitlines())} lines  ->  sugar {tok(sugar)} tokens / {len(sugar.splitlines())} lines  "
      f"({100*(1-tok(sugar)/tok(plain)):.0f}% fewer tokens)")
print("    binary and native code are byte-identical, so the saving is purely in what the AI writes and reads.")
