fn f(s: &[u8], n: usize) -> u64 { let mut t = 0u64; for i in 0..n { t += s + i; } t }
