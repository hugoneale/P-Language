; std.sort: in-place unsigned sort of a buffer of u64 values
fn _qsort a:buf lo:i64 hi:i64     ; Hoare partition: recurse on the smaller side, loop on the larger
  loop
    if ge lo hi
      break
    end
    m = add lo hi
    m = shr m 1
    p = ld64 a m
    i = lo
    j = hi
    loop
      if gt i j
        break
      end
      loop
        v = ld64 a i
        if uge v p
          break
        end
        i = add i 1
      end
      loop
        v = ld64 a j
        if ule v p
          break
        end
        j = sub j 1
      end
      if le i j
        x = ld64 a i
        y = ld64 a j
        st64 a i y
        st64 a j x
        i = add i 1
        j = sub j 1
      end
    end
    l1 = sub j lo
    l2 = sub hi i
    if lt l1 l2
      call _qsort a lo j
      lo = i
    else
      call _qsort a i hi
      hi = j
    end
  end
endfn

; sort the u64 elements of a (len must be a multiple of 8)
fn sort_u64 a:buf
  n = len a
  n = shr n 3
  if ult n 2
    ret
  end
  hi = sub n 1
  call _qsort a 0 hi
endfn
