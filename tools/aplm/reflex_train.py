#!/usr/bin/env python3
"""Train the NeOS Reflex Engine's JEPA-style model on synthetic workloads (design doc 2.3) and export it for P-Type.

JEPA in miniature: an encoder maps a window of 8 telemetry ticks (8 features each) to a 16-d latent; a predictor
maps the latent to the latent of the NEXT window, which a slowly-updated target encoder provides (loss lives in latent
space, never on the raw telemetry). A small head reads the workload class (interactive / batch / idle) from the latent.
The latent prediction error is the anomaly signal ("distance from the learned norm").

  reflex_train.py out_dir      -> out_dir/reflex_weights.p (P-Type: fn rx_load w:buf), out_dir/reflex.json (metrics, float weights)
Everything is trained from scratch on synthetic data, so the model is ours: no third-party licence applies.
"""
import sys, json, numpy as np

F, T, Z, H = 8, 8, 16, 32
rng = np.random.default_rng(7)
CLASSES = ['interactive', 'batch', 'idle']

def regime_tick(c, r):
    if c == 0:  # interactive: bursty light CPU, lots of context switches, varied syscalls
        burst = (r.random() < 0.3) * r.uniform(0.2, 0.5)
        return np.array([0.2 + burst, 0.15, 0.75, 0.4, 0.1, 0.4, 0.8, 0.3])
    if c == 1:  # batch: pinned CPU, deep run queue, big memory, narrow syscall mix, hot
        return np.array([0.92, 0.6, 0.2, 0.15, 0.25, 0.75, 0.2, 0.8])
    return np.array([0.03, 0.02, 0.05, 0.02, 0.01, 0.2, 0.1, 0.2])  # idle

def gen(n_ticks, r, anomalies=False):
    X = np.zeros((n_ticks, F)); y = np.zeros(n_ticks, int); an = np.zeros(n_ticks, bool); c = r.integers(3); t = 0
    while t < n_ticks:
        L = int(r.integers(25, 60)); L = min(L, n_ticks - t)
        for i in range(L): X[t + i] = regime_tick(c, r); y[t + i] = c
        t += L; c = (c + 1 + r.integers(2)) % 3
    X += r.normal(0, 0.04, X.shape)
    if anomalies:  # a process whose syscall pattern is nothing like any regime: entropy and page faults spike together
        for s in r.choice(n_ticks - 20, n_ticks // 120, replace=False):
            X[s:s + 6, 6] = 0.97; X[s:s + 6, 3] = 0.95; X[s:s + 6, 2] = 0.9; an[s:s + 8] = True
    return np.clip(X, 0, 1), y, an

def windows(X, y):
    n = len(X) - T + 1
    W = np.stack([X[i:i + T].reshape(-1) for i in range(n)]); return W, y[T - 1:T - 1 + n]

class MLP:
    def __init__(s, sizes, r):
        s.W = [r.normal(0, np.sqrt(2 / a), (a, b)) for a, b in zip(sizes[:-1], sizes[1:])]; s.b = [np.zeros(b) for b in sizes[1:]]
        s.m = [np.zeros_like(w) for w in s.W] + [np.zeros_like(b) for b in s.b]; s.v = [np.zeros_like(p) for p in s.m]; s.t = 0
    def fwd(s, x):
        s.a = [x]
        for i, (w, b) in enumerate(zip(s.W, s.b)):
            x = x @ w + b
            if i < len(s.W) - 1: x = np.maximum(x, 0)
            s.a.append(x)
        return x
    def bwd(s, g):
        gW, gb = [], []
        for i in reversed(range(len(s.W))):
            if i < len(s.W) - 1: g = g * (s.a[i + 1] > 0)
            gW.append(s.a[i].T @ g); gb.append(g.sum(0)); g = g @ s.W[i].T
        return gW[::-1], gb[::-1], g
    def step(s, gW, gb, lr=2e-3):
        s.t += 1; ps = s.W + s.b; gs = gW + gb
        for k, (p, g) in enumerate(zip(ps, gs)):
            s.m[k] = 0.9 * s.m[k] + 0.1 * g; s.v[k] = 0.999 * s.v[k] + 0.001 * g * g
            p -= lr * (s.m[k] / (1 - 0.9 ** s.t)) / (np.sqrt(s.v[k] / (1 - 0.999 ** s.t)) + 1e-8)

def main(out):
    r = np.random.default_rng(1)
    Xs, ys, _ = gen(60000, r); W, yw = windows(Xs, ys); N = len(W) - 1
    enc = MLP([F * T, H, Z], r); tgt = MLP([F * T, H, Z], r); pred = MLP([Z, H, Z], r); head = MLP([Z, 3], r)
    tgt.W = [w.copy() for w in enc.W]; tgt.b = [b.copy() for b in enc.b]
    for ep in range(1500):
        idx = r.integers(0, N, 256); x0 = W[idx]; x1 = W[idx + 1]; y = yw[idx]
        z0 = enc.fwd(x0); z1 = tgt.fwd(x1); zh = pred.fwd(z0)
        d = zh - z1; gW, gb, gz = pred.bwd(2 * d / len(idx)); pred.step(gW, gb)
        # variance floor on the online latent stops the collapse to a constant (VICReg-style term)
        var = z0.var(0) + 1e-4; gv = -(1 / np.sqrt(var))[None] * (z0 - z0.mean(0)) / len(idx) * (var < 1.0)
        gW2, gb2, _ = enc.bwd(gz + 0.5 * gv); enc.step(gW2, gb2)
        for a, b in zip(tgt.W + tgt.b, enc.W + enc.b): a *= 0.99; a += 0.01 * b
        # class head on the (frozen) latent
        z = enc.fwd(x0); lg = head.fwd(z); p = np.exp(lg - lg.max(1, keepdims=True)); p /= p.sum(1, keepdims=True); p[np.arange(len(y)), y] -= 1
        gW3, gb3, _ = head.bwd(p / len(y)); head.step(gW3, gb3, 5e-3)
    # ---- evaluate on fresh data with injected anomalies
    r2 = np.random.default_rng(99); Xt, yt, at = gen(30000, r2, anomalies=True); Wt, ywt = windows(Xt, yt); att = at[T - 1:T - 1 + len(Wt)]
    zt = enc.fwd(Wt); lg = head.fwd(zt); acc = float((lg.argmax(1) == ywt).mean())
    Xc, yc, _ = gen(30000, np.random.default_rng(5)); Wc, ywc = windows(Xc, yc); zc = enc.fwd(Wc)
    # 16 k-means centroids of the normal latent manifold (steady states and the transitions between them); the anomaly score is the squared distance to the nearest one
    K = 16; kr = np.random.default_rng(3); mu = zc[kr.choice(len(zc), K, replace=False)].copy()
    for _ in range(40):
        asg = ((zc[:, None, :] - mu[None]) ** 2).sum(-1).argmin(1)
        for k in range(K):
            if (asg == k).any(): mu[k] = zc[asg == k].mean(0)
    score = lambda z: ((z[:, None, :] - mu[None]) ** 2).sum(-1).min(1)
    thr = float(np.percentile(score(zc), 99.5)); err = score(zt); flag = err > thr; a1 = att
    det = float(flag[a1].mean()); fp = float(flag[~a1].mean())
    metrics = dict(class_accuracy=round(acc, 4), anomaly_threshold=round(thr, 5), anomaly_recall=round(det, 4), false_alarm_rate=round(fp, 4), params=sum(w.size + b.size for m in (enc, pred, head) for w, b in zip(m.W, m.b)))
    print(metrics)
    mu_q = [int(v) for v in np.rint(mu.reshape(-1) * 65536)]
    # ---- export Q16 weights (row-major (in,out), then bias) in the order: enc1 enc2 pred1 pred2 head
    layers = [(enc, 0), (enc, 1), (pred, 0), (pred, 1), (head, 0)]; words = []; offs = []
    for m, i in layers:
        offs.append(len(words)); words += list(np.rint(m.W[i].reshape(-1) * 65536).astype(np.int64)) + list(np.rint(m.b[i] * 65536).astype(np.int64))
    offs.append(len(words)); words += mu_q
    thr_q = int(round(thr * 65536)); import os; os.makedirs(out, exist_ok=True)
    with open(out + '/reflex_weights.p', 'w') as f:
        f.write('; generated by tools/reflex_train.py: JEPA-style reflex model, Q16 weights. Do not edit.\n')
        f.write('; layout offsets: enc1 %d enc2 %d pred1 %d pred2 %d head %d centroids %d; anomaly threshold (Q16 squared distance) %d\n' % (*offs, thr_q))
        f.write('const RX_NW %d\nconst RX_THR %d\n' % (len(words), thr_q))
        for k in range(0, len(words), 200):
            f.write('fn rx_load_%d w:buf\n' % (k // 200))
            for j in range(k, min(len(words), k + 200)): f.write('  st64 w %d %d\n' % (j, words[j]))
            f.write('endfn\n')
        f.write('fn rx_load w:buf\n')
        for k in range(0, len(words), 200): f.write('  call rx_load_%d w\n' % (k // 200))
        f.write('endfn\n')
    json.dump(dict(metrics=metrics, offs=offs, words=[int(v) for v in words], classes=CLASSES), open(out + '/reflex.json', 'w'))
    # a few windows with the float forward result, to test the P-Type integer forward against
    tests = []
    for i in (100, 5000, 9000, 12000):
        z = enc.fwd(Wt[i:i + 1]); zh = pred.fwd(z); lgt = head.fwd(z)
        tests.append(dict(x=[int(v) for v in np.rint(Wt[i] * 65536)], z=[int(v) for v in np.rint(z[0] * 65536)], zh=[int(v) for v in np.rint(zh[0] * 65536)], logits=[int(v) for v in np.rint(lgt[0] * 65536)]))
    json.dump(tests, open(out + '/reflex_tests.json', 'w'))

if __name__ == '__main__':
    main(sys.argv[1])
