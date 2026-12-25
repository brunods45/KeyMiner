/* KeyMiner — varredor no NAVEGADOR (worker)
 *
 * Motor secp256k1 + SHA-256 + RIPEMD-160 proprio (sem dependencia externa).
 * Varre chaves de forma SEQUENCIAL e real: comeca num ponto, varre chave por
 * chave pra cima em lotes (com inversao em batch, a mesma ideia da GPU) e so
 * reporta como "varrido" o trecho que REALMENTE processou.
 *
 * Antes de valer qualquer coisa, roda um AUTOTESTE que reproduz carteiras ja
 * resolvidas (chave -> endereco) e prova que o laco de busca TRAVA numa chave
 * conhecida ao passar por ela. Se falhar, nao varre.
 *
 * Protocolo (postMessage):
 *   recebe {cmd:'start', startHex, target}   -> autoteste e comeca a varrer
 *   recebe {cmd:'stop'}                       -> para
 *   envia  {type:'selftest', ok, linhas}
 *   envia  {type:'tick', startHex, endHex, scanned, rate}   (~2s)
 *   envia  {type:'found', keyHex}
 *   envia  {type:'stopped'}
 *   envia  {type:'error', msg}
 */
"use strict";

// ---------------------------------------------------------------------------
// secp256k1 (aritmetica de corpo e de curva em BigInt)
// ---------------------------------------------------------------------------
const P  = (1n << 256n) - (1n << 32n) - 977n;
const Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798n;
const Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8n;
const G  = { x: Gx, y: Gy };

function mod(a) { a %= P; return a >= 0n ? a : a + P; }
function modpow(b, e, m) { b %= m; if (b < 0n) b += m; let r = 1n; while (e > 0n) { if (e & 1n) r = r * b % m; b = b * b % m; e >>= 1n; } return r; }
function inv(a) { return modpow(mod(a), P - 2n, P); }

function dbl(Pp) {
  if (Pp === null) return null;
  const lam = mod((3n * Pp.x * Pp.x) * inv(2n * Pp.y));
  const x3 = mod(lam * lam - 2n * Pp.x);
  const y3 = mod(lam * (Pp.x - x3) - Pp.y);
  return { x: x3, y: y3 };
}
function add(A, B) {
  if (A === null) return B;
  if (B === null) return A;
  if (A.x === B.x) { if (mod(A.y + B.y) === 0n) return null; return dbl(A); }
  const lam = mod((B.y - A.y) * inv(B.x - A.x));
  const x3 = mod(lam * lam - A.x - B.x);
  const y3 = mod(lam * (A.x - x3) - A.y);
  return { x: x3, y: y3 };
}
function mul(k, Pp) {
  let R = null, Q = Pp;
  while (k > 0n) { if (k & 1n) R = add(R, Q); Q = dbl(Q); k >>= 1n; }
  return R;
}

// inversao em batch (truque de Montgomery): inverte m valores com 1 inversao.
function batchInverse(arr) {
  const n = arr.length;
  const pre = new Array(n);
  pre[0] = arr[0];
  for (let i = 1; i < n; i++) pre[i] = pre[i - 1] * arr[i] % P;
  let acc = inv(pre[n - 1]);
  const out = new Array(n);
  for (let i = n - 1; i >= 1; i--) { out[i] = mod(pre[i - 1] * acc); acc = mod(acc * arr[i]); }
  out[0] = acc;
  return out;
}

// ---------------------------------------------------------------------------
// SHA-256
// ---------------------------------------------------------------------------
const K256 = new Uint32Array([
  0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
  0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
  0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
  0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
  0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
  0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
  0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
  0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2]);

// sha256 de UM bloco (mensagem de ate 55 bytes -> 1 bloco com padding).
function sha256blk(msg, len, out /*Uint8Array(32)*/) {
  const w = new Uint32Array(64);
  const b = new Uint8Array(64);
  for (let i = 0; i < len; i++) b[i] = msg[i];
  b[len] = 0x80;
  const bits = len * 8;
  b[62] = (bits >>> 8) & 0xff;
  b[63] = bits & 0xff;
  for (let i = 0; i < 16; i++)
    w[i] = (b[i*4] << 24) | (b[i*4+1] << 16) | (b[i*4+2] << 8) | b[i*4+3];
  for (let i = 16; i < 64; i++) {
    const s0 = (rotr(w[i-15],7) ^ rotr(w[i-15],18) ^ (w[i-15] >>> 3)) >>> 0;
    const s1 = (rotr(w[i-2],17) ^ rotr(w[i-2],19) ^ (w[i-2] >>> 10)) >>> 0;
    w[i] = (w[i-16] + s0 + w[i-7] + s1) >>> 0;
  }
  let a=0x6a09e667,bb=0xbb67ae85,c=0x3c6ef372,d=0xa54ff53a,
      e=0x510e527f,f=0x9b05688c,g=0x1f83d9ab,h=0x5be0cd19;
  for (let i = 0; i < 64; i++) {
    const S1 = (rotr(e,6) ^ rotr(e,11) ^ rotr(e,25)) >>> 0;
    const ch = ((e & f) ^ (~e & g)) >>> 0;
    const t1 = (h + S1 + ch + K256[i] + w[i]) >>> 0;
    const S0 = (rotr(a,2) ^ rotr(a,13) ^ rotr(a,22)) >>> 0;
    const maj = ((a & bb) ^ (a & c) ^ (bb & c)) >>> 0;
    const t2 = (S0 + maj) >>> 0;
    h=g; g=f; f=e; e=(d + t1) >>> 0; d=c; c=bb; bb=a; a=(t1 + t2) >>> 0;
  }
  const H = [(0x6a09e667+a)>>>0,(0xbb67ae85+bb)>>>0,(0x3c6ef372+c)>>>0,(0xa54ff53a+d)>>>0,
            (0x510e527f+e)>>>0,(0x9b05688c+f)>>>0,(0x1f83d9ab+g)>>>0,(0x5be0cd19+h)>>>0];
  for (let i = 0; i < 8; i++) { out[i*4]=(H[i]>>>24)&0xff; out[i*4+1]=(H[i]>>>16)&0xff; out[i*4+2]=(H[i]>>>8)&0xff; out[i*4+3]=H[i]&0xff; }
}
function rotr(x, n) { return ((x >>> n) | (x << (32 - n))) >>> 0; }

// ---------------------------------------------------------------------------
// RIPEMD-160
// ---------------------------------------------------------------------------
const RL = [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15, 7,4,13,1,10,6,15,3,12,0,9,5,2,14,11,8,
  3,10,14,4,9,15,8,1,2,7,0,6,13,11,5,12, 1,9,11,10,0,8,12,4,13,3,7,15,14,5,6,2,
  4,0,5,9,7,12,2,10,14,1,3,8,11,6,15,13];
const RR = [5,14,7,0,9,2,11,4,13,6,15,8,1,10,3,12, 6,11,3,7,0,13,5,10,14,15,8,12,4,9,1,2,
  15,5,1,3,7,14,6,9,11,8,12,2,10,0,4,13, 8,6,4,1,3,11,15,0,5,12,2,13,9,7,10,14,
  12,15,10,4,1,5,8,7,6,2,13,14,0,3,9,11];
const SL = [11,14,15,12,5,8,7,9,11,13,14,15,6,7,9,8, 7,6,8,13,11,9,7,15,7,12,15,9,11,7,13,12,
  11,13,6,7,14,9,13,15,14,8,13,6,5,12,7,5, 11,12,14,15,14,15,9,8,9,14,5,6,8,6,5,12,
  9,15,5,11,6,8,13,12,5,12,13,14,11,8,5,6];
const SR = [8,9,9,11,13,15,15,5,7,7,8,11,14,14,12,6, 9,13,15,7,12,8,9,11,7,7,12,7,6,15,13,11,
  9,7,15,11,8,6,6,14,12,13,5,14,13,13,7,5, 15,5,8,11,14,14,6,14,6,9,12,9,12,5,15,8,
  8,5,12,9,12,5,14,6,8,13,6,5,15,13,11,11];
const KL = [0x00000000,0x5a827999,0x6ed9eba1,0x8f1bbcdc,0xa953fd4e];
const KR = [0x50a28be6,0x5c4dd124,0x6d703ef3,0x7a6d76e9,0x00000000];
function rol(x, n) { return ((x << n) | (x >>> (32 - n))) >>> 0; }
function rmdF(j, x, y, z) {
  if (j < 16) return (x ^ y ^ z) >>> 0;
  if (j < 32) return ((x & y) | (~x & z)) >>> 0;
  if (j < 48) return ((x | ~y) ^ z) >>> 0;
  if (j < 64) return ((x & z) | (y & ~z)) >>> 0;
  return (x ^ (y | ~z)) >>> 0;
}
// ripemd160 de UM bloco de 32 bytes (saida do sha256) -> 20 bytes
function ripemd160_32(msg32, out /*Uint8Array(20)*/) {
  const b = new Uint8Array(64);
  b.set(msg32, 0);
  b[32] = 0x80;
  const bits = 32 * 8; // 256
  b[56] = bits & 0xff; b[57] = (bits >>> 8) & 0xff; // little-endian
  const X = new Uint32Array(16);
  for (let i = 0; i < 16; i++)
    X[i] = (b[i*4]) | (b[i*4+1] << 8) | (b[i*4+2] << 16) | (b[i*4+3] << 24);
  let al=0x67452301,bl=0xefcdab89,cl=0x98badcfe,dl=0x10325476,el=0xc3d2e1f0;
  let ar=al,br=bl,cr=cl,dr=dl,er=el;
  for (let j = 0; j < 80; j++) {
    const grp = (j / 16) | 0;
    let t = (al + rmdF(j, bl, cl, dl) + X[RL[j]] + KL[grp]) >>> 0;
    t = (rol(t, SL[j]) + el) >>> 0;
    al = el; el = dl; dl = rol(cl, 10); cl = bl; bl = t;
    const grp2 = 4 - grp;
    let u = (ar + rmdF(79 - j, br, cr, dr) + X[RR[j]] + KR[grp]) >>> 0;
    u = (rol(u, SR[j]) + er) >>> 0;
    ar = er; er = dr; dr = rol(cr, 10); cr = br; br = u;
  }
  const H = [
    (0xefcdab89 + cl + dr) >>> 0,   // h0 = h1 + CL + DR
    (0x98badcfe + dl + er) >>> 0,   // h1 = h2 + DL + ER
    (0x10325476 + el + ar) >>> 0,   // h2 = h3 + EL + AR
    (0xc3d2e1f0 + al + br) >>> 0,   // h3 = h4 + AL + BR
    (0x67452301 + bl + cr) >>> 0,   // h4 = h0 + BL + CR
  ];
  for (let i = 0; i < 5; i++) { out[i*4]=H[i]&0xff; out[i*4+1]=(H[i]>>>8)&0xff; out[i*4+2]=(H[i]>>>16)&0xff; out[i*4+3]=(H[i]>>>24)&0xff; }
}

// ---------------------------------------------------------------------------
// hash160 de uma chave publica comprimida
// ---------------------------------------------------------------------------
const _pub = new Uint8Array(33);
const _sha = new Uint8Array(32);
function hash160(px, py, out20) {
  _pub[0] = (py & 1n) ? 0x03 : 0x02;
  let x = px;
  for (let i = 32; i >= 1; i--) { _pub[i] = Number(x & 0xffn); x >>= 8n; }
  sha256blk(_pub, 33, _sha);
  ripemd160_32(_sha, out20);
}

// endereco P2PKH (base58check) a partir de um hash160 — so pro visual
const _pay = new Uint8Array(25);
const _c1 = new Uint8Array(32);
const _c2 = new Uint8Array(32);
function base58check(h20) {
  _pay[0] = 0x00;
  for (let i = 0; i < 20; i++) _pay[i + 1] = h20[i];
  sha256blk(_pay, 21, _c1);
  sha256blk(_c1, 32, _c2);
  for (let i = 0; i < 4; i++) _pay[21 + i] = _c2[i];
  let n = 0n;
  for (const b of _pay) n = (n << 8n) | BigInt(b);
  let s = "";
  while (n > 0n) { s = B58[Number(n % 58n)] + s; n /= 58n; }
  for (const b of _pay) { if (b === 0) s = "1" + s; else break; }
  return s;
}

function hexToBytes(h) {
  const n = h.length / 2, a = new Uint8Array(n);
  for (let i = 0; i < n; i++) a[i] = parseInt(h.substr(i*2, 2), 16);
  return a;
}
function eq20(a, b) { for (let i = 0; i < 20; i++) if (a[i] !== b[i]) return false; return true; }

// base58 -> hash160 (para o autoteste: tira o hash160 do endereco publico)
const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
function addrToHash160(addr) {
  let n = 0n;
  for (const ch of addr) { const d = B58.indexOf(ch); if (d < 0) throw new Error("base58"); n = n * 58n + BigInt(d); }
  let hex = n.toString(16);
  while (hex.length < 50) hex = "0" + hex;  // 25 bytes; nao perde o 0x00 da versao
  const bytes = hexToBytes(hex);            // versao(1)+hash160(20)+checksum(4)
  return bytes.slice(1, 21);
}

// ---------------------------------------------------------------------------
// laco de busca em lotes (W faixas paralelas, avanca +W por rodada)
// ---------------------------------------------------------------------------
const W = 512;                 // chaves por rodada (lotes)

// Varre a partir de start0, por ate maxKeys chaves, procurando target20.
// Chama onBatch(scannedTotal) a cada rodada. Retorna a chave achada (BigInt) ou null.
function scanLoop(start0, target20, maxKeys, onBatch, shouldStop, sampleCb) {
  // bases: p[i] = (start0 + i) * G
  const xs = new Array(W), ys = new Array(W);
  let p0 = mul(start0, G);
  xs[0] = p0.x; ys[0] = p0.y;
  for (let i = 1; i < W; i++) { const q = add({ x: xs[i-1], y: ys[i-1] }, G); xs[i] = q.x; ys[i] = q.y; }
  const Dp = mul(BigInt(W), G);
  const Dx = Dp.x, Dy = Dp.y;
  const h = new Uint8Array(20);
  const dens = new Array(W);
  let scanned = 0;
  let base = start0;
  while (scanned < maxKeys) {
    const rs = base;
    // testa as W chaves da rodada
    for (let i = 0; i < W; i++) {
      hash160(xs[i], ys[i], h);
      if (eq20(h, target20)) return rs + BigInt(i);
    }
    scanned += W;
    base += BigInt(W);
    if (onBatch) onBatch(scanned);
    if (sampleCb) sampleCb(rs, xs[0], ys[0]);
    if (shouldStop && shouldStop()) break;
    // avanca todas as W faixas em +W (soma o ponto fixo D)
    for (let i = 0; i < W; i++) dens[i] = mod(xs[i] - Dx);
    const idn = batchInverse(dens);
    for (let i = 0; i < W; i++) {
      const lam = mod((ys[i] - Dy) * idn[i]);
      const x3 = mod(lam * lam - xs[i] - Dx);
      const y3 = mod(lam * (xs[i] - x3) - ys[i]);
      xs[i] = x3; ys[i] = y3;
    }
  }
  return null;
}

// ---------------------------------------------------------------------------
// AUTOTESTE
// ---------------------------------------------------------------------------
const SOLVED = [
  [1,  0x1n,                  "1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH"],
  [5,  0x15n,                 "1E6NuFjCi27W5zoXg8TRdcSRq84zJeBW3k"],
  [10, 0x202n,                "1LeBZP5QCwwgXRtmVUvTVrraqPUokyLHqe"],
  [15, 0x68f3n,               "1QCbW9HWnwQWiQqVo5exhAnmfqKRrCRsvW"],
  [20, 0xd2c55n,              "1HsMJxNiV7TLxmoF6uJNkydxPFDog4NQum"],
  [25, 0x1fa5ee5n,            "15JhYXn6Mx3oF4Y7PcTAv2wVVAuCFFQNiP"],
  [70, 0x349b84b6431a6c4ef1n, "19YZECXj3SxEZMoUeJ1yiPsw8xANe7M7QR"],
];

function selfTest() {
  const linhas = [];
  let ok = true;
  // 1) hash160(chave) == hash160(endereco) para cada carteira resolvida
  const h = new Uint8Array(20);
  for (const [num, key, addr] of SOLVED) {
    const pt = mul(key, G);
    hash160(pt.x, pt.y, h);
    const alvo = addrToHash160(addr);
    const bom = eq20(h, alvo);
    linhas.push(`#${num} ${addr} : ${bom ? "OK" : "FALHOU"}`);
    ok = ok && bom;
  }
  // 2) o LACO de busca trava numa chave conhecida ao passar por ela
  //    (varre ~2000 chaves antes do #25 e tem que achar a chave exata)
  const key25 = 0x1fa5ee5n;
  const antes = 2000n;
  const alvo25 = addrToHash160("15JhYXn6Mx3oF4Y7PcTAv2wVVAuCFFQNiP");
  const achada = scanLoop(key25 - antes, alvo25, 5000, null, null);
  const bom2 = (achada === key25);
  linhas.push(`laco de busca (cruzar ${antes} chaves e travar no #25): ${bom2 ? "OK" : "FALHOU"}`);
  ok = ok && bom2;
  return { ok, linhas };
}

// ---------------------------------------------------------------------------
// controle
// ---------------------------------------------------------------------------
let rodando = false;

self.onmessage = (ev) => {
  const m = ev.data || {};
  if (m.cmd === "stop") { rodando = false; return; }
  if (m.cmd !== "start") return;

  // autoteste
  let st;
  try { st = selfTest(); }
  catch (e) { self.postMessage({ type: "error", msg: "autoteste: " + e.message }); return; }
  self.postMessage({ type: "selftest", ok: st.ok, linhas: st.linhas });
  if (!st.ok) return;

  const target20 = hexToBytes(m.target);
  const start0 = BigInt("0x" + String(m.startHex).replace(/^0x/, ""));
  const targetAddr = base58check(target20);
  self.postMessage({ type: "target", addr: targetAddr });
  rodando = true;

  let last = Date.now(), lastScanned = 0;
  const t0 = Date.now();
  const onBatch = (scanned) => {
    const now = Date.now();
    if (now - last >= 2000) {
      const rate = (scanned - lastScanned) / ((now - last) / 1000);
      last = now; lastScanned = scanned;
      const end = start0 + BigInt(scanned);
      self.postMessage({
        type: "tick",
        startHex: start0.toString(16),
        endHex: end.toString(16),
        scanned, rate,
      });
    }
  };
  const shouldStop = () => !rodando;

  // amostra pro visual (chave + endereco + quantos caracteres batem), ~5x/s
  let lastSample = 0;
  const hs = new Uint8Array(20);
  const sampleCb = (keyBig, px, py) => {
    const now = Date.now();
    if (now - lastSample < 180) return;
    lastSample = now;
    hash160(px, py, hs);
    const addr = base58check(hs);
    let ml = 0; const L = Math.min(addr.length, targetAddr.length);
    while (ml < L && addr[ml] === targetAddr[ml]) ml++;
    self.postMessage({ type: "sample", keyHex: keyBig.toString(16), addr, matchLen: ml });
  };

  const MAX = 10n ** 18n; // teto enorme; na pratica para no 'stop'
  let found;
  try { found = scanLoop(start0, target20, Number(MAX), onBatch, shouldStop, sampleCb); }
  catch (e) { self.postMessage({ type: "error", msg: "varredura: " + e.message }); return; }

  if (found !== null && found !== undefined) {
    self.postMessage({ type: "found", keyHex: found.toString(16) });
  }
  self.postMessage({ type: "stopped" });
};
