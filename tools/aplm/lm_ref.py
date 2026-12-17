#!/usr/bin/env python3
"""Float reference for NEM1 models (numpy). The P-Type runtime (P-Language lib/lm.p) is checked against this.
usage: lm_ref.py model.nem "text" [ntokens] [--chat]   -> prints token ids, then greedy tokens and the generated text"""
import sys, struct, numpy as np
sys.path.insert(0, __import__('os').path.dirname(__file__))
from mkmodel import H, HI, dq4, dq8

WN = ['wq', 'wk', 'wv', 'wo', 'wgate', 'wup', 'wdown']


class Model:
    def __init__(s, path):
        import mmap; s.fh = open(path, 'rb'); s.d = mmap.mmap(s.fh.fileno(), 0, access=mmap.ACCESS_READ); h = struct.unpack('<64I', s.d[:256]); s.h = {n: h[i] for i, n in enumerate(H)}
        assert s.h['magic'] == 0x314d454e
        g = s.h; s.V, s.dim, s.ffn, s.nh, s.nkv, s.hd = g['vocab'], g['dim'], g['ffn'], g['n_head'], g['n_kv'], g['hd']
        u32 = lambda o, n: np.frombuffer(s.d, np.uint32, n, o)
        s.tokoff = u32(g['o_tokoff'], s.V + 1); s.tokb = s.d[g['o_tokbytes']:g['o_tokbytes'] + int(s.tokoff[-1])]
        s.merges = np.frombuffer(s.d, np.uint32, g['n_merges_pow2'] * 4, g['o_merges']).reshape(-1, 4)
        s.bytemap = u32(g['o_bytemap'], 256)
        s.rope = np.frombuffer(s.d, np.int16, g['ctx'] * (s.hd // 2) * 2, g['o_rope']).reshape(g['ctx'], s.hd // 2, 2).astype(np.float64) / 32767.0
        s.nbv = s.V * s.dim // 32
        s.fnorm = np.frombuffer(s.d, np.int32, s.dim, g['o_fnorm']).astype(np.float64) / 65536
        s.eps = g['eps'] / 2 ** 24; s.L = []
        shp = {'wq': (s.nh * s.hd, s.dim), 'wk': (s.nkv * s.hd, s.dim), 'wv': (s.nkv * s.hd, s.dim), 'wo': (s.dim, s.nh * s.hd),
               'wgate': (s.ffn, s.dim), 'wup': (s.ffn, s.dim), 'wdown': (s.dim, s.ffn)}
        names = ['attn_norm', 'wq', 'bq', 'wk', 'bk', 'wv', 'bv', 'wo', 'ffn_norm', 'wgate', 'wup', 'wdown']
        s.shp = shp; s.names = names
        for i in range(g['n_layer']): s.L.append(i)

    def emb_rows(s, a, b):
        g = s.h; nb = s.dim // 32; o = g['o_embed']; mo = o + s.V * s.dim
        q = np.frombuffer(s.d, np.int8, (b - a) * s.dim, o + a * s.dim).reshape(b - a, nb, 32).astype(np.float32)
        m = np.frombuffer(s.d, np.int16, (b - a) * nb, mo + a * nb * 2).reshape(b - a, nb).astype(np.float32)
        return (q * m[..., None] / np.float32(2.0 ** g['emb_sw'])).reshape(b - a, s.dim)

    def head(s, x):
        return np.concatenate([s.emb_rows(a, min(s.V, a + 4096)) @ x.astype(np.float32) for a in range(0, s.V, 4096)])

    def getL(s, i):
        g = s.h; shp = s.shp; names = s.names
        if True:
            b = g['o_layers'] + i * g['lstride']; sub = struct.unpack('<32I', s.d[b:b + 128]); L = {}
            for j, n in enumerate(names):
                o = b + sub[j]
                if n in ('attn_norm', 'ffn_norm'): L[n] = np.frombuffer(s.d, np.int32, s.dim, o).astype(np.float64) / 65536
                elif n[0] == 'b': L[n] = np.frombuffer(s.d, np.int32, shp['w' + n[1]][0], o).astype(np.float64) / 2 ** 20
                else:
                    r, c = shp[n]; L[n] = dq4(s.d[o:o + r * c // 32 * 18], r, c, sub[16 + WN.index(n)])
            return L

    # ---- tokenizer: byte-level BPE with the Qwen2 pre-split (ASCII approximation, shared with the P-Type code)
    def pretok(s, b):
        out = []; i = 0; n = len(b)
        isl = lambda c: (65 <= c <= 90) or (97 <= c <= 122) or c >= 128
        isd = lambda c: 48 <= c <= 57
        iss = lambda c: c in (32, 9, 10, 11, 12, 13)
        while i < n:
            c = b[i]
            if c == 39 and i + 1 < n:
                j = i
                for suf in (b"s", b"t", b"re", b"ve", b"m", b"ll", b"d"):
                    if b[i + 1:i + 1 + len(suf)].lower() == suf: j = i + 1 + len(suf); break
                if j > i: out.append(b[i:j]); i = j; continue
            k = i
            if not isl(c) and not isd(c) and c not in (10, 13) and k + 1 < n and isl(b[k + 1]): k += 1
            if isl(b[k]):
                while k < n and isl(b[k]): k += 1
                out.append(b[i:k]); i = k; continue
            if isd(c): out.append(b[i:i + 1]); i += 1; continue
            k = i + (1 if c == 32 else 0)
            if k < n and not iss(b[k]) and not isl(b[k]) and not isd(b[k]):
                while k < n and not iss(b[k]) and not isl(b[k]) and not isd(b[k]): k += 1
                while k < n and b[k] in (10, 13): k += 1
                out.append(b[i:k]); i = k; continue
            if iss(c):
                k = i
                while k < n and iss(b[k]): k += 1
                run = b[i:k]; last = max(run.rfind(b"\n"), run.rfind(b"\r"))
                if last >= 0: out.append(b[i:i + last + 1]); i += last + 1; continue
                if k < n and k - i > 1: out.append(b[i:k - 1]); i = k - 1; continue
                out.append(b[i:k]); i = k; continue
            out.append(b[i:i + 1]); i += 1
        return out

    def mrg(s, a, b):
        m = s.merges; mask = len(m) - 1; h = ((int(a) * 0x9E3779B1) ^ (int(b) * 0x85EBCA6B)) & 0xffffffff & mask
        while m[h, 3] != 0xffffffff:
            if m[h, 0] == a and m[h, 1] == b: return int(m[h, 2]), int(m[h, 3])
            h = (h + 1) & mask
        return None

    def encode(s, text):
        ids = []
        for ch in s.pretok(text.encode('utf8')):
            t = [int(s.bytemap[c]) for c in ch]
            while len(t) > 1:
                best = None
                for i in range(len(t) - 1):
                    r = s.mrg(t[i], t[i + 1])
                    if r and (best is None or r[0] < best[0]): best = (r[0], i, r[1])
                if not best: break
                _, i, mg = best; t[i:i + 2] = [mg]
            ids += t
        return ids

    def decode(s, ids): return b''.join(s.tokb[s.tokoff[i]:s.tokoff[i + 1]] for i in ids).decode('utf8', 'replace')

    # ---- transformer
    def rms(s, x, w): return x / np.sqrt((x * x).mean() + s.eps) * w

    def run(s, ids, all_logits=False):
        nh, nkv, hd = s.nh, s.nkv, s.hd; T = len(ids)
        X = np.stack([s.emb_rows(t, t + 1)[0].astype(np.float64) for t in ids])
        rms = lambda M, w: M / np.sqrt((M * M).mean(-1, keepdims=True) + s.eps) * w
        cs = s.rope[:T]
        def rot(U, n):
            U = U.reshape(T, n, hd); a, b = U[..., :hd // 2], U[..., hd // 2:]
            c = cs[:, None, :, 0]; sn = cs[:, None, :, 1]
            return np.concatenate([a * c - b * sn, b * c + a * sn], -1)
        for li in range(len(s.L)):
            L = s.getL(li); xb = rms(X, L['attn_norm'])
            q = rot(xb @ L['wq'].T + L['bq'], nh); k = rot(xb @ L['wk'].T + L['bk'], nkv); v = (xb @ L['wv'].T + L['bv']).reshape(T, nkv, hd)
            o = np.zeros((T, nh, hd))
            for h in range(nh):
                kv = h // (nh // nkv); sc = q[:, h] @ k[:, kv].T / np.sqrt(hd); sc = np.where(np.tril(np.ones((T, T))) > 0, sc, -1e30)
                sc = np.exp(sc - sc.max(-1, keepdims=True)); sc /= sc.sum(-1, keepdims=True); o[:, h] = sc @ v[:, kv]
            X = X + o.reshape(T, -1) @ L['wo'].T
            xb = rms(X, L['ffn_norm']); g = xb @ L['wgate'].T; u = xb @ L['wup'].T
            X = X + (g / (1 + np.exp(-g)) * u) @ L['wdown'].T
        if all_logits: return [s.head(rms(X[i], s.fnorm)) for i in range(T)]
        return s.head(rms(X[-1], s.fnorm))

    def chat_ids(s, user, system="You are VEGA, the assistant built into NeOS."):
        g = s.h; e = s.encode
        return [g['im_start']] + e("system\n" + system) + [g['im_end'], g['nl_id'], g['im_start']] + e("user\n" + user) + [g['im_end'], g['nl_id'], g['im_start']] + e("assistant\n")


if __name__ == '__main__':
    m = Model(sys.argv[1]); txt = sys.argv[2]; n = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    ids = m.encode(txt); print('ids', ids); print('roundtrip', repr(m.decode(ids)))
    if n:
        ids = m.chat_ids(txt) if '--chat' in sys.argv else ids; out = []
        for _ in range(n):
            lg = m.run(ids); t = int(lg.argmax()); print(t, round(float(lg[t]), 3), flush=True)
            if t == m.h['eos']: break
            ids.append(t); out.append(t)
        print(repr(m.decode(out)))
