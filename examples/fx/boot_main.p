; ---------------------------------------------------------------- boot demo: the same scene straight onto the screen of a bare machine
; Finds the Bochs/QEMU display adapter on PCI, sets 1024x640x32 through its VBE ports, renders the scene
; into RAM with lib/fx.p and copies it to the linear framebuffer. Reports the cycle count on the debug console.
static FB 2621440
mmio LFB 0xfd000000 2621440
const DBG 0xe9

fn putc c:i64 !hw
  outb DBG c
endfn

fn putn n:i64 !hw
  d = 1
  x = n
  while ge x 10
    x = div x 10
    d = mul d 10
  end
  while gt d 0
    q = div n d
    q = urem q 10
    q = add q 48
    call putc q
    d = div d 10
  end
endfn

fn vbe i:i64 v:i64 !hw
  outw 0x1ce i
  outw 0x1cf v
endfn

; BAR0 of the first PCI display with vendor 0x1234 device 0x1111 (QEMU std VGA, Bochs VBE), or 0
fn findlfb -> i64 !hw
  r = 0
  for dev 0 32
    a = shl dev 11
    a = or a 0x80000000
    outl 0xcf8 a
    id = inl 0xcfc
    if eq id 0x11111234
      a = or a 0x10
      outl 0xcf8 a
      r = inl 0xcfc
      r = and r 0xfffffff0
    end
  end
  ret r
endfn

fn main -> i64 !hw
  fb = static FB
  lfb = mmio LFB
  bar = call findlfb
  if ne bar 0xfd000000
    call putc 33
    call putn bar
    call putc 10
    hlt
  end
  call vbe 4 0
  call vbe 1 SW
  call vbe 2 SH
  call vbe 3 32
  call vbe 4 0x41
  t0 = rdtsc
  call scene fb 0
  t1 = rdtsc
  m = mul SW SH
  for i 0 m
    c = ld32 fb i
    st32 lfb i c
  end
  d = sub t1 t0
  d = div d 1000000
  call putn d
  call putc 77
  call putc 10
  loop
    hlt
  end
  ret 0
endfn
