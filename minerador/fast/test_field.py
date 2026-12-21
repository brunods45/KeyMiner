import ctypes, os, random

P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
HERE = os.path.dirname(os.path.abspath(__file__))
lib = ctypes.CDLL(os.path.join(HERE, "kmcore.dll"))
for fn in ("t_add","t_sub","t_mul","t_inv"):
    getattr(lib, fn).restype = None

def be(n): return n.to_bytes(32, "big")
def call2(fn, a, b):
    out = (ctypes.c_uint8*32)()
    fn(be(a % P), be(b % P), out)
    return int.from_bytes(bytes(out), "big")
def call1(fn, a):
    out = (ctypes.c_uint8*32)()
    fn(be(a % P), out)
    return int.from_bytes(bytes(out), "big")

random.seed(1)
N = 20000
bad = 0
for _ in range(N):
    a = random.randrange(P); b = random.randrange(P)
    if call2(lib.t_add, a, b) != (a + b) % P: bad += 1; print("ADD mismatch")
    if call2(lib.t_sub, a, b) != (a - b) % P: bad += 1; print("SUB mismatch")
    if call2(lib.t_mul, a, b) != (a * b) % P: bad += 1; print("MUL mismatch")

# inverse (skip 0)
for _ in range(2000):
    a = random.randrange(1, P)
    inv = call1(lib.t_inv, a)
    if (a * inv) % P != 1: bad += 1; print("INV mismatch")

# edge cases
edges = [0, 1, 2, P-1, P-2, (P-1)//2, 0xFFFFFFFF, 1<<255, (1<<256)-1]
for a in edges:
    for b in edges:
        if call2(lib.t_add, a, b) != (a + b) % P: bad += 1; print("ADD edge", a, b)
        if call2(lib.t_sub, a, b) != (a - b) % P: bad += 1; print("SUB edge", a, b)
        if call2(lib.t_mul, a, b) != (a * b) % P: bad += 1; print("MUL edge", a, b)

print("=" * 48)
print(f"random rounds: {N}, inverse rounds: 2000, edges: {len(edges)**2}")
print("MISMATCHES:", bad)
print("RESULT:", "FIELD ARITHMETIC OK" if bad == 0 else "BUGS PRESENT")
