import ctypes, os, random, time, hashlib
from coincurve import PublicKey

HERE = os.path.dirname(os.path.abspath(__file__))
lib = ctypes.CDLL(os.path.join(HERE, "kmcore.dll"))
lib.t_h160.restype = None
lib.scan_block.restype = ctypes.c_int

def be(n): return n.to_bytes(32, "big")
def ref_h160(k):
    pub = PublicKey.from_valid_secret(be(k)).format(compressed=True)
    return hashlib.new("ripemd160", hashlib.sha256(pub).digest()).digest()
def c_h160(k):
    out = (ctypes.c_uint8*20)()
    lib.t_h160(be(k), out)
    return bytes(out)

# 1) hash160 correctness vs coincurve
random.seed(7)
BAND = (1 << 70) + (1 << 70) * 285 // 1000
keys = [1, 2, 3, 255, BAND, BAND+1, BAND+262143] + [random.randrange(1<<70, 1<<71) for _ in range(4000)]
bad = sum(1 for k in keys if c_h160(k) != ref_h160(k))
print(f"hash160 vs coincurve: {len(keys)} keys, mismatches = {bad}")

# 2) scan_block finds a planted key
start = BAND + 10_000
offset_true = 777
target = ref_h160(start + offset_true)
fo = ctypes.c_uint64(0)
hit = lib.scan_block(be(start), ctypes.c_uint64(5000), target, ctypes.byref(fo))
print(f"scan_block planted: hit={hit}, offset={fo.value} (expected 777)")

# 3) scan_block returns 0 when absent
miss = lib.scan_block(be(start), ctypes.c_uint64(500), bytes(20), ctypes.byref(fo))
print(f"scan_block absent: hit={miss} (expected 0)")

# 4) benchmark single-thread keys/s
N = 120000
no_target = bytes([0xFF]*20)
t0 = time.perf_counter()
lib.scan_block(be(BAND), ctypes.c_uint64(N), no_target, ctypes.byref(fo))
dt = time.perf_counter() - t0
rate = N/dt
print("=" * 50)
print(f"compiled scan: {rate:,.0f} keys/s/thread  (per-key inverse, not yet batched)")
print(f"extrapolated 12 threads: {rate*12:,.0f} keys/s")
print("RESULT:", "POINT+HASH+SCAN OK" if bad==0 and hit==1 and fo.value==777 and miss==0 else "PROBLEM")
