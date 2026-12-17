"""Minimal GGUF reader + dequantisers (Q4_K, Q5_K, Q6_K, Q8_0, F16, F32). Used by tools/mkmodel.py."""
import struct, numpy as np
T = {0:'F32',1:'F16',2:'Q4_0',3:'Q4_1',6:'Q5_0',7:'Q5_1',8:'Q8_0',10:'Q2_K',11:'Q3_K',12:'Q4_K',13:'Q5_K',14:'Q6_K',30:'BF16'}
BS = {'F32':(1,4),'F16':(1,2),'BF16':(1,2),'Q4_0':(32,18),'Q8_0':(32,34),'Q4_K':(256,144),'Q5_K':(256,176),'Q6_K':(256,210)}
class GGUF:
    def __init__(s, path):
        s.f = open(path,'rb'); f = s.f
        assert f.read(4) == b'GGUF'
        s.ver, = struct.unpack('<I', f.read(4)); nt, nkv = struct.unpack('<QQ', f.read(16))
        s.kv = {}
        for _ in range(nkv):
            k = s.str(); t, = struct.unpack('<I', f.read(4)); s.kv[k] = s.val(t)
        s.tensors = {}
        for _ in range(nt):
            n = s.str(); nd, = struct.unpack('<I', f.read(4)); dims = struct.unpack('<%dQ' % nd, f.read(8*nd))
            ty, off = struct.unpack('<IQ', f.read(12)); s.tensors[n] = (dims[::-1], T.get(ty, ty), off)
        al = s.kv.get('general.alignment', 32); p = f.tell(); s.base = (p + al - 1)//al*al
    def str(s):
        n, = struct.unpack('<Q', s.f.read(8)); return s.f.read(n).decode('utf8', 'replace')
    def val(s, t):
        f = s.f
        if t == 8: return s.str()
        if t == 9:
            et, n = struct.unpack('<IQ', f.read(12))
            if et in (0,1,2,3,4,5,6,7,10,11,12):
                sz = {0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}[et]
                code = {0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}[et]
                return list(struct.unpack('<%d%s' % (n, code), f.read(n*sz)))
            return [s.val(et) for _ in range(n)]
        code = {0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}[t]
        sz = struct.calcsize(code); return struct.unpack('<'+code, f.read(sz))[0]
    def load_rows(s, name, r0, r1):
        shape, ty, off = s.tensors[name]; cols = int(np.prod(shape[1:])); bl, by = BS[ty]; rb = cols//bl*by
        s.f.seek(s.base + off + r0*rb); nb = (r1-r0)*cols//bl
        raw = np.frombuffer(s.f.read((r1-r0)*rb), dtype=np.uint8).reshape(nb, by)
        return deq(raw, ty, nb).reshape(r1-r0, cols)
    def load(s, name):
        shape, ty, off = s.tensors[name]; n = int(np.prod(shape)); bl, by = BS[ty]; nb = n//bl
        s.f.seek(s.base + off); raw = np.frombuffer(s.f.read(nb*by), dtype=np.uint8).reshape(nb, by)
        return deq(raw, ty, nb).reshape(shape)
def f16(b): return np.ascontiguousarray(b).view(np.float16).astype(np.float32)
def deq(raw, ty, nb):
    if ty == 'F32': return np.ascontiguousarray(raw).view(np.float32).reshape(-1)
    if ty == 'F16': return np.ascontiguousarray(raw).view(np.float16).astype(np.float32).reshape(-1)
    if ty == 'BF16': return (np.ascontiguousarray(raw).view(np.uint16).astype(np.uint32) << 16).view(np.float32).reshape(-1)
    if ty == 'Q8_0':
        d = f16(raw[:, :2]).reshape(nb,1); q = raw[:, 2:].view(np.int8).astype(np.float32); return (d*q).reshape(-1)
    if ty == 'Q4_0':
        d = f16(raw[:, :2]).reshape(nb,1); q = raw[:, 2:]; lo = (q & 15).astype(np.float32)-8; hi = (q >> 4).astype(np.float32)-8
        return (d*np.concatenate([lo, hi], 1)).reshape(-1)
    if ty in ('Q4_K', 'Q5_K'):
        d = f16(raw[:, 0:2]); dm = f16(raw[:, 2:4]); sc = raw[:, 4:16]
        # unpack 6-bit scales/mins (get_scale_min_k4)
        s = np.zeros((nb, 8), np.float32); m = np.zeros((nb, 8), np.float32)
        for j in range(8):
            if j < 4: s[:, j] = sc[:, j] & 63; m[:, j] = sc[:, j+4] & 63
            else:
                s[:, j] = (sc[:, j+4] & 15) | ((sc[:, j-4] >> 6) << 4); m[:, j] = (sc[:, j+4] >> 4) | ((sc[:, j] >> 6) << 4)
        out = np.zeros((nb, 256), np.float32)
        if ty == 'Q4_K':
            qs = raw[:, 16:144]
            for c in range(4):
                q = qs[:, c*32:(c+1)*32]
                out[:, c*64:c*64+32] = d*s[:, 2*c:2*c+1]*(q & 15) - dm*m[:, 2*c:2*c+1]
                out[:, c*64+32:c*64+64] = d*s[:, 2*c+1:2*c+2]*(q >> 4) - dm*m[:, 2*c+1:2*c+2]
        else:
            qh = raw[:, 16:48]; qs = raw[:, 48:176]
            for c in range(4):
                q = qs[:, c*32:(c+1)*32]; u1 = 1 << (2*c); u2 = 2 << (2*c)
                h1 = ((qh & u1) != 0).astype(np.float32)*16; h2 = ((qh & u2) != 0).astype(np.float32)*16
                out[:, c*64:c*64+32] = d*s[:, 2*c:2*c+1]*((q & 15)+h1) - dm*m[:, 2*c:2*c+1]
                out[:, c*64+32:c*64+64] = d*s[:, 2*c+1:2*c+2]*((q >> 4)+h2) - dm*m[:, 2*c+1:2*c+2]
        return out.reshape(-1)
    if ty == 'Q6_K':
        ql = raw[:, 0:128]; qh = raw[:, 128:192]; sc = raw[:, 192:208].view(np.int8).astype(np.float32); d = f16(raw[:, 208:210])
        out = np.zeros((nb, 256), np.float32)
        for h in range(2):
            l = ql[:, h*64:(h+1)*64]; hh = qh[:, h*32:(h+1)*32]; s = sc[:, h*8:(h+1)*8]
            q1 = ((l[:, :32] & 15) | (((hh >> 0) & 3) << 4)).astype(np.int32)-32
            q2 = ((l[:, 32:] & 15) | (((hh >> 2) & 3) << 4)).astype(np.int32)-32
            q3 = ((l[:, :32] >> 4) | (((hh >> 4) & 3) << 4)).astype(np.int32)-32
            q4 = ((l[:, 32:] >> 4) | (((hh >> 6) & 3) << 4)).astype(np.int32)-32
            for k, q in enumerate((q1, q2, q3, q4)):
                for half in range(2):
                    sl = slice(half*16, half*16+16)
                    out[:, h*128+k*32+half*16:h*128+k*32+half*16+16] = d*s[:, 2*k+half:2*k+half+1]*q[:, sl]
        return out.reshape(-1)
    raise ValueError(ty)
