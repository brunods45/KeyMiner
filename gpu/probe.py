#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Teste minimo: a GPU compila e roda um kernel OpenCL? E qual a vazao bruta?"""
import time
import numpy as np
import pyopencl as cl

# --- descobrir plataforma/dispositivo ---
plats = cl.get_platforms()
print("Plataformas OpenCL:")
dev = None
for p in plats:
    print(f"  - {p.name}")
    for d in p.get_devices():
        print(f"      device: {d.name} | CUs={d.max_compute_units} | "
              f"clock={d.max_clock_frequency}MHz | "
              f"globalmem={d.global_mem_size/1e9:.1f}GB")
        if d.type & cl.device_type.GPU:
            dev = d

assert dev is not None, "nenhuma GPU OpenCL encontrada"
print(f"\nUsando GPU: {dev.name}")

ctx = cl.Context([dev])
queue = cl.CommandQueue(ctx, properties=cl.command_queue_properties.PROFILING_ENABLE)

# --- kernel trivial: muita aritmetica inteira por thread (simula trabalho pesado) ---
src = r"""
__kernel void burn(__global uint *out, const uint rounds) {
    uint gid = get_global_id(0);
    uint x = gid * 2654435761u + 1u;
    for (uint i = 0; i < rounds; i++) {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;   // xorshift
        x = x * 1664525u + 1013904223u;
    }
    out[gid] = x;
}
"""
prg = cl.Program(ctx, src).build()
print("Kernel compilado na GPU: OK")

N = 1 << 22          # 4,194,304 threads
ROUNDS = 2000        # operacoes por thread
out = np.empty(N, dtype=np.uint32)
out_buf = cl.Buffer(ctx, cl.mem_flags.WRITE_ONLY, out.nbytes)

# aquece
prg.burn(queue, (N,), None, out_buf, np.uint32(ROUNDS)).wait()

t0 = time.time()
REP = 20
for _ in range(REP):
    ev = prg.burn(queue, (N,), None, out_buf, np.uint32(ROUNDS))
ev.wait()
dt = time.time() - t0
cl.enqueue_copy(queue, out, out_buf); queue.finish()

total_threads = N * REP
ops = total_threads * ROUNDS * 2    # ~2 ops pesadas por round
print(f"\nThreads rodados : {total_threads:,}")
print(f"Tempo           : {dt:.3f} s")
print(f"Throughput      : {total_threads/dt/1e6:,.1f} M-threads/s")
print(f"~Ops inteiras   : {ops/dt/1e9:,.1f} G-ops/s (grosseiro)")
print(f"checksum        : {int(out[0])}  (so pra garantir que rodou)")
