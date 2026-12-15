# P-Type runtime: bulk vector helpers for RISC-V RV64G (scalar loops; RVV is future work). Position independent.
# ABI: LP64, bufs as (ptr, len) pairs in a0.., integer operand next. a0 = 0 ok / 1 refused, or the result.
	.option norelax
	.option norvc
	.text
base:
	.word vadd8-base, vadd16-base, vadd32-base, vadd64-base, vsub8-base, vsub16-base, vsub32-base, vsub64-base
	.word vand-base, vor-base, vxor-base, vminu8-base, vmaxu8-base, vcopy-base, vfill8-base, vsum8-base, veq-base, vfind8-base
vbad:	li a0, 1
	ret
.macro OVL r
	beq \r, a0, 9f
	add t0, a0, a1
	bgeu \r, t0, 9f
	add t0, \r, a1
	bgeu a0, t0, 9f
	j vbad
9:
.endm
.macro LDX w, rd, base
.if \w == 1
	lbu \rd, 0(\base)
.elseif \w == 2
	lhu \rd, 0(\base)
.elseif \w == 4
	lwu \rd, 0(\base)
.else
	ld \rd, 0(\base)
.endif
.endm
.macro STX w, rs, base
.if \w == 1
	sb \rs, 0(\base)
.elseif \w == 2
	sh \rs, 0(\base)
.elseif \w == 4
	sw \rs, 0(\base)
.else
	sd \rs, 0(\base)
.endif
.endm
.macro BIN name, w, kind
\name:
	beq a3, a1, 7f
	j vbad
7:	beq a5, a1, 8f
	j vbad
8:
.if \w > 1
	andi t0, a1, \w-1
	beqz t0, 6f
	j vbad
6:
.endif
	OVL a2
	OVL a4
	li t1, 0
1:	bgeu t1, a1, 2f
	add t2, a2, t1
	LDX \w, t3, t2
	add t2, a4, t1
	LDX \w, t4, t2
.if \kind == 0
	add t3, t3, t4
.elseif \kind == 1
	sub t3, t3, t4
.elseif \kind == 2
	and t3, t3, t4
.elseif \kind == 3
	or t3, t3, t4
.elseif \kind == 4
	xor t3, t3, t4
.elseif \kind == 5
	sltu t5, t4, t3
	neg t5, t5
	sub t6, t4, t3
	and t6, t6, t5
	add t3, t3, t6
.else
	sltu t5, t3, t4
	neg t5, t5
	sub t6, t4, t3
	and t6, t6, t5
	add t3, t3, t6
.endif
	add t2, a0, t1
	STX \w, t3, t2
	addi t1, t1, \w
	j 1b
2:	li a0, 0
	ret
.endm
	BIN vadd8, 1, 0
	BIN vadd16, 2, 0
	BIN vadd32, 4, 0
	BIN vadd64, 8, 0
	BIN vsub8, 1, 1
	BIN vsub16, 2, 1
	BIN vsub32, 4, 1
	BIN vsub64, 8, 1
	BIN vand, 1, 2
	BIN vor, 1, 3
	BIN vxor, 1, 4
	BIN vminu8, 1, 5
	BIN vmaxu8, 1, 6
vcopy:	beq a3, a1, 7f
	j vbad
7:	OVL a2
	li t1, 0
1:	bgeu t1, a1, 2f
	add t2, a2, t1
	lbu t3, 0(t2)
	add t2, a0, t1
	sb t3, 0(t2)
	addi t1, t1, 1
	j 1b
2:	li a0, 0
	ret
vfill8:	li t1, 0
1:	bgeu t1, a1, 2f
	add t2, a0, t1
	sb a2, 0(t2)
	addi t1, t1, 1
	j 1b
2:	li a0, 0
	ret
vsum8:	li t1, 0
	li t3, 0
1:	bgeu t1, a1, 2f
	add t2, a0, t1
	lbu t4, 0(t2)
	add t3, t3, t4
	addi t1, t1, 1
	j 1b
2:	mv a0, t3
	ret
veq:	bne a1, a3, 3f
	li t1, 0
1:	bgeu t1, a1, 2f
	add t2, a0, t1
	lbu t3, 0(t2)
	add t2, a2, t1
	lbu t4, 0(t2)
	bne t3, t4, 3f
	addi t1, t1, 1
	j 1b
2:	li a0, 1
	ret
3:	li a0, 0
	ret
vfind8:	andi a2, a2, 0xff
	li t1, 0
1:	bgeu t1, a1, 2f
	add t2, a0, t1
	lbu t3, 0(t2)
	beq t3, a2, 2f
	addi t1, t1, 1
	j 1b
2:	mv a0, t1
	ret
