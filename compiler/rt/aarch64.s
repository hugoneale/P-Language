// P-Type runtime: bulk vector helpers for AArch64 (scalar loops; NEON is future work). Position independent.
// ABI: AAPCS64, bufs as (ptr, len) pairs in x0.., integer operand next. x0 = 0 ok / 1 refused, or the result.
	.text
base:
	.word vadd8-base, vadd16-base, vadd32-base, vadd64-base, vsub8-base, vsub16-base, vsub32-base, vsub64-base
	.word vand-base, vor-base, vxor-base, vminu8-base, vmaxu8-base, vcopy-base, vfill8-base, vsum8-base, veq-base, vfind8-base
vbad:	mov x0, #1
	ret
.macro OVL r
	cmp \r, x0
	b.eq 9f
	add x9, x0, x1
	cmp \r, x9
	b.hs 9f
	add x9, \r, x1
	cmp x0, x9
	b.hs 9f
	b vbad
9:
.endm
.macro LDX w, rt, rn, rm
.if \w == 1
	ldrb w\rt, [\rn, \rm]
.elseif \w == 2
	ldrh w\rt, [\rn, \rm]
.elseif \w == 4
	ldr w\rt, [\rn, \rm]
.else
	ldr x\rt, [\rn, \rm]
.endif
.endm
.macro STX w, rt, rn, rm
.if \w == 1
	strb w\rt, [\rn, \rm]
.elseif \w == 2
	strh w\rt, [\rn, \rm]
.elseif \w == 4
	str w\rt, [\rn, \rm]
.else
	str x\rt, [\rn, \rm]
.endif
.endm
.macro BIN name, w, kind
\name:
	cmp x3, x1
	b.ne vbad
	cmp x5, x1
	b.ne vbad
.if \w > 1
	tst x1, #(\w-1)
	b.ne vbad
.endif
	OVL x2
	OVL x4
	mov x6, #0
1:	cmp x6, x1
	b.hs 2f
	LDX \w, 7, x2, x6
	LDX \w, 8, x4, x6
.if \kind == 0
	add x7, x7, x8
.elseif \kind == 1
	sub x7, x7, x8
.elseif \kind == 2
	and x7, x7, x8
.elseif \kind == 3
	orr x7, x7, x8
.elseif \kind == 4
	eor x7, x7, x8
.elseif \kind == 5
	cmp x7, x8
	csel x7, x7, x8, lo
.else
	cmp x7, x8
	csel x7, x7, x8, hi
.endif
	STX \w, 7, x0, x6
	add x6, x6, #\w
	b 1b
2:	mov x0, #0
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
vcopy:	cmp x3, x1
	b.ne vbad
	OVL x2
	mov x6, #0
1:	cmp x6, x1
	b.hs 2f
	ldrb w7, [x2, x6]
	strb w7, [x0, x6]
	add x6, x6, #1
	b 1b
2:	mov x0, #0
	ret
vfill8:	mov x6, #0
1:	cmp x6, x1
	b.hs 2f
	strb w2, [x0, x6]
	add x6, x6, #1
	b 1b
2:	mov x0, #0
	ret
vsum8:	mov x6, #0
	mov x7, #0
1:	cmp x6, x1
	b.hs 2f
	ldrb w8, [x0, x6]
	add x7, x7, x8
	add x6, x6, #1
	b 1b
2:	mov x0, x7
	ret
veq:	cmp x1, x3
	b.ne 3f
	mov x6, #0
1:	cmp x6, x1
	b.hs 2f
	ldrb w7, [x0, x6]
	ldrb w8, [x2, x6]
	cmp w7, w8
	b.ne 3f
	add x6, x6, #1
	b 1b
2:	mov x0, #1
	ret
3:	mov x0, #0
	ret
vfind8:	and x2, x2, #0xff
	mov x6, #0
1:	cmp x6, x1
	b.hs 2f
	ldrb w7, [x0, x6]
	cmp x7, x2
	b.eq 2f
	add x6, x6, #1
	b 1b
2:	mov x0, x6
	ret
