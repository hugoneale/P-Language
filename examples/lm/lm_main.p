; Native test driver for lib/lm.p: stdin = a NEM1 model, then "<ntokens> <mode>\n<text>".
; mode 0: encode the text and print ids; mode 1: raw text prompt; mode 2: chat prompt. Prints ids and generated text.
static IN 8192
static OB 4096

fn put_num n:i64 pos:i64 -> i64
  o = static OB
  if lt n 0
    st8 o pos 45
    pos = add pos 1
    n = sub 0 n
  end
  d = 1
  while ge n d
    nd = mul d 10
    if gt nd n
      break
    end
    d = nd
  end
  while gt d 0
    q = udiv n d
    q = urem q 10
    q = add q 48
    st8 o pos q
    pos = add pos 1
    d = udiv d 10
  end
  ret pos
endfn

fn flush n:i64 !os
  o = static OB
  p = 0
  while lt p n
    q = sub n p
    s = slice o p q
    r = syscall 1 1 s
    if le r 0
      ret
    end
    p = add p r
  end
endfn

fn rd_model -> i64 !os
  m = static MODEL
  tot = len m
  want = 256
  n = 0
  while lt n want
    r0 = sub want n
    if gt r0 1048576
      r0 = 1048576
    end
    s = slice m n r0
    r = syscall 0 0 s
    if le r 0
      ret n
    end
    n = add n r
    if ge n 256
      want = ld32 m 25
      if gt want tot
        ret 0
      end
    end
  end
  ret n
endfn

fn main -> i64 !os
  inb = static IN
  o = static OB
  txt = static LM_TXT
  n = call rd_model
  ok = call lm_init
  if eq ok 0
    ret 1
  end
  ; read the command
  k = 0
  loop
    s = slice inb k 4096
    r = syscall 0 0 s
    if le r 0
      break
    end
    k = add k r
    if gt k 4000
      break
    end
  end
  ntok = 0
  i = 0
  while lt i k
    c = ld8 inb i
    if lt c 48
      break
    end
    ntok = mul ntok 10
    ntok = add ntok c
    ntok = sub ntok 48
    i = add i 1
  end
  i = add i 1
  mode = ld8 inb i
  mode = sub mode 48
  i = add i 2
  tn = sub k i
  if gt tn 0
    c = ld8 inb 4095
    last = add i tn
    last = sub last 1
    c = ld8 inb last
    if eq c 10
      tn = sub tn 1
    end
  end
  for j 0 tn
    p = add i j
    c = ld8 inb p
    st8 txt j c
  end
  call lm_reset
  call lm_ids_reset
  cnt = 0
  if eq mode 2
    sy = slice inb 0 0
    u = slice inb i tn
    call lm_put 0x6f6c6c6568 5 4000
    sys0 = slice txt 4000 5
    cnt = call lm_chat sys0 5 u tn
  else
    call lm_add_text tn
    cnt = call lm_ids_count
  end
  ; print the prompt ids
  p = 0
  for j 0 cnt
    t = call lm_id j
    p = call put_num t p
    st8 o p 32
    p = add p 1
  end
  st8 o p 10
  p = add p 1
  call flush p
  if eq mode 0
    ret 0
  end
  if eq mode 4
    for j 0 cnt
      t = call lm_id j
      w = call lm_feed t 1
    end
    p = 0
    for j 0 8
      v = call lm_dbg_log j
      p = call put_num v p
      st8 o p 32
      p = add p 1
    end
    st8 o p 10
    p = add p 1
    call flush p
    ret 0
  end
  if eq mode 3
    ; debug: ntok = number of layers to run; feed the first id, print X[0..7]
    if eq ntok 99
      ntok = -1
    end
    call lm_dbg_layers ntok
    t = call lm_id 0
    w = call lm_feed t 0
    p = 0
    for j 0 8
      v = call lm_dbg_x j
      p = call put_num v p
      st8 o p 32
      p = add p 1
    end
    st8 o p 10
    p = add p 1
    call flush p
    ret 0
  end
  nxt = 0
  for j 0 cnt
    last = sub cnt 1
    w = 0
    if eq j last
      w = 1
    end
    t = call lm_id j
    nxt = call lm_feed t w
  end
  eos = call lm_hdr 11
  gen = 0
  while lt gen ntok
    p = 0
    p = call put_num nxt p
    st8 o p 10
    p = add p 1
    call flush p
    if eq nxt eos
      break
    end
    nxt = call lm_feed nxt 1
    gen = add gen 1
  end
  ret 0
endfn
