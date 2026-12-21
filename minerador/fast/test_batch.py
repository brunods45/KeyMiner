import ctypes, os, time, hashlib
from coincurve import PublicKey

HERE = os.path.dirname(os.path.abspath(__file__))
lib = ctypes.CDLL(os.path.join(HERE, "kmcore.dll"))
lib.scan_block.restype = ctypes.c_int
lib.scan_block2.restype = ctypes.c_int

def be(n): return n.to_bytes(32, "big")
def ref_h160(k):
    pub = PublicKey.from_valid_secret(be(k)).format(compressed=True)
    return hashlib.new("ripemd160", hashlib.sha256(pub).digest()).digest()

BAND = (1 << 70) + (1 << 70) * 285 // 1000
start = BAND + 10_000

# correctness: plant a key at many offsets (base, inside batch, batch edges, across batches)
ok = True
for off in [0, 1, 2, 500, 1023, 1024, 1025, 2047, 2048, 3000, 9999]:
    target = ref_h160(start + off)
    fo = ctypes.c_uint64(999999)
    hit = lib.scan_block2(be(start), ctypes.c_uint64(10000), target, ctypes.byref(fo))
    good = (hit == 1 and fo.value == off)
    ok = ok and good
    if not good: print(f"  MISS offset {off}: hit={hit} got={fo.value}")
print(f"planted-offset test: {'ALL OK' if ok else 'FAILED'}")

# absent -> 0
fo = ctypes.c_uint64(0)
miss = lib.scan_block2(be(start), ctypes.c_uint64(5000), bytes(20), ctypes.byref(fo))
print(f"absent test: hit={miss} (expected 0)")

# benchmark scan_block2 vs scan_block (per-key)
N = 2_000_000
no_target = bytes([0xFF]*20)
fo = ctypes.c_uint64(0)
t0 = time.perf_counter(); lib.scan_block2(be(BAND), ctypes.c_uint64(N), no_target, ctypes.byref(fo)); dt2 = time.perf_counter()-t0
r2 = N/dt2

N1 = 120000
t0 = time.perf_counter(); lib.scan_block(be(BAND), ctypes.c_uint64(N1), no_target, ctypes.byref(fo)); dt1 = time.perf_counter()-t0
r1 = N1/dt1

print("=" * 54)
print(f"per-key inverse  : {r1:12,.0f} keys/s/thread")
print(f"batch inversion  : {r2:12,.0f} keys/s/thread   ({r2/r1:.1f}x vs per-key)")
print(f"vs coincurve ~14,800/s/thread: {r2/14800:.1f}x")
print(f"12 threads (batch): {r2*12:,.0f} keys/s   (current python+coincurve ~180,000/s)")
print("RESULT:", "BATCH OK" if ok and miss==0 else "PROBLEM")
