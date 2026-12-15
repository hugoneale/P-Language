; Capabilities: a function may only call what it declares with !cap.
import log.print buf -> i64 !io.log

fn greet msg:buf -> i64 !io.log
  r = call @log.print msg
  ret r
endfn

fn pure_len msg:buf -> i64      ; no caps: cannot reach the host at all
  n = len msg
  ret n
endfn
