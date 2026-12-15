; hand-written x86-64 (NASM, SysV) kernels; harness is the C main in harness.c
global fill, fnv, fib, sieve, get, rec
section .text
fill:                          ; rdi=s rsi=n
  mov rax, 88172645463325252
  mov r8, 6364136223846793005
  mov r9, 1442695040888963407
  xor ecx, ecx
.l: cmp rcx, rsi
  jae .d
  imul rax, r8
  add rax, r9
  mov rdx, rax
  shr rdx, 56
  mov [rdi+rcx], dl
  inc rcx
  jmp .l
.d: ret
fnv:                           ; rdi=s rsi=n rdx=h
  mov rax, rdx
  mov r8, 0x100000001b3
  xor ecx, ecx
.l: cmp rcx, rsi
  jae .d
  movzx edx, byte [rdi+rcx]
  xor rax, rdx
  imul rax, r8
  inc rcx
  jmp .l
.d: ret
fib:                           ; rdi=n
  cmp rdi, 2
  jl .base
  push rbx
  push r12
  mov rbx, rdi
  lea rdi, [rbx-1]
  call fib
  mov r12, rax
  lea rdi, [rbx-2]
  call fib
  add rax, r12
  pop r12
  pop rbx
  ret
.base: mov rax, rdi
  ret
sieve:                         ; rdi=s rsi=n (zeroed) -> count
  mov rcx, 2
.outer: mov rax, rcx
  imul rax, rcx
  cmp rax, rsi
  jae .count
  cmp byte [rdi+rcx], 0
  jne .next
.inner: cmp rax, rsi
  jae .next
  mov byte [rdi+rax], 1
  add rax, rcx
  jmp .inner
.next: inc rcx
  jmp .outer
.count: xor eax, eax
  mov rcx, 2
.c: cmp rcx, rsi
  jae .done
  cmp byte [rdi+rcx], 0
  jne .skip
  inc rax
.skip: inc rcx
  jmp .c
.done: ret
get:                           ; rdi=s rsi=i  (no checks: it is assembly)
  movzx eax, byte [rdi+rsi]
  ret
rec:                           ; unbounded recursion
  push rdi
  inc rdi
  call rec
  pop rdi
  add rax, rdi
  ret

section .note.GNU-stack noalloc noexec nowrite progbits
