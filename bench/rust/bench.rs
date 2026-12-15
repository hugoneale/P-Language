use std::time::Instant;
fn fill(s: &mut [u8]) { let mut x: u64 = 88172645463325252; for b in s.iter_mut() { x = x.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); *b = (x >> 56) as u8; } }
fn fnv(s: &[u8], mut h: u64) -> u64 { for &b in s { h ^= b as u64; h = h.wrapping_mul(0x100000001b3); } h }
fn fib(n: i64) -> i64 { if n < 2 { n } else { fib(n - 1) + fib(n - 2) } }
fn sieve(s: &mut [u8]) -> i64 {
    let n = s.len(); let mut i = 2;
    while i * i < n { if s[i] == 0 { let mut j = i * i; while j < n { s[j] = 1; j += i; } } i += 1; }
    let mut c = 0; for i in 2..n { if s[i] == 0 { c += 1; } } c
}
const K256: [u32; 64] = [0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
const H256: [u32; 8] = [0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
fn sha256(h: &mut [u32; 8], data: &[u8]) {
    let mut w = [0u32; 64];
    for blk in data.chunks_exact(64) {
        for t in 0..16 { w[t] = u32::from_be_bytes([blk[4 * t], blk[4 * t + 1], blk[4 * t + 2], blk[4 * t + 3]]); }
        for t in 16..64 {
            let s0 = w[t - 15].rotate_right(7) ^ w[t - 15].rotate_right(18) ^ (w[t - 15] >> 3);
            let s1 = w[t - 2].rotate_right(17) ^ w[t - 2].rotate_right(19) ^ (w[t - 2] >> 10);
            w[t] = w[t - 16].wrapping_add(s0).wrapping_add(w[t - 7]).wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = *h;
        for t in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ (!e & g);
            let t1 = hh.wrapping_add(s1).wrapping_add(ch).wrapping_add(K256[t]).wrapping_add(w[t]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let mj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(mj);
            hh = g; g = f; f = e; e = d.wrapping_add(t1); d = c; c = b; b = a; a = t1.wrapping_add(t2);
        }
        for (x, y) in h.iter_mut().zip([a, b, c, d, e, f, g, hh]) { *x = x.wrapping_add(y); }
    }
}
fn fill64(s: &mut [u64]) { let mut x: u64 = 88172645463325252; for v in s.iter_mut() { x = x.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); *v = x >> 32; } }
fn qs(a: &mut [u64], mut lo: i64, mut hi: i64) {
    while lo < hi {
        let p = a[((lo + hi) >> 1) as usize]; let (mut i, mut j) = (lo, hi);
        while i <= j {
            while a[i as usize] < p { i += 1; }
            while a[j as usize] > p { j -= 1; }
            if i <= j { a.swap(i as usize, j as usize); i += 1; j -= 1; }
        }
        if j - lo < hi - i { qs(a, lo, j); lo = i; } else { qs(a, i, hi); hi = j; }
    }
}
fn matmul(m: &mut [u64], n: usize) {
    for i in 0..n { for j in 0..n {
        let mut s = 0u64;
        for k in 0..n { s = s.wrapping_add(m[i * n + k].wrapping_mul(m[n * n + k * n + j])); }
        m[2 * n * n + i * n + j] = s;
    } }
}
fn rec(n: i64) -> i64 { let v = std::hint::black_box(n); rec(n + 1) + v }
fn main() {
    let a: Vec<String> = std::env::args().collect();
    match a.get(1).map(|s| s.as_str()).unwrap_or("") {
        "hash" => { let mut b = vec![0u8; 64 << 20]; fill(&mut b); let t = Instant::now(); let mut h = 0xcbf29ce484222325u64; for _ in 0..4 { h = fnv(&b, h); } println!("RESULT {} {:.1}", h, t.elapsed().as_secs_f64() * 1e3); }
        "fib" => { let t = Instant::now(); let r = fib(38); println!("RESULT {} {:.1}", r, t.elapsed().as_secs_f64() * 1e3); }
        "sieve" => { let mut b = vec![0u8; 50_000_000]; let t = Instant::now(); let r = sieve(&mut b); println!("RESULT {} {:.1}", r, t.elapsed().as_secs_f64() * 1e3); }
        "sha" => { let mut b = vec![0u8; 32 << 20]; fill(&mut b); let mut h = H256; let t = Instant::now(); sha256(&mut h, &b); println!("RESULT {} {:.1}", ((h[0] as u64) << 32) | h[1] as u64, t.elapsed().as_secs_f64() * 1e3); }
        "qsort" => { let n = 2_000_000usize; let mut a = vec![0u64; n]; fill64(&mut a); let t = Instant::now(); qs(&mut a, 0, n as i64 - 1); let ms = t.elapsed().as_secs_f64() * 1e3; let mut r = a[0].wrapping_add(a[n / 4].wrapping_mul(3)).wrapping_add(a[n / 2].wrapping_mul(5)).wrapping_add(a[n - 1].wrapping_mul(7)); for i in 1..n { if a[i - 1] > a[i] { r ^= 1; } } println!("RESULT {} {:.1}", r, ms); }
        "matmul" => { let n = 384usize; let mut m = vec![0u64; 3 * n * n]; fill64(&mut m[..2 * n * n]); let t = Instant::now(); matmul(&mut m, n); let ms = t.elapsed().as_secs_f64() * 1e3; let s = m[2 * n * n..].iter().fold(0u64, |a, &b| a.wrapping_add(b)); println!("RESULT {} {:.1}", s, ms); }
        "oob" => { let mut b = vec![0u8; 16]; fill(&mut b); let i: usize = a[2].parse().unwrap(); println!("READ {}", b[i]); }
        "rec" => { println!("REC {}", rec(0)); }
        _ => {}
    }
}
