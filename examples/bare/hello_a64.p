; A bootable AArch64 kernel written in P-Type for QEMU's virt machine.
;   python3 bin/p build examples/bare/hello_a64.p -o hello.img --target aarch64-bare
;   qemu-system-aarch64 -M virt -cpu max -m 128M -nographic -kernel hello.img \
;       -semihosting-config enable=on,target=native
; Writes to the PL011 serial port, reads the architectural counter frequency, and exits through semihosting
; with the sum of 1..10 as the exit status.
mmio UART 0x09000000 4096
static BLK 16

fn putc c:i64 !hw
  u = mmio UART
  loop
    fr = ld32 u 6
    f = and fr 32
    if eq f 0
      break
    end
  end
  st32 u 0 c
endfn

fn main -> i64 !hw
  call putc 72
  call putc 105
  call putc 10
  s = 0
  for i 1 11
    s = add s i
  end
  f = mrs cntfrq_el0
  assert ugt f 0
  b = static BLK
  st64 b 0 0x20026
  st64 b 1 s
  a = addr b
  r = semihost 0x20 a
  ret 0
endfn
