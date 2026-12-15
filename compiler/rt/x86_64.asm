; P-Type runtime: bulk vector helpers for x86-64 (SSE2). Position independent, no stack use, no calls.
; Assemble: nasm -f bin x86_64.asm -o x86_64.bin   (tools/build_rt.py embeds the bytes into compiler/prt.py)
; ABI (SysV): bufs arrive as (ptr, len) pairs, then the integer operand. rax = 0 ok, 1 refused (the caller traps),
; or the result for vsum8 / veq / vfind8. Every helper checks lengths, element size and partial overlap itself.
bits 64
default rel
base:
  dd vadd8-base, vadd16-base, vadd32-base, vadd64-base, vsub8-base, vsub16-base, vsub32-base, vsub64-base
  dd vand-base, vor-base, vxor-base, vminu8-base, vmaxu8-base, vcopy-base, vfill8-base, vsum8-base, veq-base, vfind8-base

vbad: mov eax, 1
  ret

%macro OVL 1                    ; refuse a source that partially overlaps the destination (rdi, rsi bytes)
  cmp %1, rdi
  je %%ok
  lea r10, [rdi+rsi]
  cmp %1, r10
  jae %%ok
  lea r10, [%1+rsi]
  cmp rdi, r10
  jae %%ok
  jmp vbad
%%ok:
%endmacro

%macro LDW 3                    ; reg, addr, width
%if %3 == 1
  movzx %1d, byte [%2]
%elif %3 == 2
  movzx %1d, word [%2]
%elif %3 == 4
  mov %1d, dword [%2]
%else
  mov %1, qword [%2]
%endif
%endmacro
%macro STW 3
%if %3 == 1
  mov byte [%2], %1b
%elif %3 == 2
  mov word [%2], %1w
%elif %3 == 4
  mov dword [%2], %1d
%else
  mov qword [%2], %1
%endif
%endmacro

; BIN name, sse-op, width, scalar-kind (0 add 1 sub 2 and 3 or 4 xor 5 minu 6 maxu)
%macro BIN 4
%1:
  cmp rcx, rsi
  jne vbad
  cmp r9, rsi
  jne vbad
%if %3 > 1
  test rsi, %3-1
  jnz vbad
%endif
  OVL rdx
  OVL r8
  xor eax, eax
  cmp rsi, 16
  jb %%small
  movdqu xmm2, [rdx+rsi-16]     ; the last 16 bytes are computed first, from the original inputs
  movdqu xmm3, [r8+rsi-16]
  %2 xmm2, xmm3
  lea r10, [rsi-16]
%%loop:
  cmp rax, r10
  ja %%tail
  movdqu xmm0, [rdx+rax]
  movdqu xmm1, [r8+rax]
  %2 xmm0, xmm1
  movdqu [rdi+rax], xmm0
  add rax, 16
  jmp %%loop
%%tail:
  movdqu [rdi+rsi-16], xmm2
  xor eax, eax
  ret
%%small:
  cmp rax, rsi
  jae %%done
  LDW r10, rdx+rax, %3
  LDW r11, r8+rax, %3
%if %4 == 0
  add r10, r11
%elif %4 == 1
  sub r10, r11
%elif %4 == 2
  and r10, r11
%elif %4 == 3
  or r10, r11
%elif %4 == 4
  xor r10, r11
%elif %4 == 5
  cmp r10, r11
  cmova r10, r11
%else
  cmp r10, r11
  cmovb r10, r11
%endif
  STW r10, rdi+rax, %3
  add rax, %3
  jmp %%small
%%done:
  xor eax, eax
  ret
%endmacro

BIN vadd8, paddb, 1, 0
BIN vadd16, paddw, 2, 0
BIN vadd32, paddd, 4, 0
BIN vadd64, paddq, 8, 0
BIN vsub8, psubb, 1, 1
BIN vsub16, psubw, 2, 1
BIN vsub32, psubd, 4, 1
BIN vsub64, psubq, 8, 1
BIN vand, pand, 1, 2
BIN vor, por, 1, 3
BIN vxor, pxor, 1, 4
BIN vminu8, pminub, 1, 5
BIN vmaxu8, pmaxub, 1, 6

vcopy:                           ; rdi d, rsi n, rdx a, rcx an
  cmp rcx, rsi
  jne vbad
  OVL rdx
  xor eax, eax
  cmp rdx, rdi
  je .done
  cmp rsi, 16
  jb .small
  movdqu xmm2, [rdx+rsi-16]
  lea r10, [rsi-16]
.loop:
  cmp rax, r10
  ja .tail
  movdqu xmm0, [rdx+rax]
  movdqu [rdi+rax], xmm0
  add rax, 16
  jmp .loop
.tail:
  movdqu [rdi+rsi-16], xmm2
  xor eax, eax
  ret
.small:
  cmp rax, rsi
  jae .done
  movzx r10d, byte [rdx+rax]
  mov [rdi+rax], r10b
  inc rax
  jmp .small
.done:
  xor eax, eax
  ret

vfill8:                          ; rdi d, rsi n, rdx byte
  movzx edx, dl
  imul edx, edx, 0x01010101
  movd xmm0, edx
  pshufd xmm0, xmm0, 0
  xor eax, eax
  cmp rsi, 16
  jb .small
  lea r10, [rsi-16]
.loop:
  cmp rax, r10
  ja .tail
  movdqu [rdi+rax], xmm0
  add rax, 16
  jmp .loop
.tail:
  movdqu [rdi+rsi-16], xmm0
  xor eax, eax
  ret
.small:
  cmp rax, rsi
  jae .done
  mov [rdi+rax], dl
  inc rax
  jmp .small
.done:
  xor eax, eax
  ret

vsum8:                           ; rdi a, rsi n -> sum of bytes
  pxor xmm1, xmm1
  pxor xmm2, xmm2
  xor ecx, ecx
  lea r10, [rsi-16]
  cmp rsi, 16
  jb .rest
.loop:
  cmp rcx, r10
  ja .rest
  movdqu xmm0, [rdi+rcx]
  psadbw xmm0, xmm2
  paddq xmm1, xmm0
  add rcx, 16
  jmp .loop
.rest:
  movdqa xmm0, xmm1
  psrldq xmm0, 8
  paddq xmm1, xmm0
  movq rax, xmm1
.tail:
  cmp rcx, rsi
  jae .done
  movzx r11d, byte [rdi+rcx]
  add rax, r11
  inc rcx
  jmp .tail
.done:
  ret

veq:                             ; rdi a, rsi an, rdx b, rcx bn -> 1 if equal
  xor eax, eax
  cmp rsi, rcx
  jne .no
  xor ecx, ecx
  lea r10, [rsi-16]
  cmp rsi, 16
  jb .tail
.loop:
  cmp rcx, r10
  ja .tail
  movdqu xmm0, [rdi+rcx]
  movdqu xmm1, [rdx+rcx]
  pcmpeqb xmm0, xmm1
  pmovmskb r11d, xmm0
  cmp r11d, 0xFFFF
  jne .no
  add rcx, 16
  jmp .loop
.tail:
  cmp rcx, rsi
  jae .yes
  movzx r11d, byte [rdi+rcx]
  cmp r11b, [rdx+rcx]
  jne .no
  inc rcx
  jmp .tail
.yes:
  mov eax, 1
.no:
  ret

vfind8:                          ; rdi a, rsi n, rdx byte -> index of first match, or n
  movzx edx, dl
  imul r11d, edx, 0x01010101
  movd xmm1, r11d
  pshufd xmm1, xmm1, 0
  xor eax, eax
  lea r10, [rsi-16]
  cmp rsi, 16
  jb .tail
.loop:
  cmp rax, r10
  ja .tail
  movdqu xmm0, [rdi+rax]
  pcmpeqb xmm0, xmm1
  pmovmskb r11d, xmm0
  test r11d, r11d
  jnz .hit
  add rax, 16
  jmp .loop
.hit:
  bsf r11d, r11d
  add rax, r11
  ret
.tail:
  cmp rax, rsi
  jae .none
  cmp [rdi+rax], dl
  je .found
  inc rax
  jmp .tail
.found:
  ret
.none:
  mov rax, rsi
  ret
