; Interrupts in P-Type: an IDT, `isr` handler functions that return with iretq, a software interrupt that reads
; and changes its own saved frame, and the new hardware forms (cpuid, rdmsr, cr3, rflags, phys, addr, fnaddr).
;   bootstrap/pc-x86_64 < examples/bare/interrupts.p > irq.bin
;   qemu-system-x86_64 -kernel irq.bin -debugcon stdio -device isa-debug-exit,iobase=0xf4,iosize=4 -display none
; Prints one line per check on the debug console and powers off with exit status 0x2a (QEMU shows (0x2a << 1) | 1).
target bare
static IDT 4096
static MSG 32
static COUNT 16
const DEBUGCON 0xe9

fn putc c:i64 !hw
  outb DEBUGCON c
endfn

; "ok " plus a letter and a newline: the checks are told apart by the letter
fn say c:i64 !hw
  call putc 111
  call putc 107
  call putc 32
  call putc c
  call putc 10
endfn

fn gate vec:i64 h:i64 !hw
  b = static IDT
  o16 = mul vec 8
  o8 = mul vec 16
  o32 = mul vec 4
  lo = and h 0xffff
  st16 b o16 lo
  o = add o16 1
  st16 b o 8
  o = add o8 5
  st8 b o 0x8e
  mid = shr h 16
  mid = and mid 0xffff
  o = add o16 3
  st16 b o mid
  hi = shr h 32
  o = add o32 2
  st32 b o hi
endfn

; vector 3 (int3): count it and return
fn on_bp isr !hw
  c = static COUNT
  n = ld64 c 0
  n = add n 1
  st64 c 0 n
endfn

; vector 0x30: the handler sees its saved frame (rip is word 16) and may rewrite it
fn on_soft isr !hw
  fa = iframe
  f = phys fa 168
  c = static COUNT
  rip = ld64 f 16
  st64 c 1 rip
endfn

fn main -> i64 !hw
  h = fnaddr on_bp
  call gate 3 h
  h = fnaddr on_soft
  call gate 0x30 h
  b = static IDT
  lidt b
  ; (a) int3 reaches the handler and comes back
  int3
  int3
  c = static COUNT
  n = ld64 c 0
  if eq n 2
    call say 97
  end
  ; (b) a software interrupt can read and rewrite the interrupted registers
  int 0x30
  rp = ld64 c 1
  if ugt rp 0x100000
    if ult rp 0x200000
      call say 98
    end
  end
  ; (c) the machine state forms
  x = cr3
  if ne x 0
    call say 99
  end
  fl = rflags
  fl = and fl 2
  if eq fl 2
    call say 100
  end
  vend = cpuid 0 1
  if ne vend 0
    call say 101
  end
  m = rdmsr 0x1b
  if ne m 0
    call say 102
  end
  ; (d) addr and phys: a window over the IDT itself sees what the static buffer sees
  st64 b 5 0x1234
  pa = addr b
  w = phys pa 4096
  y = ld64 w 5
  if eq y 0x1234
    call say 103
  end
  de = dataend
  if ugt de pa
    call say 104
  end
  outb 0xf4 0x2a
  hlt
  ret 0
endfn
