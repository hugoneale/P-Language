#!/usr/bin/env python3
"""GGUF (Qwen2 architecture) -> NEM1, the weight file NeOS's aP-LM runtime reads.

NEM1 is little-endian, integer only (the self-hosted pc has no float ops), and mapped straight into RAM:
  header   64 x u32 (see H_* below)
  tokens   u32 offsets[vocab+1] then the decoded bytes of every token
  merges   open-addressing hash table, 16-byte entries (a, b, rank, merged); empty entry has merged = 0xffffffff
  bytemap  256 x u32: token id of each single byte
  rope     ctx x (head_dim/2) x (cos i16, sin i16), Q15
  embed    Q8G32 rows (also the output head, tied)
  fnorm    dim x i32, Q16
  layers   n_layer records, each: 16 x u32 sub-header then tensors
Weights: Q4G32 = per 32 weights: i16 multiplier m, 16 bytes of nibbles (byte j: weight j low, weight j+16 high), value (nib-8)*m*2^-sw.
Q8G32 = i16 m + 32 int8.  Norm weights are Q16 i32, biases Q20 i32.
usage: mkmodel.py model.gguf out.nem [--ctx 1024]      mkmodel.py --tiny out.nem [seed]   (random test model)"""
import sys, struct, numpy as np
sys.path.insert(0, __import__('os').path.dirname(__file__))
H = ['magic','ver','n_layer','dim','ffn','n_head','n_kv','hd','vocab','ctx','eps','eos','im_start','im_end','o_tokoff','o_tokbytes','o_merges','n_merges_pow2','o_bytemap','o_rope','o_embed','emb_sw','o_fnorm','o_layers','lstride','total','bos','nl_id']
HI = {n: i for i, n in enumerate(H)}

def q4(w):
    """w: (rows, cols) float32 -> (bytes, sw). Q4_0-style blocks of 32 with an i16 multiplier."""
    r, c = w.shape; b = w.reshape(r, c//32, 32)
    idx = np.abs(b).argmax(-1); mx = np.take_along_axis(b, idx[..., None], -1)[..., 0]
    d = mx/-8.0; inv = np.where(d != 0, 1.0/np.where(d == 0, 1, d), 0)
    q = np.clip(np.rint(b*inv[..., None]) + 8, 0, 15).astype(np.uint8)
    mxd = np.abs(d).max(); sw = int(np.floor(np.log2(32767.0/mxd))) if mxd > 0 else 0
    m = np.rint(d*(2.0**sw)).astype(np.int16)
    pk = (q[..., :16] | (q[..., 16:] << 4)).astype(np.uint8)
    return pk.tobytes() + m.tobytes(), sw

def q8(w):
    r, c = w.shape; b = w.reshape(r, c//32, 32)
    am = np.abs(b).max(-1); d = am/127.0; inv = np.where(d != 0, 1.0/np.where(d == 0, 1, d), 0)
    q = np.clip(np.rint(b*inv[..., None]), -127, 127).astype(np.int8)
    mxd = d.max(); sw = int(np.floor(np.log2(32767.0/mxd))) if mxd > 0 else 0
    m = np.rint(d*(2.0**sw)).astype(np.int16)
    return q.tobytes() + m.tobytes(), sw

def dq4(blob, r, c, sw):  # float reference for tests
    nb = r*(c//32); a = np.frombuffer(blob[:nb*16], np.uint8).reshape(r, c//32, 16); m = np.frombuffer(blob[nb*16:nb*18], np.int16).reshape(r, c//32).astype(np.float64)
    lo = (a & 15).astype(np.int32)-8; hi = (a >> 4).astype(np.int32)-8
    return (np.concatenate([lo, hi], -1)*m[..., None]/2.0**sw).reshape(r, c)
def dq8(blob, r, c, sw):
    nb = r*(c//32); a = np.frombuffer(blob[:nb*32], np.int8).reshape(r, c//32, 32); m = np.frombuffer(blob[nb*32:nb*34], np.int16).reshape(r, c//32).astype(np.float64)
    return (a.astype(np.float64)*m[..., None]/2.0**sw).reshape(r, c)

def bytes_to_unicode():
    bs = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256)); cs = bs[:]; n = 0
    for b in range(256):
        if b not in bs: bs.append(b); cs.append(256+n); n += 1
    return dict(zip(bs, map(chr, cs)))

def build_tokenizer(tokens, merges):
    u2b = {v: k for k, v in bytes_to_unicode().items()}
    tb = []
    for t in tokens:
        try: tb.append(bytes(u2b[ch] for ch in t))
        except KeyError: tb.append(t.encode('utf8'))   # special tokens: literal text
    sid = {t: i for i, t in enumerate(tokens)}
    ents = []
    for rank, m in enumerate(merges):
        a, b = m.split(' ', 1)
        if a in sid and b in sid and (a+b) in sid: ents.append((sid[a], sid[b], rank, sid[a+b]))
    n = 1
    while n < 2*len(ents): n *= 2
    tab = np.full((n, 4), 0xffffffff, np.uint32); mask = n-1
    for a, b, rank, mg in ents:
        h = ((a*0x9E3779B1) ^ (b*0x85EBCA6B)) & 0xffffffff & mask
        while tab[h, 3] != 0xffffffff: h = (h+1) & mask
        tab[h] = (a, b, rank, mg)
    bytemap = np.zeros(256, np.uint32)
    for i in range(256):
        ch = bytes_to_unicode()[i]; bytemap[i] = sid[ch]
    return tb, tab, bytemap

def rope_table(ctx, hd, theta):
    half = hd//2; inv = theta**(-np.arange(half)*2.0/hd); ang = np.outer(np.arange(ctx), inv)
    t = np.stack([np.cos(ang), np.sin(ang)], -1)*32767.0
    return np.rint(t).astype(np.int16).tobytes()

def write(path, cfg, tb, tab, bytemap, emb, layers, fnorm, theta, ctx):
    """emb: (vocab, dim) float; layers: list of dict of float arrays; fnorm: (dim,)"""
    dim, ffn, nh, nkv, hd, V = cfg['dim'], cfg['ffn'], cfg['n_head'], cfg['n_kv'], cfg['hd'], cfg['vocab']
    out = bytearray(256)
    def put(b):
        while len(out) % 16: out.append(0)
        o = len(out); out.extend(b); return o
    hdr = [0]*64
    hdr[HI['magic']] = 0x314d454e; hdr[HI['ver']] = 1
    for k in ('n_layer','dim','ffn','n_head','n_kv','hd','vocab','eos','im_start','im_end','bos','nl_id'): hdr[HI[k]] = cfg[k]
    hdr[HI['ctx']] = ctx; hdr[HI['eps']] = int(round(cfg['eps']*2**24))
    offs = np.zeros(V+1, np.uint32); acc = 0
    for i, t in enumerate(tb): offs[i] = acc; acc += len(t)
    offs[V] = acc
    hdr[HI['o_tokoff']] = put(offs.tobytes()); hdr[HI['o_tokbytes']] = put(b''.join(tb))
    hdr[HI['o_merges']] = put(tab.tobytes()); hdr[HI['n_merges_pow2']] = len(tab)
    hdr[HI['o_bytemap']] = put(bytemap.tobytes()); hdr[HI['o_rope']] = put(rope_table(ctx, hd, theta))
    eb = bytearray(); sw_all = []
    # embedding in row chunks (the caller may pass a callable returning rows)
    nrow = V; chunks = []; mxd = 0.0
    if callable(emb): rows = lambda a, b: emb(a, b)
    else: rows = lambda a, b: emb[a:b]
    # one global shift for the whole embedding so every row shares it: first pass finds max scale
    for a in range(0, V, 8192):
        w = rows(a, min(V, a+8192)).astype(np.float32).reshape(-1, dim//32, 32); mxd = max(mxd, float(np.abs(w).max(-1).max())/127.0)
    sw = int(np.floor(np.log2(32767.0/mxd)))
    hdr[HI['emb_sw']] = sw; hdr[HI['o_embed']] = (len(out)+15)//16*16
    while len(out) % 16: out.append(0)
    mults = bytearray()
    for a in range(0, V, 8192):
        w = rows(a, min(V, a+8192)).astype(np.float32); r, c = w.shape; b = w.reshape(r, c//32, 32)
        d = np.abs(b).max(-1)/127.0; inv = np.where(d != 0, 1.0/np.where(d == 0, 1, d), 0)
        q = np.clip(np.rint(b*inv[..., None]), -127, 127).astype(np.int8); m = np.rint(d*(2.0**sw)).astype(np.int16)
        out.extend(q.tobytes()); mults.extend(m.tobytes())
    out.extend(mults)
    hdr[HI['o_fnorm']] = put(np.rint(fnorm*65536).astype(np.int32).tobytes())
    hdr[HI['o_layers']] = (len(out)+15)//16*16
    while len(out) % 16: out.append(0)
    stride = 0
    order = [('attn_norm','n'),('wq','w'),('bq','b'),('wk','w'),('bk','b'),('wv','w'),('bv','b'),('wo','w'),('ffn_norm','n'),('wgate','w'),('wup','w'),('wdown','w')]
    wnames = ['wq','wk','wv','wo','wgate','wup','wdown']
    for L in layers:
        L = L() if callable(L) else L
        base = len(out); out.extend(bytes(128)); sub = [0]*32
        for i, (nm, k) in enumerate(order):
            arr = L[nm]; sub[i] = len(out)-base
            if k == 'n': out.extend(np.rint(arr*65536).astype(np.int32).tobytes())
            elif k == 'b': out.extend(np.rint(arr*(2**20)).astype(np.int32).tobytes())
            else:
                bl, sw = q4(arr.astype(np.float32)); out.extend(bl); sub[16+wnames.index(nm)] = sw
            while len(out) % 16: out.append(0)
        out[base:base+128] = struct.pack('<32I', *sub)
        stride = len(out) - base
    hdr[HI['lstride']] = stride; hdr[HI['total']] = len(out)
    out[:256] = struct.pack('<64I', *hdr)
    open(path, 'wb').write(bytes(out)); return len(out)


def from_gguf(src, dst, ctx):
    from gguf import GGUF
    g = GGUF(src); kv = g.kv; a = kv['general.architecture']; assert a == 'qwen2', 'only the Qwen2 architecture is supported, got ' + a
    toks = kv['tokenizer.ggml.tokens']; sid = {t: i for i, t in enumerate(toks)}
    cfg = dict(n_layer=kv[a+'.block_count'], dim=kv[a+'.embedding_length'], ffn=kv[a+'.feed_forward_length'], n_head=kv[a+'.attention.head_count'],
               n_kv=kv[a+'.attention.head_count_kv'], vocab=len(toks), eps=kv[a+'.attention.layer_norm_rms_epsilon'], eos=kv['tokenizer.ggml.eos_token_id'],
               im_start=sid['<|im_start|>'], im_end=sid['<|im_end|>'], bos=kv.get('tokenizer.ggml.bos_token_id', 0), nl_id=sid['\u010a'])
    cfg['hd'] = cfg['dim']//cfg['n_head']
    tb, tab, bm = build_tokenizer(toks, kv['tokenizer.ggml.merges'])
    assert 'output.weight' not in g.tensors, 'untied output head not supported yet'
    def layer(i):
        def f():
            t = lambda n: g.load(f'blk.{i}.{n}').astype(np.float32)
            return dict(attn_norm=t('attn_norm.weight'), wq=t('attn_q.weight'), bq=t('attn_q.bias'), wk=t('attn_k.weight'), bk=t('attn_k.bias'),
                        wv=t('attn_v.weight'), bv=t('attn_v.bias'), wo=t('attn_output.weight'), ffn_norm=t('ffn_norm.weight'),
                        wgate=t('ffn_gate.weight'), wup=t('ffn_up.weight'), wdown=t('ffn_down.weight'))
        return f
    n = write(dst, cfg, tb, tab, bm, lambda a_, b_: g.load_rows('token_embd.weight', a_, b_), [layer(i) for i in range(cfg['n_layer'])],
              g.load('output_norm.weight').astype(np.float32), kv[a+'.rope.freq_base'], ctx)
    print(dst, n, 'bytes', cfg)

def tiny(dst, seed=1):
    rng = np.random.default_rng(seed); b2u = bytes_to_unicode()
    toks = [b2u[i] for i in range(256)]
    merges = ['h e', 'l l', 'he ll', 'hell o', 'Ġ t', 'Ġt he']
    for m in merges:
        a, b = m.split(' ', 1); toks.append(a+b) if (a+b) not in toks else None
    toks += ['<|endoftext|>', '<|im_start|>', '<|im_end|>']
    sid = {t: i for i, t in enumerate(toks)}
    cfg = dict(n_layer=2, dim=64, ffn=128, n_head=4, n_kv=2, vocab=len(toks), eps=1e-6, eos=sid['<|im_end|>'], im_start=sid['<|im_start|>'],
               im_end=sid['<|im_end|>'], bos=sid['<|endoftext|>'], nl_id=sid[b2u[10]], hd=16)
    tb, tab, bm = build_tokenizer(toks, merges)
    r = lambda *s: (rng.standard_normal(s)*0.08).astype(np.float32)
    layers = [dict(attn_norm=1+r(64)*0.2, wq=r(64, 64), bq=r(64)*0.1, wk=r(32, 64), bk=r(32)*0.1, wv=r(32, 64), bv=r(32)*0.1, wo=r(64, 64),
                   ffn_norm=1+r(64)*0.2, wgate=r(128, 64), wup=r(128, 64), wdown=r(64, 128)) for _ in range(2)]
    emb = r(len(toks), 64)*3
    n = write(dst, cfg, tb, tab, bm, emb, layers, 1+r(64)*0.2, 10000.0, 64)
    print(dst, n, 'bytes')

if __name__ == '__main__':
    if sys.argv[1] == '--tiny': tiny(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    else: from_gguf(sys.argv[1], sys.argv[2], int(sys.argv[sys.argv.index('--ctx')+1]) if '--ctx' in sys.argv else 1024)
