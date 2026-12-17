; pc: the P-Type compiler, written in P-Type. Reads a program on stdin and writes an x86-64 Linux ELF executable
; on stdout. It compiles itself:  ./pc < pc.p > pc2 && chmod +x pc2   (see selfhost/README.md)
; Keyword names as packed little-endian integers (the language has no string literals).
const K_FN 0x6e66
const K_ENDFN 0x6e66646e65
const K_CONST 0x74736e6f63
const K_STATIC 0x636974617473
const K_RET 0x746572
const K_TRAP 0x70617274
const K_IF 0x6669
const K_ELSE 0x65736c65
const K_END 0x646e65
const K_LOOP 0x706f6f6c
const K_WHILE 0x656c696877
const K_FOR 0x726f66
const K_BREAK 0x6b61657262
const K_CONT 0x746e6f63
const K_ASSERT 0x747265737361
const K_ST8 0x387473
const K_ST16 0x36317473
const K_ST32 0x32337473
const K_ST64 0x34367473
const K_CALL 0x6c6c6163
const K_SYSCALL 0x6c6c6163737973
const K_LD8 0x38646c
const K_LD16 0x3631646c
const K_LD32 0x3233646c
const K_LD64 0x3436646c
const K_LEN 0x6e656c
const K_SLICE 0x6563696c73
const K_I64 0x343669
const K_BUF 0x667562
const K_VOID 0x64696f76
const K_ARROW 0x3e2d
const K_ASSIGN 0x3d
const K_ADD 0x646461
const K_SUB 0x627573
const K_MUL 0x6c756d
const K_AND 0x646e61
const K_OR 0x726f
const K_XOR 0x726f78
const K_SHL 0x6c6873
const K_SHR 0x726873
const K_SAR 0x726173
const K_ROTL 0x6c746f72
const K_ROTR 0x72746f72
const K_ROTL32 0x32336c746f72
const K_ROTR32 0x323372746f72
const K_DIV 0x766964
const K_REM 0x6d6572
const K_UDIV 0x76696475
const K_UREM 0x6d657275
const K_BSWAP32 0x32337061777362
const K_BSWAP64 0x34367061777362
const K_POPCNT 0x746e63706f70
const K_EQ 0x7165
const K_NE 0x656e
const K_LT 0x746c
const K_LE 0x656c
const K_GT 0x7467
const K_GE 0x6567
const K_ULT 0x746c75
const K_ULE 0x656c75
const K_UGT 0x746775
const K_UGE 0x656775
const K_MAIN 0x6e69616d
const K_OS 0x736f
const K_MMIO 0x6f696d6d
const K_INB 0x626e69
const K_INW 0x776e69
const K_INL 0x6c6e69
const K_OUTB 0x6274756f
const K_OUTW 0x7774756f
const K_OUTL 0x6c74756f
const K_RDTSC 0x6373746472
const K_CLI 0x696c63
const K_STI 0x697473
const K_HLT 0x746c68
const K_PAUSE 0x6573756170
const K_FENCE 0x65636e6566
const K_HW 0x7768
const K_TARGET 0x746567726174
const K_BARE 0x65726162
const K_IMPORT 0x74726f706d69
; kernel hardware forms (P-Type 1.1)
const K_ISR 0x727369
const K_ESR 0x727365
const K_CR0 0x307263
const K_CR2 0x327263
const K_CR3 0x337263
const K_CR4 0x347263
const K_SETCR0 0x307263746573
const K_SETCR3 0x337263746573
const K_SETCR4 0x347263746573
const K_RDMSR 0x72736d6472
const K_WRMSR 0x72736d7277
const K_CPUID 0x6469757063
const K_FNADDR 0x726464616e66
const K_ADDR 0x72646461
const K_PHYS 0x73796870
const K_IFRAME 0x656d61726669
const K_LIDT 0x7464696c
const K_LGDT 0x7464676c
const K_LTR 0x72746c
const K_INVLPG 0x67706c766e69
const K_INT3 0x33746e69
const K_INT 0x746e69
const K_RFLAGS 0x7367616c6672
const K_MBINFO 0x6f666e69626d
const K_MBMAGIC 0x636967616d626d
const K_DATAEND 0x646e6561746164
; atomics (P-Type 1.2) and the user-mode target
const K_ALOAD 0x64616f6c61
const K_ASTORE 0x65726f747361
const K_AADD 0x64646161
const K_AXCHG 0x6768637861
const K_ACAS 0x73616361
const K_USER 0x72657375
; ---------------------------------------------------------------- layout
const CODEVA 0x400000
const DATAVA 0x10000000
const HDR 176
; target user: a flat image loaded at UBASE, statics 1 MiB above it, 56 KiB of the 64 KiB user stack usable
const UBASE 0x8000000000
const UDATA 0x8000100000
const USTK 0xe000
; scalar cells in V
const VSRCLEN 0
const VPOS 1
const VLINE 2
const VNTOK 3
const VCODE 4
const VNFN 5
const VNCON 6
const VNSTA 7
const VNLOC 8
const VNSLOT 9
const VNBLK 10
const VNBRK 11
const VNCFX 12
const VCURFN 13
const VDATA 14
const VLAST 15
const VFRAME 16
const VINFN 17
const VNCAP 18
const VBARE 19
const VCBASE 20
const VDBASE 21
const VUSER 22
; capacities: 8 MiB of source, 8 MiB of code, 8000 functions, 16000 constants, 2000 statics, 64000 call sites
static SRC 8388608
static OUT 8388608
static V 256
static TOK 256
static FNT 786432
static CON 262144
static STA 65536
static LOC 32768
static BLK 12288
static BRK 262144
static CFX 1048576
static CAP 1024
static NUMB 64
static MKIND 512

; ---------------------------------------------------------------- cells, errors
fn vget k:i64 -> i64
  v = static V
  r = ld64 v k
  ret r
endfn

fn vset k:i64 x:i64
  v = static V
  st64 v k x
endfn

fn outc c:i64 !os
  b = static NUMB
  st8 b 0 c
  w = slice b 0 1
  syscall 1 2 w
endfn

fn outn n:i64 !os
  b = static NUMB
  i = 40
  x = n
  loop
    d = urem x 10
    d = add d 48
    st8 b i d
    x = udiv x 10
    if eq x 0
      break
    end
    i = sub i 1
  end
  k = sub 41 i
  w = slice b i k
  syscall 1 2 w
endfn

; "pc: error E line N" on stderr, exit status 1
fn die e:i64 !os
  call outc 112
  call outc 99
  call outc 58
  call outc 32
  call outc 101
  call outc 114
  call outc 114
  call outc 111
  call outc 114
  call outc 32
  call outn e
  call outc 32
  call outc 108
  call outc 105
  call outc 110
  call outc 101
  call outc 32
  ln = call vget VLINE
  call outn ln
  call outc 10
  syscall 60 1
endfn

; ---------------------------------------------------------------- tokens
fn tstart i:i64 -> i64
  t = static TOK
  j = mul i 2
  r = ld32 t j
  ret r
endfn

fn tlen i:i64 -> i64
  t = static TOK
  j = mul i 2
  j = add j 1
  r = ld32 t j
  ret r
endfn

; the bytes of SRC[a .. a+n) packed little-endian into one integer (n <= 8), else -1
fn pack a:i64 n:i64 -> i64
  s = static SRC
  r = -1
  if ule n 8
    r = 0
    for j 0 n
      p = add a j
      c = ld8 s p
      h = mul j 8
      c = shl c h
      r = or r c
    end
  end
  ret r
endfn

fn tv i:i64 -> i64
  a = call tstart i
  n = call tlen i
  r = call pack a n
  ret r
endfn

fn issep c:i64 -> i64
  r = 0
  if eq c 32
    r = 1
  end
  if eq c 9
    r = 1
  end
  if eq c 44
    r = 1
  end
  if eq c 13
    r = 1
  end
  if eq c 10
    r = 1
  end
  if eq c 59
    r = 1
  end
  ret r
endfn

; split the next line into tokens; 0 at end of input
fn nextline -> i64 !os
  s = static SRC
  t = static TOK
  n = call vget VSRCLEN
  p = call vget VPOS
  if uge p n
    ret 0
  end
  ln = call vget VLINE
  ln = add ln 1
  call vset VLINE ln
  nt = 0
  cmt = 0
  loop
    if uge p n
      break
    end
    c = ld8 s p
    if eq c 10
      p = add p 1
      break
    end
    if eq c 59
      cmt = 1
    end
    q = call issep c
    if ne cmt 0
      q = 1
    end
    if eq q 0
      ts = p
      while ult p n
        c = ld8 s p
        q = call issep c
        if ne q 0
          break
        end
        p = add p 1
      end
      if uge nt 30
        call die 2
      end
      j = mul nt 2
      st32 t j ts
      j = add j 1
      tl = sub p ts
      st32 t j tl
      nt = add nt 1
    else
      p = add p 1
    end
  end
  call vset VNTOK nt
  call vset VPOS p
  ret 1
endfn

fn same a:i64 n:i64 b:i64 m:i64 -> i64
  r = 0
  if eq n m
    s = static SRC
    r = 1
    for j 0 n
      p = add a j
      q = add b j
      x = ld8 s p
      y = ld8 s q
      if ne x y
        r = 0
        break
      end
    end
  end
  ret r
endfn

; position of ':' inside token i, or -1
fn colon i:i64 -> i64
  s = static SRC
  a = call tstart i
  n = call tlen i
  r = -1
  for j 0 n
    p = add a j
    c = ld8 s p
    if eq c 58
      if lt r 0
        r = j
      end
    end
  end
  ret r
endfn

fn isnum i:i64 -> i64
  s = static SRC
  a = call tstart i
  n = call tlen i
  c = ld8 s a
  r = 0
  if eq c 45
    if ugt n 1
      a = add a 1
      c = ld8 s a
    end
  end
  if uge c 48
    if ule c 57
      r = 1
    end
  end
  ret r
endfn

fn num i:i64 -> i64 !os
  s = static SRC
  a = call tstart i
  n = call tlen i
  e = add a n
  neg = 0
  c = ld8 s a
  if eq c 45
    neg = 1
    a = add a 1
  end
  hx = 0
  p1 = add a 1
  if ult p1 e
    c = ld8 s a
    c2 = ld8 s p1
    if eq c 48
      if eq c2 120
        hx = 1
        a = add a 2
      end
    end
  end
  base = 10
  if ne hx 0
    base = 16
  end
  v = 0
  while ult a e
    c = ld8 s a
    d = 99
    if uge c 48
      if ule c 57
        d = sub c 48
      end
    end
    if ne hx 0
      if uge c 97
        if ule c 102
          d = sub c 87
        end
      end
      if uge c 65
        if ule c 70
          d = sub c 55
        end
      end
    end
    if uge d base
      call die 3
    end
    v = mul v base
    v = add v d
    a = add a 1
  end
  if ne neg 0
    v = sub 0 v
  end
  ret v
endfn

; ---------------------------------------------------------------- tables
fn findcon i:i64 -> i64
  c = static CON
  a = call tstart i
  n = call tlen i
  k = call vget VNCON
  r = -1
  for j 0 k
    b = mul j 3
    o = ld64 c b
    b = add b 1
    m = ld64 c b
    q = call same a n o m
    if ne q 0
      r = j
    end
  end
  ret r
endfn

; value of a number or constant token
fn cval i:i64 -> i64 !os
  r = 0
  q = call isnum i
  if ne q 0
    r = call num i
  else
    j = call findcon i
    if lt j 0
      call die 4
    end
    c = static CON
    b = mul j 3
    b = add b 2
    r = ld64 c b
  end
  ret r
endfn

fn findfn a:i64 n:i64 -> i64
  f = static FNT
  k = call vget VNFN
  r = -1
  for j 0 k
    b = mul j 12
    o = ld64 f b
    b = add b 1
    m = ld64 f b
    q = call same a n o m
    if ne q 0
      r = j
    end
  end
  ret r
endfn

fn fget j:i64 f_:i64 -> i64
  f = static FNT
  b = mul j 12
  b = add b f_
  r = ld64 f b
  ret r
endfn

fn fset j:i64 f_:i64 x:i64
  f = static FNT
  b = mul j 12
  b = add b f_
  st64 f b x
endfn

fn findsta i:i64 -> i64
  c = static STA
  a = call tstart i
  n = call tlen i
  k = call vget VNSTA
  r = -1
  for j 0 k
    b = mul j 4
    o = ld64 c b
    b = add b 1
    m = ld64 c b
    q = call same a n o m
    if ne q 0
      r = j
    end
  end
  ret r
endfn

; capability name (packed) -> its bit
fn capbit pv:i64 -> i64 !os
  if lt pv 0
    call die 5
  end
  c = static CAP
  k = call vget VNCAP
  r = -1
  for j 0 k
    x = ld64 c j
    if eq x pv
      r = j
    end
  end
  if lt r 0
    if uge k 63
      call die 5
    end
    st64 c k pv
    r = k
    k = add k 1
    call vset VNCAP k
  end
  r = shl 1 r
  ret r
endfn

; ---------------------------------------------------------------- locals: [name off, name len, slot, type]
fn findloc i:i64 -> i64
  l = static LOC
  a = call tstart i
  n = call tlen i
  j = call vget VNLOC
  r = -1
  while ugt j 0
    j = sub j 1
    b = mul j 4
    o = ld64 l b
    b = add b 1
    m = ld64 l b
    q = call same a n o m
    if ne q 0
      r = j
      break
    end
  end
  ret r
endfn

fn lget j:i64 f_:i64 -> i64
  l = static LOC
  b = mul j 4
  b = add b f_
  r = ld64 l b
  ret r
endfn

fn declare a:i64 n:i64 ty:i64 -> i64 !os
  k = call vget VNLOC
  if uge k 2000
    call die 6
  end
  l = static LOC
  b = mul k 4
  st64 l b a
  b = add b 1
  st64 l b n
  b = add b 1
  s = call vget VNSLOT
  st64 l b s
  b = add b 1
  st64 l b ty
  ns = add s 1
  if ne ty 0
    ns = add s 2
  end
  call vset VNSLOT ns
  k = add k 1
  call vset VNLOC k
  ret s
endfn

; slot of name token i as type ty (0 int, 1 buf), declaring it when new
fn target i:i64 ty:i64 -> i64 !os
  j = call findloc i
  r = 0
  if lt j 0
    a = call tstart i
    n = call tlen i
    r = call declare a n ty
  else
    t = call lget j 3
    if ne t ty
      call die 7
    end
    r = call lget j 2
  end
  ret r
endfn

fn bufslot i:i64 -> i64 !os
  j = call findloc i
  if lt j 0
    call die 8
  end
  t = call lget j 3
  if eq t 0
    call die 9
  end
  r = call lget j 2
  ret r
endfn

; ---------------------------------------------------------------- machine code
fn e1 x:i64
  o = static OUT
  n = call vget VCODE
  st8 o n x
  n = add n 1
  call vset VCODE n
endfn

fn e4 x:i64
  call e1 x
  y = shr x 8
  call e1 y
  y = shr x 16
  call e1 y
  y = shr x 24
  call e1 y
endfn

fn e8 x:i64
  call e4 x
  y = shr x 32
  call e4 y
endfn

fn e3 a:i64 b:i64 c:i64
  call e1 a
  call e1 b
  call e1 c
endfn

fn put16 at:i64 x:i64
  o = static OUT
  w = slice o at 2
  st16 w 0 x
endfn

fn put32 at:i64 x:i64
  o = static OUT
  w = slice o at 4
  st32 w 0 x
endfn

fn put64 at:i64 x:i64
  o = static OUT
  w = slice o at 8
  st64 w 0 x
endfn

fn here -> i64
  r = call vget VCODE
  ret r
endfn

; mov reg, [rbp - 8*(slot+1)]   (op 0x8B load, 0x89 store)
fn slotop op:i64 reg:i64 slot:i64
  rx = 72
  if uge reg 8
    rx = 76
  end
  call e1 rx
  call e1 op
  r7 = and reg 7
  m = shl r7 3
  m = or m 133
  call e1 m
  d = add slot 1
  d = mul d -8
  call e4 d
endfn

fn ldslot reg:i64 slot:i64
  call slotop 139 reg slot
endfn

fn stslot reg:i64 slot:i64
  call slotop 137 reg slot
endfn

fn ldimm reg:i64 x:i64
  rx = 72
  if uge reg 8
    rx = 73
  end
  call e1 rx
  r7 = and reg 7
  r7 = or r7 184
  call e1 r7
  call e8 x
endfn

; integer operand token i -> register
fn opnd i:i64 reg:i64 !os
  j = call findloc i
  if ge j 0
    t = call lget j 3
    if ne t 0
      call die 10
    end
    s = call lget j 2
    call ldslot reg s
  else
    x = call cval i
    call ldimm reg x
  end
endfn

; condition token -> second byte of the near jcc (0x80 | cc)
fn ccode i:i64 -> i64 !os
  v = call tv i
  r = 0
  if eq v K_EQ
    r = 132
  end
  if eq v K_NE
    r = 133
  end
  if eq v K_LT
    r = 140
  end
  if eq v K_GE
    r = 141
  end
  if eq v K_LE
    r = 142
  end
  if eq v K_GT
    r = 143
  end
  if eq v K_ULT
    r = 130
  end
  if eq v K_UGE
    r = 131
  end
  if eq v K_ULE
    r = 134
  end
  if eq v K_UGT
    r = 135
  end
  if eq r 0
    call die 11
  end
  ret r
endfn

; cmp a, b   (tokens) -> flags
fn cmpab ia:i64 ib:i64 !os
  call opnd ia 0
  call opnd ib 1
  call e3 72 57 200
endfn

; near jcc with a 32-bit hole; returns the hole's position
fn jccnear c:i64 -> i64
  call e1 15
  call e1 c
  p = call here
  call e4 0
  ret p
endfn

fn jmpnear -> i64
  call e1 233
  p = call here
  call e4 0
  ret p
endfn

fn patch at:i64 to:i64
  d = add at 4
  d = sub to d
  call put32 at d
endfn

; skip the following ud2 when near-cc c holds, else trap
fn skipud c:i64
  s = and c 15
  s = or s 112
  call e1 s
  call e1 2
  call e1 15
  call e1 11
endfn

fn ud2
  call e1 15
  call e1 11
endfn

; ---------------------------------------------------------------- blocks: [kind, nloc, a, b, c, d]  kinds 1 if 2 else 3 loop 4 for
fn bget j:i64 f_:i64 -> i64
  l = static BLK
  b = mul j 6
  b = add b f_
  r = ld64 l b
  ret r
endfn

fn bset j:i64 f_:i64 x:i64
  l = static BLK
  b = mul j 6
  b = add b f_
  st64 l b x
endfn

fn bpush kind:i64 a:i64 -> i64 !os
  k = call vget VNBLK
  if uge k 200
    call die 12
  end
  call bset k 0 kind
  nl = call vget VNLOC
  call bset k 1 nl
  call bset k 2 a
  call bset k 3 0
  k1 = add k 1
  call vset VNBLK k1
  ret k
endfn

; innermost loop block, or -1
fn innerloop -> i64
  j = call vget VNBLK
  r = -1
  while ugt j 0
    j = sub j 1
    k = call bget j 0
    if uge k 3
      r = j
      break
    end
  end
  ret r
endfn

fn addbrk blk:i64 at:i64 !os
  l = static BRK
  k = call vget VNBRK
  if uge k 16000
    call die 13
  end
  b = mul k 2
  st64 l b blk
  b = add b 1
  st64 l b at
  k = add k 1
  call vset VNBRK k
endfn

fn patchbrk blk:i64 to:i64
  l = static BRK
  k = call vget VNBRK
  while ugt k 0
    j = sub k 1
    b = mul j 2
    x = ld64 l b
    if ne x blk
      break
    end
    b = add b 1
    at = ld64 l b
    call patch at to
    k = j
  end
  call vset VNBRK k
endfn

fn addcfx at:i64 fi:i64 !os
  l = static CFX
  k = call vget VNCFX
  if uge k 64000
    call die 14
  end
  b = mul k 2
  st64 l b at
  b = add b 1
  st64 l b fi
  k = add k 1
  call vset VNCFX k
endfn

fn argreg j:i64 -> i64
  r = 9
  if eq j 0
    r = 7
  end
  if eq j 1
    r = 6
  end
  if eq j 2
    r = 2
  end
  if eq j 3
    r = 1
  end
  if eq j 4
    r = 8
  end
  ret r
endfn

fn sysreg j:i64 -> i64
  r = call argreg j
  if eq j 3
    r = 10
  end
  ret r
endfn

; ---------------------------------------------------------------- pass 1: signatures, constants, statics
; `isr` / `esr` in a signature mark an interrupt function (field 8 of the function table): 1 if token i was one
fn sigqual k:i64 i:i64 -> i64
  v = call tv i
  q = 0
  if eq v K_ISR
    q = 1
  end
  if eq v K_ESR
    q = 2
  end
  if ne q 0
    call fset k 8 q
  end
  r = 0
  if ne q 0
    r = 1
  end
  ret r
endfn

; an interrupt function takes no arguments and returns nothing
fn sigqualchk k:i64 np:i64 rt:i64 !os
  q = call fget k 8
  if ne q 0
    if ne np 0
      call die 95
    end
    if ne rt 0
      call die 95
    end
  end
endfn

fn sig1 !os
  s = static SRC
  nt = call vget VNTOK
  if ult nt 2
    call die 20
  end
  k = call vget VNFN
  if uge k 8000
    call die 21
  end
  a = call tstart 1
  n = call tlen 1
  ex = call findfn a n
  if ge ex 0
    call die 22
  end
  call fset k 0 a
  call fset k 1 n
  call fset k 2 -1
  np = 0
  pt = 0
  rt = 0
  cp = 0
  sl = 0
  i = 2
  while ult i nt
    ta = call tstart i
    tn = call tlen i
    c0 = ld8 s ta
    ex = call sigqual k i
    if ne ex 0
      i = add i 1
      cont
    end
    if eq c0 33
      a1 = add ta 1
      n1 = sub tn 1
      pv = call pack a1 n1
      bt = call capbit pv
      cp = or cp bt
    else
      v = call tv i
      if eq v K_ARROW
        i = add i 1
        v = call tv i
        if eq v K_I64
          rt = 1
        else
          if ne v K_VOID
            call die 23
          end
        end
      else
        col = call colon i
        if lt col 0
          call die 24
        end
        ca = add ta col
        ca = add ca 1
        cn = sub tn col
        cn = sub cn 1
        pv = call pack ca cn
        if eq pv K_BUF
          bt = shl 1 np
          pt = or pt bt
          sl = add sl 2
        else
          if ne pv K_I64
            call die 25
          end
          sl = add sl 1
        end
        np = add np 1
      end
    end
    i = add i 1
  end
  if ugt sl 6
    call die 26
  end
  call sigqualchk k np rt
  call fset k 3 np
  call fset k 4 pt
  call fset k 5 rt
  call fset k 6 cp
  call fset k 7 sl
  k = add k 1
  call vset VNFN k
endfn

fn const1 !os
  nt = call vget VNTOK
  if ne nt 3
    call die 27
  end
  k = call vget VNCON
  if uge k 16000
    call die 28
  end
  x = call cval 2
  c = static CON
  b = mul k 3
  a = call tstart 1
  st64 c b a
  b = add b 1
  n = call tlen 1
  st64 c b n
  b = add b 1
  st64 c b x
  k = add k 1
  call vset VNCON k
endfn

fn static1 mm:i64 !os
  nt = call vget VNTOK
  if ne mm 0
    call mmio1
    ret
  end
  if ne nt 3
    call die 29
  end
  k = call vget VNSTA
  if uge k 2000
    call die 30
  end
  x = call cval 2
  if eq x 0
    call die 31
  end
  if ugt x 0x40000000
    call die 31
  end
  ad = call vget VDATA
  c = static STA
  b = mul k 4
  a = call tstart 1
  st64 c b a
  b = add b 1
  n = call tlen 1
  st64 c b n
  b = add b 1
  st64 c b ad
  b = add b 1
  st64 c b x
  ad = add ad x
  ad = add ad 15
  ad = and ad -16
  call vset VDATA ad
  k = add k 1
  call vset VNSTA k
endfn

; ---------------------------------------------------------------- pass 2: functions
fn beginfn !os
  inf = call vget VINFN
  if ne inf 0
    call die 32
  end
  a = call tstart 1
  n = call tlen 1
  fi = call findfn a n
  call vset VCURFN fi
  h = call here
  call fset fi 2 h
  call vset VNLOC 0
  call vset VNSLOT 0
  call vset VNBLK 0
  call vset VLAST 0
  call vset VINFN 1
  fk = call fget fi 8
  if ne fk 0
    if eq fk 1
      call e1 106
      call e1 0
    end
    call e1 80
    call e1 81
    call e1 82
    call e1 83
    call e1 85
    call e1 86
    call e1 87
    for j 0 8
      call e1 65
      x = add 80 j
      call e1 x
    end
  end
  call e1 85
  call e3 72 137 229
  call e3 72 129 236
  fp = call here
  call vset VFRAME fp
  call e4 0
  ; stack check: cmp rsp, [DATAVA] ; jae ok ; ud2
  db = call vget VDBASE
  call abs32op 72 59 36 37 5 db
  call skipud 131
  s = static SRC
  nt = call vget VNTOK
  rg = 0
  for i 2 nt
    col = call colon i
    if ge col 0
      ta = call tstart i
      tn = call tlen i
      ca = add ta col
      ca = add ca 1
      cn = sub tn col
      cn = sub cn 1
      pv = call pack ca cn
      ty = 0
      if eq pv K_BUF
        ty = 1
      end
      sl = call declare ta col ty
      r = call argreg rg
      call stslot r sl
      rg = add rg 1
      if ne ty 0
        r = call argreg rg
        sl = add sl 1
        call stslot r sl
        rg = add rg 1
      end
    end
  end
endfn

; REX opcode of a memory operand at address a: `abs32` (modrm 4, sib 37, disp32) normally; for target user, which
; lives above 4 GiB, rip-relative (modrm rm, disp32 from the end of the instruction).
fn abs32op rex:i64 op:i64 modrm:i64 sib:i64 rm:i64 a:i64
  u = call vget VUSER
  call e1 rex
  call e1 op
  if eq u 0
    call e1 modrm
    call e1 sib
    call e4 a
  else
    m = and modrm 56
    m = or m rm
    call e1 m
    h = call here
    cb = call vget VCBASE
    n = add cb h
    n = add n 4
    d = sub a n
    call e4 d
  end
endfn

; function epilogue: leave; ret, or for an interrupt function restore every register and iretq
fn emitret
  fi = call vget VCURFN
  fk = call fget fi 8
  call e1 201
  if eq fk 0
    call e1 195
  else
    for j 0 8
      call e1 65
      x = sub 95 j
      call e1 x
    end
    call e1 95
    call e1 94
    call e1 93
    call e1 91
    call e1 90
    call e1 89
    call e1 88
    call e1 72
    call e3 131 196 8
    call e1 72
    call e1 207
  end
endfn

fn endfn_ !os
  inf = call vget VINFN
  if eq inf 0
    call die 33
  end
  nb = call vget VNBLK
  if ne nb 0
    call die 34
  end
  fi = call vget VCURFN
  rt = call fget fi 5
  la = call vget VLAST
  if ne rt 0
    if eq la 0
      call die 35
    end
  end
  call emitret
  ns = call vget VNSLOT
  sz = mul ns 8
  sz = add sz 15
  sz = and sz -16
  fp = call vget VFRAME
  call put32 fp sz
  call vset VINFN 0
endfn

; load the call or syscall arguments starting at token i into the argument registers; sys: syscall registers
fn loadargs i:i64 nt:i64 sys:i64 pt:i64 !os
  rg = 0
  aj = 0
  for k i nt
    isb = 0
    if eq sys 0
      x = shr pt aj
      isb = and x 1
    else
      j = call findloc k
      if ge j 0
        isb = call lget j 3
      end
    end
    if ugt rg 5
      call die 40
    end
    r = call argreg rg
    if ne sys 0
      r = call sysreg rg
    end
    if ne isb 0
      sl = call bufslot k
      call ldslot r sl
      rg = add rg 1
      if ugt rg 5
        call die 40
      end
      r = call argreg rg
      if ne sys 0
        r = call sysreg rg
      end
      sl = add sl 1
      call ldslot r sl
    else
      call opnd k r
    end
    rg = add rg 1
    aj = add aj 1
  end
endfn

; call at token i (the callee name); returns callee index
fn docall i:i64 -> i64 !os
  nt = call vget VNTOK
  a = call tstart i
  n = call tlen i
  fi = call findfn a n
  if lt fi 0
    call die 41
  end
  fk = call fget fi 8
  if ne fk 0
    call die 96
  end
  np = call fget fi 3
  i1 = add i 1
  na = sub nt i1
  if ne na np
    call die 42
  end
  cf = call vget VCURFN
  mycap = call fget cf 6
  ccap = call fget fi 6
  x = and ccap mycap
  if ne x ccap
    call die 43
  end
  pt = call fget fi 4
  call loadargs i1 nt 0 pt
  call e1 232
  h = call here
  call addcfx h fi
  call e4 0
  ret fi
endfn

fn needcap pv:i64 !os
  cf = call vget VCURFN
  mycap = call fget cf 6
  ob = call capbit pv
  x = and mycap ob
  if eq x 0
    call die 45
  end
endfn

; x = inb|inw|inl PORT   (needs !hw)
fn portin v:i64 !os
  nt = call vget VNTOK
  if ne nt 4
    call die 46
  end
  call needcap K_HW
  call opnd 3 2
  if eq v K_INB
    call e1 236
    call e3 15 182 192
  end
  if eq v K_INW
    call e1 102
    call e1 237
    call e3 15 183 192
  end
  if eq v K_INL
    call e1 237
  end
  d = call target 0 0
  call stslot 0 d
endfn

; outb|outw|outl PORT VALUE   (needs !hw)
fn portout v:i64 !os
  nt = call vget VNTOK
  if ne nt 3
    call die 47
  end
  call needcap K_HW
  call opnd 1 2
  call opnd 2 0
  if eq v K_OUTB
    call e1 238
  end
  if eq v K_OUTW
    call e1 102
    call e1 239
  end
  if eq v K_OUTL
    call e1 239
  end
endfn

; cli sti hlt (need !hw), pause fence; 1 if v was one of them
fn sysop v:i64 -> i64 !os
  r = 1
  if eq v K_CLI
    call needcap K_HW
    call e1 250
  else
    if eq v K_STI
      call needcap K_HW
      call e1 251
    else
      if eq v K_HLT
        call needcap K_HW
        call e1 244
      else
        if eq v K_PAUSE
          call e1 243
          call e1 144
        else
          if eq v K_FENCE
            call e3 15 174 240
          else
            r = 0
          end
        end
      end
    end
  end
  ret r
endfn

fn dosys i:i64 !os
  bare = call vget VBARE
  if ne bare 0
    call die 48
  end
  cf = call vget VCURFN
  mycap = call fget cf 6
  ob = call capbit K_OS
  x = and mycap ob
  if eq x 0
    call die 44
  end
  nt = call vget VNTOK
  call opnd i 0
  i1 = add i 1
  call loadargs i1 nt 1 0
  u = call vget VUSER
  if eq u 0
    call e1 15
    call e1 5
  else
    ; NeOS user programs enter the kernel with int 0x80 (same registers as the Linux syscall form)
    call e1 205
    call e1 128
  end
endfn

; bounds check for an element access: rcx = index (from token ii), rax = ptr of buf slot sl; width shift k
; x = OP ...  kernel hardware value forms (all need !hw); 1 if v was one of them
fn hwval v:i64 nt:i64 -> i64 !os
  r = 0
  crn = -1
  if eq v K_CR0
    crn = 0xc0
  end
  if eq v K_CR2
    crn = 0xd0
  end
  if eq v K_CR3
    crn = 0xd8
  end
  if eq v K_CR4
    crn = 0xe0
  end
  if ne crn -1
    if ne nt 3
      call die 98
    end
    call needcap K_HW
    call e3 15 32 crn
    d = call target 0 0
    call stslot 0 d
    r = 1
  end
  if eq v K_RDMSR
    if ne nt 4
      call die 98
    end
    call needcap K_HW
    call opnd 3 1
    call e1 15
    call e1 50
    call e1 72
    call e3 193 226 32
    call e3 72 9 208
    d = call target 0 0
    call stslot 0 d
    r = 1
  end
  if eq v K_CPUID
    if ne nt 5
      call die 98
    end
    call needcap K_HW
    call opnd 3 0
    call e1 49
    call e1 201
    call e1 15
    call e1 162
    call e1 82
    call e1 81
    call e1 83
    call e1 80
    call opnd 4 1
    call e3 131 225 3
    call e1 72
    call e3 139 4 204
    call e1 72
    call e3 131 196 32
    d = call target 0 0
    call stslot 0 d
    r = 1
  end
  if eq v K_FNADDR
    if ne nt 4
      call die 98
    end
    call needcap K_HW
    a = call tstart 3
    n = call tlen 3
    fi = call findfn a n
    if lt fi 0
      call die 41
    end
    call e3 72 141 5
    h = call here
    call addcfx h fi
    call e4 0
    d = call target 0 0
    call stslot 0 d
    r = 1
  end
  if eq v K_ADDR
    if ne nt 4
      call die 98
    end
    call needcap K_HW
    sl = call bufslot 3
    call ldslot 0 sl
    d = call target 0 0
    call stslot 0 d
    r = 1
  end
  if eq v K_PHYS
    if ne nt 5
      call die 98
    end
    call needcap K_HW
    call opnd 3 0
    call opnd 4 1
    d = call target 0 1
    call stslot 0 d
    d = add d 1
    call stslot 1 d
    r = 1
  end
  if eq v K_IFRAME
    if ne nt 3
      call die 98
    end
    call needcap K_HW
    cf = call vget VCURFN
    fk = call fget cf 8
    if eq fk 0
      call die 97
    end
    call e1 72
    call e3 141 69 8
    d = call target 0 0
    call stslot 0 d
    r = 1
  end
  if eq v K_RFLAGS
    if ne nt 3
      call die 98
    end
    call needcap K_HW
    call e1 156
    call e1 88
    d = call target 0 0
    call stslot 0 d
    r = 1
  end
  if eq v K_MBINFO
    call mbread v nt 8
    r = 1
  end
  if eq v K_MBMAGIC
    call mbread v nt 16
    r = 1
  end
  if eq v K_DATAEND
    if ne nt 3
      call die 98
    end
    call needcap K_HW
    x = call vget VDATA
    call ldimm 0 x
    d = call target 0 0
    call stslot 0 d
    r = 1
  end
  if eq v K_ALOAD
    call atomic v nt 3
    r = 1
  end
  if eq v K_AADD
    call atomic v nt 3
    r = 1
  end
  if eq v K_AXCHG
    call atomic v nt 3
    r = 1
  end
  if eq v K_ACAS
    call atomic v nt 3
    r = 1
  end
  ret r
endfn

; atomics on 8-byte words of a buf (no capability needed, like the reference language): bounds-checked, trap unless
; the address is 8-byte aligned.  x = aload B I | x = aadd B I V | x = axchg B I V | x = acas B I EXPECT NEW
; and the statement astore B I V.  b is the token of B (3 for the value forms, 1 for astore).
fn atomic v:i64 nt:i64 b:i64 !os
  want = 5
  if eq v K_AADD
    want = 6
  end
  if eq v K_AXCHG
    want = 6
  end
  if eq v K_ACAS
    want = 7
  end
  if eq v K_ASTORE
    want = 4
  end
  if ne nt want
    call die 98
  end
  sl = call bufslot b
  i = add b 1
  call bounds sl i 3
  ; lea rdx, [rax+rcx*8] ; test dl, 7 ; trap unless aligned
  call e1 72
  call e3 141 20 200
  call e3 246 194 7
  call skipud 132
  vt = add b 2
  if eq v K_ALOAD
    call e3 72 139 2
  end
  if eq v K_ASTORE
    call opnd vt 0
    call e3 72 135 2
  end
  if eq v K_AXCHG
    call opnd vt 0
    call e3 72 135 2
  end
  if eq v K_AADD
    call opnd vt 0
    call e1 240
    call e3 72 15 193
    call e1 2
  end
  if eq v K_ACAS
    call opnd vt 0
    nw = add vt 1
    call opnd nw 1
    call e1 240
    call e3 72 15 177
    call e1 10
  end
  if ne v K_ASTORE
    d = call target 0 0
    call stslot 0 d
  end
endfn

; x = mbinfo | mbmagic: what the multiboot loader passed in ebx and eax (saved by the boot code)
fn mbread v:i64 nt:i64 off:i64 !os
  if ne nt 3
    call die 98
  end
  call needcap K_HW
  bare = call vget VBARE
  if eq bare 0
    call die 98
  end
  d = call vget VDBASE
  x = add d off
  call e1 72
  call e3 139 4 37
  call e4 x
  d2 = call target 0 0
  call stslot 0 d2
endfn

; statements: control registers, MSRs, descriptor tables, software interrupts (all need !hw); 1 if v was one
fn hwstmt v:i64 nt:i64 -> i64 !os
  r = 0
  crn = -1
  if eq v K_SETCR0
    crn = 0xc0
  end
  if eq v K_SETCR3
    crn = 0xd8
  end
  if eq v K_SETCR4
    crn = 0xe0
  end
  if ne crn -1
    if ne nt 2
      call die 98
    end
    call needcap K_HW
    call opnd 1 0
    call e3 15 34 crn
    r = 1
  end
  if eq v K_WRMSR
    if ne nt 3
      call die 98
    end
    call needcap K_HW
    call opnd 1 1
    call opnd 2 0
    call e3 72 137 194
    call e3 72 193 234
    call e1 32
    call e1 15
    call e1 48
    r = 1
  end
  ld = 0
  if eq v K_LIDT
    ld = 28
  end
  if eq v K_LGDT
    ld = 20
  end
  if ne ld 0
    if ne nt 2
      call die 98
    end
    call needcap K_HW
    sl = call bufslot 1
    call ldslot 0 sl
    l1 = add sl 1
    call ldslot 1 l1
    call e3 72 255 201
    call e1 72
    call e3 131 236 16
    call e1 72
    call e3 137 68 36
    call e1 2
    call e1 102
    call e3 137 12 36
    call e1 15
    call e3 1 ld 36
    call e1 72
    call e3 131 196 16
    r = 1
  end
  if eq v K_LTR
    if ne nt 2
      call die 98
    end
    call needcap K_HW
    call opnd 1 0
    call e3 15 0 216
    r = 1
  end
  if eq v K_INVLPG
    if ne nt 2
      call die 98
    end
    call needcap K_HW
    call opnd 1 0
    call e3 15 1 56
    r = 1
  end
  if eq v K_INT3
    if ne nt 1
      call die 98
    end
    call needcap K_HW
    call e1 204
    r = 1
  end
  if eq v K_INT
    if ne nt 2
      call die 98
    end
    call needcap K_HW
    x = call cval 1
    call e1 205
    call e1 x
    r = 1
  end
  if eq v K_ASTORE
    call atomic v nt 1
    r = 1
  end
  ret r
endfn

fn bounds sl:i64 ii:i64 k:i64 !os
  call opnd ii 1
  l1 = add sl 1
  call ldslot 0 l1
  if ne k 0
    call e3 72 193 232
    call e1 k
  end
  call e3 72 57 193
  call skipud 130
  call ldslot 0 sl
endfn

fn wshift v:i64 -> i64
  r = 0
  if eq v K_LD16
    r = 1
  end
  if eq v K_LD32
    r = 2
  end
  if eq v K_LD64
    r = 3
  end
  if eq v K_ST16
    r = 1
  end
  if eq v K_ST32
    r = 2
  end
  if eq v K_ST64
    r = 3
  end
  ret r
endfn

; rax = rax OP rcx for binary ALU keyword v; 0 if v is not one
fn binop v:i64 -> i64
  r = 1
  if eq v K_ADD
    call e3 72 1 200
  else
  if eq v K_SUB
    call e3 72 41 200
  else
  if eq v K_AND
    call e3 72 33 200
  else
  if eq v K_OR
    call e3 72 9 200
  else
  if eq v K_XOR
    call e3 72 49 200
  else
  if eq v K_MUL
    call e1 72
    call e3 15 175 193
  else
  if eq v K_SHL
    call e3 72 211 224
  else
  if eq v K_SHR
    call e3 72 211 232
  else
  if eq v K_SAR
    call e3 72 211 248
  else
  if eq v K_ROTL
    call e3 72 211 192
  else
  if eq v K_ROTR
    call e3 72 211 200
  else
  if eq v K_ROTL32
    call e1 211
    call e1 192
  else
  if eq v K_ROTR32
    call e1 211
    call e1 200
  else
    r = call divop v
  end
  end
  end
  end
  end
  end
  end
  end
  end
  end
  end
  end
  end
  ret r
endfn

fn divop v:i64 -> i64
  r = 1
  sg = 0
  if eq v K_DIV
    sg = 1
  end
  if eq v K_REM
    sg = 1
  end
  un = 0
  if eq v K_UDIV
    un = 1
  end
  if eq v K_UREM
    un = 1
  end
  if eq sg 0
    if eq un 0
      r = 0
    end
  end
  if ne r 0
    call e3 72 133 201
    call skipud 133
    if ne sg 0
      ; cmp rcx, -1 ; jne gen ; (div: neg rax | rem: xor eax,eax) ; jmp done ; gen: cqo ; idiv rcx ; [rem: mov rax, rdx]
      call e3 72 131 249
      call e1 255
      call e1 117
      call e1 5
      if eq v K_DIV
        call e3 72 247 216
      else
        call e3 49 192 144
      end
      call e1 235
      if eq v K_DIV
        call e1 5
      else
        call e1 8
      end
      call e1 72
      call e1 153
      call e3 72 247 249
      if eq v K_REM
        call e3 72 137 208
      end
    else
      call e1 49
      call e1 210
      call e3 72 247 241
      if eq v K_UREM
        call e3 72 137 208
      end
    end
  end
  ret r
endfn

fn unop v:i64 -> i64
  r = 1
  if eq v K_BSWAP32
    call e1 15
    call e1 200
  else
    if eq v K_BSWAP64
      call e3 72 15 200
    else
      if eq v K_POPCNT
        call e1 243
        call e1 72
        call e3 15 184 192
      else
        r = 0
      end
    end
  end
  ret r
endfn

; x = ...  statements
fn assign !os
  nt = call vget VNTOK
  v = call tv 2
  done = 0
  if eq v K_CALL
    fi = call docall 3
    rt = call fget fi 5
    if eq rt 0
      call die 50
    end
    d = call target 0 0
    call stslot 0 d
    done = 1
  end
  if eq v K_SYSCALL
    call dosys 3
    d = call target 0 0
    call stslot 0 d
    done = 1
  end
  if eq v K_LEN
    sl = call bufslot 3
    sl = add sl 1
    call ldslot 0 sl
    d = call target 0 0
    call stslot 0 d
    done = 1
  end
  if eq v K_SLICE
    if ne nt 6
      call die 51
    end
    sl = call bufslot 3
    call opnd 4 1
    call opnd 5 2
    l1 = add sl 1
    call ldslot 0 l1
    call e3 72 57 193
    call skipud 134
    call e3 72 41 200
    call e3 72 57 194
    call skipud 134
    call ldslot 0 sl
    call e3 72 1 200
    d = call target 0 1
    call stslot 0 d
    d = add d 1
    call stslot 2 d
    done = 1
  end
  isst = 0
  if eq v K_STATIC
    isst = 1
  end
  if eq v K_MMIO
    isst = 2
  end
  if ne isst 0
    j = call findsta 3
    if lt j 0
      call die 52
    end
    mk = static MKIND
    kind = ld8 mk j
    kind = add kind 1
    if ne kind isst
      call die 52
    end
    if eq isst 2
      call needcap K_HW
    end
    c = static STA
    b = mul j 4
    b = add b 2
    ad = ld64 c b
    b = add b 1
    sz = ld64 c b
    call ldimm 0 ad
    d = call target 0 1
    call stslot 0 d
    call ldimm 0 sz
    d = add d 1
    call stslot 0 d
    done = 1
  end
  if eq v K_INB
    call portin v
    done = 1
  end
  if eq v K_INW
    call portin v
    done = 1
  end
  if eq v K_INL
    call portin v
    done = 1
  end
  if eq v K_RDTSC
    if ne nt 3
      call die 49
    end
    call needcap K_HW
    call e1 15
    call e1 49
    call e1 72
    call e3 193 226 32
    call e3 72 9 208
    d = call target 0 0
    call stslot 0 d
    done = 1
  end
  if eq done 0
    done = call hwval v nt
  end
  if eq done 0
    k = call wshift v
    isld = 0
    if eq v K_LD8
      isld = 1
    end
    if ne k 0
      if ne v K_ST16
        if ne v K_ST32
          if ne v K_ST64
            isld = 1
          end
        end
      end
    end
    if ne isld 0
      if ne nt 5
        call die 53
      end
      sl = call bufslot 3
      call bounds sl 4 k
      if eq k 0
        call e1 15
        call e3 182 4 8
      end
      if eq k 1
        call e1 15
        call e3 183 4 72
      end
      if eq k 2
        call e3 139 4 136
      end
      if eq k 3
        call e1 72
        call e3 139 4 200
      end
      d = call target 0 0
      call stslot 0 d
      done = 1
    end
  end
  if eq done 0
    if eq nt 5
      call opnd 3 0
      call opnd 4 1
      ok = call binop v
      if eq ok 0
        call die 54
      end
      d = call target 0 0
      call stslot 0 d
      done = 1
    end
  end
  if eq done 0
    if eq nt 4
      call opnd 3 0
      ok = call unop v
      if eq ok 0
        call die 55
      end
      d = call target 0 0
      call stslot 0 d
      done = 1
    end
  end
  if eq done 0
    if ne nt 3
      call die 56
    end
    j = call findloc 2
    if ge j 0
      t = call lget j 3
      if ne t 0
        call die 57
      end
    end
    call opnd 2 0
    d = call target 0 0
    call stslot 0 d
  end
endfn

fn store v:i64 !os
  nt = call vget VNTOK
  if ne nt 4
    call die 58
  end
  k = call wshift v
  call opnd 3 2
  sl = call bufslot 1
  call bounds sl 2 k
  if eq k 0
    call e3 136 20 8
  end
  if eq k 1
    call e1 102
    call e3 137 20 72
  end
  if eq k 2
    call e3 137 20 136
  end
  if eq k 3
    call e1 72
    call e3 137 20 200
  end
endfn

fn blockend !os
  k = call vget VNBLK
  if eq k 0
    call die 60
  end
  k = sub k 1
  kind = call bget k 0
  a = call bget k 2
  h = call here
  if ule kind 2
    call patch a h
  end
  if uge kind 3
    if eq kind 4
      sl = call bget k 3
      st_ = call bget k 4
      call ldslot 0 sl
      call ldimm 1 st_
      call e3 72 1 200
      call stslot 0 sl
    end
    call e1 233
    h = call here
    h = add h 4
    d = sub a h
    call e4 d
    h = call here
    call patchbrk k h
  end
  nl = call bget k 1
  call vset VNLOC nl
  call vset VNBLK k
endfn

fn stmt !os
  nt = call vget VNTOK
  v = call tv 0
  last = 0
  h = 0
  if ugt nt 1
    v1 = call tv 1
    if eq v1 K_ASSIGN
      call assign
      h = 1
    end
  end
  if eq h 0
    if eq v K_RET
      fi = call vget VCURFN
      rt = call fget fi 5
      if eq nt 2
        if eq rt 0
          call die 61
        end
        call opnd 1 0
      else
        if ne rt 0
          call die 62
        end
      end
      call emitret
      last = 1
      h = 1
    end
  end
  if eq h 0
    if eq v K_TRAP
      call ud2
      last = 1
      h = 1
    end
  end
  if eq h 0
    if eq v K_IF
      if ne nt 4
        call die 63
      end
      call cmpab 2 3
      c = call ccode 1
      c = xor c 1
      p = call jccnear c
      x = call bpush 1 p
      h = 1
    end
  end
  if eq h 0
    if eq v K_ELSE
      k = call vget VNBLK
      if eq k 0
        call die 64
      end
      k = sub k 1
      kind = call bget k 0
      if ne kind 1
        call die 64
      end
      p = call jmpnear
      a = call bget k 2
      hh = call here
      call patch a hh
      call bset k 0 2
      call bset k 2 p
      nl = call bget k 1
      call vset VNLOC nl
      h = 1
    end
  end
  if eq h 0
    if eq v K_END
      call blockend
      h = 1
    end
  end
  if eq h 0
    if eq v K_LOOP
      hh = call here
      x = call bpush 3 hh
      h = 1
    end
  end
  if eq h 0
    if eq v K_WHILE
      if ne nt 4
        call die 65
      end
      hh = call here
      b = call bpush 3 hh
      call cmpab 2 3
      c = call ccode 1
      c = xor c 1
      p = call jccnear c
      call addbrk b p
      h = 1
    end
  end
  if eq h 0
    if eq v K_FOR
      if ult nt 4
        call die 66
      end
      if ugt nt 5
        call die 66
      end
      call opnd 2 0
      sl = call target 1 0
      call stslot 0 sl
      stp = 1
      if eq nt 5
        stp = call cval 4
      end
      hh = call here
      b = call bpush 4 hh
      call bset b 3 sl
      call bset b 4 stp
      call ldslot 0 sl
      call opnd 3 1
      call e3 72 57 200
      p = call jccnear 131
      call addbrk b p
      h = 1
    end
  end
  if eq h 0
    if eq v K_BREAK
      b = call innerloop
      if lt b 0
        call die 67
      end
      p = call jmpnear
      call addbrk b p
      h = 1
    end
  end
  if eq h 0
    if eq v K_CONT
      b = call innerloop
      if lt b 0
        call die 68
      end
      kind = call bget b 0
      if ne kind 3
        call die 68
      end
      a = call bget b 2
      call e1 233
      hh = call here
      hh = add hh 4
      d = sub a hh
      call e4 d
      h = 1
    end
  end
  if eq h 0
    if eq v K_ASSERT
      if ne nt 4
        call die 69
      end
      call cmpab 2 3
      c = call ccode 1
      call skipud c
      h = 1
    end
  end
  if eq h 0
    if eq v K_CALL
      fi = call docall 1
      h = 1
    end
  end
  if eq h 0
    if eq v K_SYSCALL
      call dosys 1
      h = 1
    end
  end
  if eq h 0
    if eq v K_OUTB
      call portout v
      h = 1
    end
    if eq v K_OUTW
      call portout v
      h = 1
    end
    if eq v K_OUTL
      call portout v
      h = 1
    end
  end
  if eq h 0
    if eq nt 1
      h = call sysop v
    end
  end
  if eq h 0
    h = call hwstmt v nt
  end
  if eq h 0
    if eq v K_ST8
      call store v
      h = 1
    end
  end
  if eq h 0
    k = call wshift v
    if ne k 0
      call store v
      h = 1
    end
  end
  if eq h 0
    call die 70
  end
  nb = call vget VNBLK
  if ne nb 0
    last = 0
  end
  call vset VLAST last
endfn

; ---------------------------------------------------------------- driver
fn readall !os
  s = static SRC
  p = 0
  loop
    room = sub 8388608 p
    if eq room 0
      call die 80
    end
    w = slice s p room
    r = syscall 0 0 w
    if lt r 0
      call die 81
    end
    if eq r 0
      break
    end
    p = add p r
  end
  call vset VSRCLEN p
endfn

fn rewind
  call vset VPOS 0
  call vset VLINE 0
endfn

; mmio NAME BASE SIZE: a buf over device memory at a fixed physical address
fn mmio1 !os
  mk = static MKIND
  c = static STA
  nt = call vget VNTOK
  if ne nt 4
    call die 29
  end
  k = call vget VNSTA
  if uge k 2000
    call die 30
  end
  ba = call cval 2
  x = call cval 3
  if eq x 0
    call die 31
  end
  if ugt x 0x40000000
    call die 31
  end
  b = mul k 4
  a = call tstart 1
  st64 c b a
  b = add b 1
  n = call tlen 1
  st64 c b n
  b = add b 1
  st64 c b ba
  b = add b 1
  st64 c b x
  st8 mk k 1
  k = add k 1
  call vset VNSTA k
endfn

; target bare: a bootable kernel image instead of a Linux program
fn target1 !os
  nt = call vget VNTOK
  if ne nt 2
    call die 85
  end
  v = call tv 1
  isu = 0
  if eq v K_USER
    isu = 1
    v = K_BARE
  end
  if ne v K_BARE
    call die 85
  end
  k = call vget VNSTA
  f = call vget VNFN
  k = or k f
  if ne k 0
    call die 86
  end
  if ne isu 0
    call vset VUSER 1
    call vset VCBASE UBASE
    call vset VDBASE UDATA
    x = add UDATA 16
    call vset VDATA x
    ret
  end
  call vset VBARE 1
  call vset VCBASE 0x100000
  ; bare image layout: code from 1 MiB (up to 5 MiB of it), then the boot tables, a 256 KiB stack and the statics from 6 MiB
  call vset VDBASE 0x600000
  call vset VDATA 0x648000
endfn

fn pass1 !os
  call rewind
  loop
    ok = call nextline
    if eq ok 0
      break
    end
    nt = call vget VNTOK
    if eq nt 0
      cont
    end
    v = call tv 0
    if eq v K_FN
      call sig1
    end
    if eq v K_CONST
      call const1
    end
    if eq v K_STATIC
      call static1 0
    end
    if eq v K_MMIO
      call static1 1
    end
    if eq v K_TARGET
      call target1
    end
    if eq v K_IMPORT
      call die 82
    end
  end
endfn

fn pass2 !os
  call rewind
  loop
    ok = call nextline
    if eq ok 0
      break
    end
    nt = call vget VNTOK
    if eq nt 0
      cont
    end
    v = call tv 0
    h = 0
    if eq v K_FN
      call beginfn
      h = 1
    end
    if eq v K_ENDFN
      call endfn_
      h = 1
    end
    if eq v K_CONST
      h = 1
    end
    if eq v K_STATIC
      h = 1
    end
    if eq v K_MMIO
      h = 1
    end
    if eq v K_TARGET
      h = 1
    end
    if eq h 0
      inf = call vget VINFN
      if eq inf 0
        call die 83
      end
      call stmt
    end
  end
  inf = call vget VINFN
  if ne inf 0
    call die 84
  end
endfn

; _start: limit = rsp - 7 MiB; exit(main())
; bare machine entry, after the 32-byte multiboot header. The loader leaves us in 32-bit protected mode:
; build identity page tables for the first 4 GiB (2 MiB pages), enable long mode, load a 64-bit GDT,
; then set the stack and its limit and call main. Memory at DATA: [0] stack limit, +0x1000 PML4,
; +0x2000 PDPT, +0x3000..+0x6fff four page directories, +0x8000..+0x48000 the 256 KiB stack, then statics.
fn startbare
  d = call vget VDBASE
  cb = call vget VCBASE
  call e1 250
  call e1 137
  call e1 29
  x = add d 8
  call e4 x
  call e1 163
  x = add d 16
  call e4 x
  call e1 188
  x = add d 0x48000
  call e4 x
  call e1 191
  x = add d 0x1000
  call e4 x
  call e1 199
  call e1 7
  x = add d 0x2003
  call e4 x
  call e1 191
  x = add d 0x2000
  call e4 x
  call e1 199
  call e1 7
  x = add d 0x3003
  call e4 x
  call e3 199 71 8
  x = add d 0x4003
  call e4 x
  call e3 199 71 16
  x = add d 0x5003
  call e4 x
  call e3 199 71 24
  x = add d 0x6003
  call e4 x
  call e1 191
  x = add d 0x3000
  call e4 x
  call e1 184
  call e4 0x83
  call e1 185
  call e4 2048
  call e1 137
  call e1 7
  call e1 5
  call e4 0x200000
  call e3 131 199 8
  call e1 73
  call e1 117
  call e1 243
  call e3 15 32 224
  call e3 131 200 32
  call e3 15 34 224
  call e1 184
  x = add d 0x1000
  call e4 x
  call e3 15 34 216
  call e1 185
  call e4 0xc0000080
  call e1 15
  call e1 50
  call e1 13
  call e4 0x100
  call e1 15
  call e1 48
  call e3 15 32 192
  call e1 13
  call e4 0x80000001
  call e3 15 34 192
  call e3 15 1 21
  pg = call here
  call e4 0
  call e1 234
  pj = call here
  call e4 0
  call e1 8
  call e1 0
  gdt = call here
  call e8 0
  call e8 0x00af9a000000ffff
  call e8 0x00cf92000000ffff
  gr = call here
  call e1 23
  call e1 0
  x = add cb gdt
  call e4 x
  x = add cb gr
  call put32 pg x
  lm = call here
  x = add cb lm
  call put32 pj x
  call e1 102
  call e3 184 16 0
  call e1 142
  call e1 216
  call e1 142
  call e1 192
  call e1 142
  call e1 208
  call e1 142
  call e1 224
  call e1 142
  call e1 232
  call e3 72 199 196
  x = add d 0x48000
  call e4 x
  call e1 72
  call e3 199 4 37
  call e4 d
  x = add d 0x9000
  call e4 x
endfn

fn start !os
  bare = call vget VBARE
  usr = call vget VUSER
  if ne usr 0
    ; user entry: limit = rsp - USTK, kept in the first word of the data area
    call e3 72 137 224
    call e1 72
    call e1 45
    call e4 USTK
    db = call vget VDBASE
    call abs32op 72 137 4 37 5 db
  else
  if ne bare 0
    call startbare
  else
    call e3 72 137 224
    call e1 72
    call e1 45
    call e4 0x700000
    call e1 72
    call e3 137 4 37
    db = call vget VDBASE
    call e4 db
  end
  end
  call e1 232
  h = call here
  call e4 0
  f = static FNT
  k = call vget VNFN
  mi = -1
  for j 0 k
    a = call fget j 0
    n = call fget j 1
    pv = call pack a n
    if eq pv K_MAIN
      if eq n 4
        mi = j
      end
    end
  end
  if lt mi 0
    call die 90
  end
  np = call fget mi 3
  rt = call fget mi 5
  if ne np 0
    call die 91
  end
  if eq rt 0
    call die 91
  end
  call addcfx h mi
  if ne usr 0
    ; main returned its result in rax: exit(result) is syscall 0 through int 0x80, then spin
    call e3 72 137 199
    call e3 49 192 205
    call e1 128
    call e1 235
    call e1 254
  else
  if ne bare 0
    ; main returned: interrupts off, halt forever
    call e1 250
    call e1 244
    call e1 235
    call e1 252
  else
    call e1 137
    call e1 199
    call e1 184
    call e4 60
    call e1 15
    call e1 5
  end
  end
endfn

fn fixcalls !os
  l = static CFX
  k = call vget VNCFX
  for j 0 k
    b = mul j 2
    at = ld64 l b
    b = add b 1
    fi = ld64 l b
    to = call fget fi 2
    if lt to 0
      call die 92
    end
    call patch at to
  end
endfn

; multiboot (a.out kludge) header: the loader copies the file to CBASE, zeroes up to the end of the statics, jumps to CBASE+32
fn mbhdr !os
  n = call vget VCODE
  if ugt n 0x4ff000
    call die 94
  end
  cb = call vget VCBASE
  data = call vget VDATA
  call put32 0 0x1badb002
  call put32 4 0x00010000
  call put32 8 0xe4514ffe
  call put32 12 cb
  call put32 16 cb
  x = add cb n
  call put32 20 x
  call put32 24 data
  x = add cb 32
  call put32 28 x
endfn

; NeOS user image header: magic NUSR, version, code bytes, data bytes, code base, data base; entry = code base + 32
fn userhdr !os
  n = call vget VCODE
  if ugt n 0xff000
    call die 94
  end
  data = call vget VDATA
  dsz = sub data UDATA
  if ugt dsz 0x1000000
    call die 94
  end
  call put32 0 0x5253554e
  call put32 4 1
  call put32 8 n
  call put32 12 dsz
  call put64 16 UBASE
  call put64 24 UDATA
endfn

fn elfhdr !os
  bare = call vget VBARE
  if ne bare 0
    call mbhdr
    ret
  end
  usr = call vget VUSER
  if ne usr 0
    call userhdr
    ret
  end
  n = call vget VCODE
  data = call vget VDATA
  dsz = sub data DATAVA
  call put32 0 0x464c457f
  call put32 4 0x00010102
  call put64 8 0
  call put16 16 2
  call put16 18 62
  call put32 20 1
  e = add CODEVA HDR
  call put64 24 e
  call put64 32 64
  call put64 40 0
  call put32 48 0
  call put16 52 64
  call put16 54 56
  call put16 56 2
  call put16 58 64
  call put16 60 0
  call put16 62 0
  call put32 64 1
  call put32 68 5
  call put64 72 0
  call put64 80 CODEVA
  call put64 88 CODEVA
  call put64 96 n
  call put64 104 n
  call put64 112 0x1000
  call put32 120 1
  call put32 124 6
  call put64 128 0
  call put64 136 DATAVA
  call put64 144 DATAVA
  call put64 152 0
  call put64 160 dsz
  call put64 168 0x1000
endfn

fn writeout !os
  o = static OUT
  n = call vget VCODE
  p = 0
  while ult p n
    m = sub n p
    w = slice o p m
    r = syscall 1 1 w
    if le r 0
      call die 93
    end
    p = add p r
  end
endfn

fn main -> i64 !os
  call vset VDATA 0x10000010
  call vset VCBASE CODEVA
  call vset VDBASE DATAVA
  call readall
  call pass1
  call vset VCODE HDR
  bare = call vget VBARE
  if ne bare 0
    call vset VCODE 32
  end
  usr = call vget VUSER
  if ne usr 0
    call vset VCODE 32
  end
  call start
  call pass2
  call fixcalls
  call elfhdr
  call writeout
  ret 0
endfn
