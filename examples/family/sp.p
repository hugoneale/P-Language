; sP (System P-Type): describe a device once; the compiler checks every register access against the map.
;   - offsets must be aligned to their width and fit inside the device
;   - registers may not overlap
;   - ro registers cannot be written, wo registers cannot be read
;   - touching any device needs !hw (it lowers to mmio or port I/O)

device COM1 port 0x3f8
  reg DATA 0 1
  reg IER 1 1
  reg LSR 5 1 ro
end

device TIMER mmio 0xfee00000 0x400
  reg ID 0x20 4 ro
  reg EOI 0xb0 4 wo
  reg INITIAL 0x380 4
  reg CURRENT 0x390 4 ro
end

; wait until the UART can take a byte, then send it
fn uart_put c:i64 !hw
  loop
    s = rd COM1.LSR
    s = and s 0x20
    if ne s 0
      break
    end
  end
  wr COM1.DATA c
endfn

fn timer_arm ticks:i64 -> i64 !hw
  wr TIMER.INITIAL ticks
  v = rd TIMER.CURRENT
  wr TIMER.EOI 0
  ret v
endfn
