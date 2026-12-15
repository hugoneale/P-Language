; A bootable x86-64 kernel written in P-Type and compiled by the self-hosted compiler.
;   bootstrap/pc-x86_64 < examples/bare/hello_kernel.p > hello.bin
;   qemu-system-x86_64 -kernel hello.bin -debugcon stdio -device isa-debug-exit,iobase=0xf4,iosize=4
; It boots through multiboot, switches itself to 64-bit long mode, then prints on the screen
; (VGA text memory) and on the debug console, sums a table and powers QEMU off with the result.
target bare
mmio VGA 0xb8000 4000
static MSG 64
const DEBUGCON 0xe9
const EXITPORT 0xf4

fn putc c:i64 !hw
  outb DEBUGCON c
endfn

; the bytes "Hello from P-Type" packed as integers (no string literals in core P-Type yet)
fn message b:buf -> i64
  st64 b 0 0x7266206f6c6c6548
  st64 b 1 0x7079542d50206d6f
  st8 b 16 0x65
  ret 17
endfn

fn screen m:buf n:i64 !hw
  v = mmio VGA
  for i 0 2000
    st16 v i 0x0b20
  end
  for i 0 n
    c = ld8 m i
    a = or c 0x0b00
    j = add i 830
    st16 v j a
  end
endfn

fn main -> i64 !hw
  m = static MSG
  n = call message m
  call screen m n
  for i 0 n
    c = ld8 m i
    call putc c
  end
  call putc 10
  s = 0
  for i 1 11
    s = add s i
  end
  t = rdtsc
  outb EXITPORT s
  hlt
  ret 0
endfn
