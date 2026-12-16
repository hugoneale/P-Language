# aP-LM and aP-RX: models that run inside P-Type

Two library sisters of aP (AI P-Type), both written in core P-Type with **integer arithmetic only**, so the self-hosted `pc`
(which has no float operations) compiles them and they run in a kernel, with no FPU state and no heap.

| file | what |
|---|---|
| `lib/lm.p` | aP-LM: byte-level BPE tokenizer and a Qwen2-architecture transformer (RMSNorm, RoPE, grouped-query attention, SwiGLU, tied head) with 4-bit weights and a KV cache |
| `lib/rx.p` | aP-RX: the NeOS Reflex Engine's JEPA-style model (encoder, class head, latent-distance anomaly score) and its policy gate |
| `tools/aplm/mkmodel.py` | GGUF (Qwen2) to **NEM1**, the weight file aP-LM maps straight into RAM |
| `tools/aplm/lm_ref.py` | float reference (numpy) used to check the P-Type runtime |
| `tools/aplm/reflex_train.py` | trains the Reflex model on synthetic workloads and writes `reflex_weights.p` |
| `examples/lm/lm_main.p`, `rx_main.p` | native test drivers (stdin: model + prompt) |
| `tests/test_aplm.py` | tokenizer, chat template, greedy generation and Reflex forward against the references on a random tiny model |

## Using aP-LM

The host declares `static MODEL <bytes>` (the whole NEM1 file) and calls:

```text
ok = call lm_init                     ; 1 if the header is valid
call lm_reset                         ; new conversation
n = call lm_chat sys:buf sn usr:buf un  ; Qwen chat template -> ids (lm_id i), returns the count
nxt = call lm_feed tok want           ; one forward pass at the next position; with want=1 returns the greedy next token
k = call lm_tok_bytes tok out:buf     ; bytes of a token
```

`lm_feed` is one forward pass, so a caller that must keep drawing (the NeOS shell) calls it once per frame.

## Numbers

Activations are Q20 in i64 words, the KV cache Q16 in i32, rope tables Q15. Weights are blocks of 32 with an i16 multiplier and a per-tensor
shift (Q4 for layers, Q8 for the tied embedding and output head). The input to every matrix product is quantised to int8 per block of 32, so the
inner loop is integer multiply-add. `exp` is a 6-term series on the fractional part with a shift for the integer part; `sqrt` is an integer
Newton/bit method.

## Measured (Qwen2.5-Coder-1.5B-Instruct, Q4/Q8, 996 MB NEM1, 28 layers, context 512)

* Greedy tokens of a 24-token chat prompt agree with the float reference token for token (first six: `Sure! Here's a simple`; the first
  two candidates were only 0.14 logits apart and still matched).
* About **1.75 s per token** on one core of a desktop CPU, compiled with the self-hosted `pc` (no optimiser, no SIMD). A SIMD dot-product
  operation in P-Type would be the biggest speed-up available.
* Limits: Qwen2 architecture only (Qwen3 needs QK-norm), tied embeddings only, context 512 (`LM_CTX`), ASCII approximation of the Qwen2
  pre-tokenizer regex (letters, digits, punctuation, spaces, newlines and contractions are handled; Unicode classes are not).

## aP-RX

`rx_tick` takes 8 telemetry features per tick (cpu, run queue, context switches, page faults, io wait, memory pressure, syscall entropy,
temperature). A window of 8 ticks goes through the encoder to a 16-d latent; the head reads interactive / batch / idle; the squared distance to
the nearest of 16 learned centroids is the anomaly score. `rx_gate` rate-limits and clamps the proposed time slice (2 to 20 ms) and prefetch
depth (0 to 8); an anomaly raises an alert level and never kills anything, as the design document requires.
Trained from scratch on synthetic data: class accuracy 97%, anomaly recall 49% at a 0.9% false-alarm rate on held-out windows (synthetic, so
treat it as a smoke test of the pipeline, not a result about real workloads).
