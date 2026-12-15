; P-Type task runtime for x86-64 Linux: runs P code on 1 MiB-aligned stacks and gives it threads, using raw system
; calls only (mmap, munmap, clone, futex, exit). No libc. Loaded next to the program; the loader writes the address of
; the program's __task trampoline into TASK.
; Stack rule: every P stack is a 1 MiB block aligned to 1 MiB, so a function's overflow check is
;   rsp >= (rsp & -1MiB) + 64 KiB   (no thread-local storage and no patching needed)
bits 64
default rel
SZ    equ 1 << 20
MAPSZ equ 2 << 20
NREC  equ 256
base:
  dd prt_run-base, prt_spawn-base, prt_join-base, prt_join_all-base, TASK-base, 0, 0, 0

; rax = new stack top of a fresh aligned block, rdx = mapping base (for munmap). Clobbers rcx, r11, rdi, rsi, r8-r10.
newstack:
  mov eax, 9                ; mmap(0, 2 MiB, RW, PRIVATE|ANON, -1, 0)
  xor edi, edi
  mov esi, MAPSZ
  mov edx, 3
  mov r10d, 0x22
  mov r8, -1
  xor r9d, r9d
  syscall
  cmp rax, -4096
  ja .fail
  mov rdx, rax
  add rax, SZ-1
  and rax, -SZ
  add rax, SZ
  ret
.fail:
  ud2

; prt_run(fn, argv[6]) -> fn(argv[0..5]) run on a fresh aligned stack
prt_run:
  push rbx
  push r12
  push r13
  mov rbx, rsp
  mov r12, rdi
  mov r13, rsi
  call newstack
  mov rsp, rax
  push rdx                  ; mapping base
  push rdx                  ; keep 16-byte alignment
  mov rax, r13
  mov rdi, [rax]
  mov rsi, [rax+8]
  mov rdx, [rax+16]
  mov rcx, [rax+24]
  mov r8,  [rax+32]
  mov r9,  [rax+40]
  call r12
  mov r12, rax
  call prt_join_all         ; structured concurrency: no thread outlives the call that started it
  pop rdi
  mov esi, MAPSZ
  mov eax, 11               ; munmap
  syscall
  mov rax, r12
  mov rsp, rbx
  pop r13
  pop r12
  pop rbx
  ret

; records: [tid:4][state:4][result:8][map:8][pad:8]  state 0 free, 1 running or done, 2 joined
; prt_spawn(h, arg, ptr, len) -> thread id (1-based); traps when the table is full
prt_spawn:
  push rbx
  push r12
  push r13
  push r14
  push r15
  mov r12, rdi
  mov r13, rsi
  mov r14, rdx
  mov r15, rcx
  mov eax, 1
  lock xadd [NEXT], rax
  cmp rax, NREC
  jae .full
  mov rbx, rax
  shl rbx, 5
  lea rdi, [RECS]
  add rbx, rdi              ; rbx = record
  mov [rbx+24], rax         ; remember the index
  call newstack
  mov [rbx+8+8], rdx        ; map base
  mov dword [rbx+4], 1
  ; child stack: fn h arg ptr len rec
  sub rax, 64
  mov rdi, [TASK]
  mov [rax], rdi
  mov [rax+8], r12
  mov [rax+16], r13
  mov [rax+24], r14
  mov [rax+32], r15
  mov [rax+40], rbx
  mov rsi, rax              ; new sp
  mov edi, 0x350F00         ; VM|FS|FILES|SIGHAND|THREAD|SYSVSEM|PARENT_SETTID|CHILD_CLEARTID
  mov rdx, rbx              ; parent tid -> rec.tid
  mov r10, rbx              ; child tid cleared + futex-woken on exit
  xor r8d, r8d
  mov eax, 56               ; clone
  syscall
  test rax, rax
  jz .child
  js .fail
  mov rax, [rbx+24]
  inc rax
  pop r15
  pop r14
  pop r13
  pop r12
  pop rbx
  ret
.child:
  mov r11, [rsp]
  mov rdi, [rsp+8]
  mov rsi, [rsp+16]
  mov rdx, [rsp+24]
  mov rcx, [rsp+32]
  mov rbx, [rsp+40]
  call r11                  ; rsp is 16-aligned here
  mov [rbx+8], rax
  mov eax, 60               ; exit this thread only
  xor edi, edi
  syscall
.full:
.fail:
  ud2

; prt_join(id) -> the task's result; traps on an unknown or already joined id
prt_join:
  push rbx
  lea rax, [rdi-1]
  cmp rax, NREC
  jae .bad
  shl rax, 5
  lea rbx, [RECS]
  add rbx, rax
  cmp dword [rbx+4], 1
  jne .bad
.wait:
  mov edx, [rbx]
  test edx, edx
  jz .done
  mov rdi, rbx
  xor esi, esi              ; FUTEX_WAIT
  xor r10d, r10d
  mov eax, 202
  syscall
  jmp .wait
.done:
  mov dword [rbx+4], 2
  mov rdi, [rbx+16]
  mov esi, MAPSZ
  mov eax, 11
  syscall
  mov rax, [rbx+8]
  pop rbx
  ret
.bad:
  ud2

prt_join_all:
  push rbx
  xor ebx, ebx
.next:
  cmp rbx, [NEXT]
  jae .out
  cmp rbx, NREC
  jae .out
  mov rax, rbx
  shl rax, 5
  lea rcx, [RECS]
  cmp dword [rcx+rax+4], 1
  jne .skip
  lea rdi, [rbx+1]
  call prt_join
.skip:
  inc rbx
  jmp .next
.out:
  mov qword [NEXT], 0
  pop rbx
  ret

align 8
TASK: dq 0
NEXT: dq 0
RECS: times NREC*32 db 0
