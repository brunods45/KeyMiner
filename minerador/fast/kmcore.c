/* KeyMiner fast core (Option 1) - compiled C engine for the inner scan.
 * Stage 1: secp256k1 field arithmetic (mod p) in 32-bit limbs.
 * Built and verified against the pure-Python reference before adding
 * point math + hash160. Little-endian limbs: a[0] = least significant 32 bits.
 * secp256k1 prime p = 2^256 - 2^32 - 977.  2^256 === 0x1000003D1 (mod p).
 */
#include <stdint.h>
#include <string.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

typedef uint32_t fe[8];

static const uint32_t P[8] = {
    0xFFFFFC2Fu,0xFFFFFFFEu,0xFFFFFFFFu,0xFFFFFFFFu,
    0xFFFFFFFFu,0xFFFFFFFFu,0xFFFFFFFFu,0xFFFFFFFFu
};

/* a >= P ? */
static int ge_P(const uint32_t a[8]){
    for(int i=7;i>=0;i--){ if(a[i]!=P[i]) return a[i]>P[i]; }
    return 1;
}
/* a -= P  (assumes a >= P) */
static void sub_P(uint32_t a[8]){
    uint64_t br=0;
    for(int i=0;i<8;i++){
        uint64_t t = (uint64_t)a[i] - P[i] - br;
        a[i]=(uint32_t)t;
        br = (t >> 63) & 1ull;
    }
}
static void reduce_once(uint32_t a[8]){ if(ge_P(a)) sub_P(a); }

/* r = a + b (mod p) */
static void fe_add(uint32_t r[8], const uint32_t a[8], const uint32_t b[8]){
    uint64_t c=0;
    for(int i=0;i<8;i++){ uint64_t t=(uint64_t)a[i]+b[i]+c; r[i]=(uint32_t)t; c=t>>32; }
    if(c){ /* overflow 2^256 === 0x1000003D1 (mod p): add it back */
        uint64_t cc=0x1000003D1ull;
        for(int i=0;i<8 && cc;i++){ uint64_t t=(uint64_t)r[i]+(uint32_t)(cc&0xFFFFFFFFu); r[i]=(uint32_t)t; cc=(cc>>32)+(t>>32); }
    }
    reduce_once(r);
}

/* r = a - b (mod p) */
static void fe_sub(uint32_t r[8], const uint32_t a[8], const uint32_t b[8]){
    uint64_t br=0;
    for(int i=0;i<8;i++){ uint64_t t=(uint64_t)a[i]-b[i]-br; r[i]=(uint32_t)t; br=(t>>63)&1ull; }
    if(br){ /* borrow: add p */
        uint64_t c=0;
        for(int i=0;i<8;i++){ uint64_t t=(uint64_t)r[i]+P[i]+c; r[i]=(uint32_t)t; c=t>>32; }
    }
}

/* r = a * b (mod p) */
static void fe_mul(uint32_t r[8], const uint32_t a[8], const uint32_t b[8]){
    uint32_t t[16]; memset(t,0,sizeof(t));
    for(int i=0;i<8;i++){
        uint64_t carry=0;
        for(int j=0;j<8;j++){
            uint64_t cur=(uint64_t)a[i]*b[j] + t[i+j] + carry;
            t[i+j]=(uint32_t)cur; carry=cur>>32;
        }
        int k=i+8;
        while(carry){ uint64_t cur=(uint64_t)t[k]+carry; t[k]=(uint32_t)cur; carry=cur>>32; k++; }
    }
    /* fold 512 -> 256 using 2^256 === 0x1000003D1 = 2^32 + 977 */
    uint32_t A[10]; for(int i=0;i<8;i++) A[i]=t[i]; A[8]=0; A[9]=0;
    /* A += high * 977 */
    uint64_t carry=0;
    for(int i=0;i<8;i++){ uint64_t cur=(uint64_t)t[8+i]*977u + A[i] + carry; A[i]=(uint32_t)cur; carry=cur>>32; }
    A[8]=(uint32_t)carry;
    /* A += (high << 32) : add t[8+i] into A[i+1] */
    carry=0;
    for(int i=0;i<8;i++){ uint64_t cur=(uint64_t)A[i+1]+t[8+i]+carry; A[i+1]=(uint32_t)cur; carry=cur>>32; }
    A[9]=(uint32_t)carry;
    /* overflow above 256 bits: o = A[8] + A[9]*2^32 ; add o * 0x1000003D1 to A[0..7] */
    uint64_t o = (uint64_t)A[8] + ((uint64_t)A[9]<<32);
    if(o){
        uint64_t p977 = o*977u;           /* fits in 64 bits (o < 2^35) */
        uint64_t c=0, add=p977; int i=0;
        for(i=0;i<8 && (add||c);i++){ uint64_t cur=(uint64_t)A[i]+(uint32_t)(add&0xFFFFFFFFu)+c; A[i]=(uint32_t)cur; add>>=32; c=cur>>32; }
        c=0; add=o;                        /* + (o << 32): start at limb 1 */
        for(i=1;i<8 && (add||c);i++){ uint64_t cur=(uint64_t)A[i]+(uint32_t)(add&0xFFFFFFFFu)+c; A[i]=(uint32_t)cur; add>>=32; c=cur>>32; }
    }
    for(int i=0;i<8;i++) r[i]=A[i];
    reduce_once(r); reduce_once(r);
}

static void fe_sqr(uint32_t r[8], const uint32_t a[8]){ fe_mul(r,a,a); }

/* r = a^(p-2) mod p  (modular inverse via Fermat).  p-2 in big-endian bytes. */
static const uint8_t PM2[32] = {
    0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,
    0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFE,0xFF,0xFF,0xFC,0x2D
};
static void fe_inv(uint32_t r[8], const uint32_t a[8]){
    fe res; for(int i=0;i<8;i++) res[i]=0; res[0]=1;  /* res = 1 */
    for(int byte=0; byte<32; byte++){
        uint8_t e = PM2[byte];
        for(int bit=7; bit>=0; bit--){
            fe_sqr(res,res);
            if((e>>bit)&1) fe_mul(res,res,a);
        }
    }
    for(int i=0;i<8;i++) r[i]=res[i];
}

/* ---- big-endian 32-byte <-> fe helpers ---- */
static void fe_from_be(fe r, const uint8_t b[32]){
    for(int i=0;i<8;i++){
        int j=(7-i)*4;
        r[i]=((uint32_t)b[j]<<24)|((uint32_t)b[j+1]<<16)|((uint32_t)b[j+2]<<8)|((uint32_t)b[j+3]);
    }
}
static void fe_to_be(uint8_t b[32], const fe a){
    for(int i=0;i<8;i++){
        int j=(7-i)*4; uint32_t v=a[i];
        b[j]=(uint8_t)(v>>24); b[j+1]=(uint8_t)(v>>16); b[j+2]=(uint8_t)(v>>8); b[j+3]=(uint8_t)v;
    }
}

/* =========================================================================
 * secp256k1 point math (affine). a = 0, so doubling uses 3x^2 / 2y.
 * ========================================================================= */
static const fe GX = {0x16F81798u,0x59F2815Bu,0x2DCE28D9u,0x029BFCDBu,
                      0xCE870B07u,0x55A06295u,0xF9DCBBACu,0x79BE667Eu};
static const fe GY = {0xFB10D4B8u,0x9C47D08Fu,0xA6855419u,0xFD17B448u,
                      0x0E1108A8u,0x5DA4FBFCu,0x26A3C465u,0x483ADA77u};

typedef struct { fe x, y; int inf; } pt;

static int fe_eq(const fe a, const fe b){ for(int i=0;i<8;i++) if(a[i]!=b[i]) return 0; return 1; }
static void fe_copy(fe r, const fe a){ for(int i=0;i<8;i++) r[i]=a[i]; }

static void pt_double(pt *r, const pt *p){
    if(p->inf || (p->y[0]==0 && fe_eq(p->y,(fe){0}))){ r->inf=1; return; }
    fe num, den, lam, t, x3, y3, two_x;
    fe_mul(num, p->x, p->x);          /* x^2 */
    fe_add(t, num, num); fe_add(num, t, num);   /* 3x^2 */
    fe_add(den, p->y, p->y);          /* 2y */
    fe_inv(den, den);
    fe_mul(lam, num, den);            /* lambda */
    fe_mul(x3, lam, lam);             /* lambda^2 */
    fe_add(two_x, p->x, p->x);
    fe_sub(x3, x3, two_x);            /* x3 = lambda^2 - 2x */
    fe_sub(t, p->x, x3);
    fe_mul(y3, lam, t);
    fe_sub(y3, y3, p->y);             /* y3 = lambda(x - x3) - y */
    fe_copy(r->x, x3); fe_copy(r->y, y3); r->inf=0;
}

static void pt_add(pt *r, const pt *p, const pt *q){
    if(p->inf){ *r=*q; return; }
    if(q->inf){ *r=*p; return; }
    if(fe_eq(p->x, q->x)){
        if(fe_eq(p->y, q->y)){ pt_double(r, p); return; }
        r->inf=1; return;             /* P + (-P) = infinity */
    }
    fe num, den, lam, t, x3, y3;
    fe_sub(num, q->y, p->y);
    fe_sub(den, q->x, p->x);
    fe_inv(den, den);
    fe_mul(lam, num, den);
    fe_mul(x3, lam, lam);
    fe_sub(x3, x3, p->x); fe_sub(x3, x3, q->x);   /* x3 = lambda^2 - xp - xq */
    fe_sub(t, p->x, x3);
    fe_mul(y3, lam, t);
    fe_sub(y3, y3, p->y);
    fe_copy(r->x, x3); fe_copy(r->y, y3); r->inf=0;
}

/* R = k*G, k as big-endian 32 bytes (double-and-add, MSB first) */
static void scalar_mul_G(pt *r, const uint8_t k[32]){
    pt G; fe_copy(G.x, GX); fe_copy(G.y, GY); G.inf=0;
    r->inf=1;
    for(int byte=0; byte<32; byte++){
        uint8_t e=k[byte];
        for(int bit=7; bit>=0; bit--){
            pt_double(r, r);
            if((e>>bit)&1) pt_add(r, r, &G);
        }
    }
}

/* =========================================================================
 * SHA-256 and RIPEMD-160 (compact, standard)
 * ========================================================================= */
#define ROTR(x,n) (((x)>>(n))|((x)<<(32-(n))))
#define ROTL(x,n) (((x)<<(n))|((x)>>(32-(n))))

static void sha256(const uint8_t *msg, int len, uint8_t out[32]){
    static const uint32_t K[64]={
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
    uint32_t h[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    uint8_t buf[64]; int total=((len+8)/64+1)*64;
    for(int off=0; off<total; off+=64){
        uint32_t w[64];
        for(int i=0;i<64;i++){
            int idx=off+i; uint8_t b;
            if(idx<len) b=msg[idx];
            else if(idx==len) b=0x80;
            else if(idx>=total-8){ uint64_t bits=(uint64_t)len*8; b=(uint8_t)(bits>>(8*(total-1-idx))); }
            else b=0;
            buf[i]=b;
        }
        for(int i=0;i<16;i++) w[i]=((uint32_t)buf[i*4]<<24)|((uint32_t)buf[i*4+1]<<16)|((uint32_t)buf[i*4+2]<<8)|buf[i*4+3];
        for(int i=16;i<64;i++){
            uint32_t s0=ROTR(w[i-15],7)^ROTR(w[i-15],18)^(w[i-15]>>3);
            uint32_t s1=ROTR(w[i-2],17)^ROTR(w[i-2],19)^(w[i-2]>>10);
            w[i]=w[i-16]+s0+w[i-7]+s1;
        }
        uint32_t a=h[0],bb=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],hh=h[7];
        for(int i=0;i<64;i++){
            uint32_t S1=ROTR(e,6)^ROTR(e,11)^ROTR(e,25);
            uint32_t ch=(e&f)^((~e)&g);
            uint32_t t1=hh+S1+ch+K[i]+w[i];
            uint32_t S0=ROTR(a,2)^ROTR(a,13)^ROTR(a,22);
            uint32_t maj=(a&bb)^(a&c)^(bb&c);
            uint32_t t2=S0+maj;
            hh=g;g=f;f=e;e=d+t1;d=c;c=bb;bb=a;a=t1+t2;
        }
        h[0]+=a;h[1]+=bb;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=hh;
    }
    for(int i=0;i<8;i++){ out[i*4]=(uint8_t)(h[i]>>24); out[i*4+1]=(uint8_t)(h[i]>>16); out[i*4+2]=(uint8_t)(h[i]>>8); out[i*4+3]=(uint8_t)h[i]; }
}

static void ripemd160(const uint8_t *msg, int len, uint8_t out[20]){
    static const int rl[80]={0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,7,4,13,1,10,6,15,3,12,0,9,5,2,14,11,8,3,10,14,4,9,15,8,1,2,7,0,6,13,11,5,12,1,9,11,10,0,8,12,4,13,3,7,15,14,5,6,2,4,0,5,9,7,12,2,10,14,1,3,8,11,6,15,13};
    static const int rr[80]={5,14,7,0,9,2,11,4,13,6,15,8,1,10,3,12,6,11,3,7,0,13,5,10,14,15,8,12,4,9,1,2,15,5,1,3,7,14,6,9,11,8,12,2,10,0,4,13,8,6,4,1,3,11,15,0,5,12,2,13,9,7,10,14,12,15,10,4,1,5,8,7,6,2,13,14,0,3,9,11};
    static const int sl[80]={11,14,15,12,5,8,7,9,11,13,14,15,6,7,9,8,7,6,8,13,11,9,7,15,7,12,15,9,11,7,13,12,11,13,6,7,14,9,13,15,14,8,13,6,5,12,7,5,11,12,14,15,14,15,9,8,9,14,5,6,8,6,5,12,9,15,5,11,6,8,13,12,5,12,13,14,11,8,5,6};
    static const int sr[80]={8,9,9,11,13,15,15,5,7,7,8,11,14,14,12,6,9,13,15,7,12,8,9,11,7,7,12,7,6,15,13,11,9,7,15,11,8,6,6,14,12,13,5,14,13,13,7,5,15,5,8,11,14,14,6,14,6,9,12,9,12,5,15,8,8,5,12,9,12,5,14,6,8,13,6,5,15,13,11,11};
    static const uint32_t KL[5]={0x00000000,0x5a827999,0x6ed9eba1,0x8f1bbcdc,0xa953fd4e};
    static const uint32_t KR[5]={0x50a28be6,0x5c4dd124,0x6d703ef3,0x7a6d76e9,0x00000000};
    uint32_t h[5]={0x67452301,0xefcdab89,0x98badcfe,0x10325476,0xc3d2e1f0};
    uint8_t buf[64]; int total=((len+8)/64+1)*64;
    for(int off=0; off<total; off+=64){
        uint32_t X[16];
        for(int i=0;i<64;i++){
            int idx=off+i; uint8_t b;
            if(idx<len) b=msg[idx];
            else if(idx==len) b=0x80;
            else if(idx>=total-8){ uint64_t bits=(uint64_t)len*8; b=(uint8_t)(bits>>(8*(idx-(total-8)))); }
            else b=0;
            buf[i]=b;
        }
        for(int i=0;i<16;i++) X[i]=((uint32_t)buf[i*4+3]<<24)|((uint32_t)buf[i*4+2]<<16)|((uint32_t)buf[i*4+1]<<8)|buf[i*4];
        uint32_t al=h[0],bl=h[1],cl=h[2],dl=h[3],el=h[4];
        uint32_t ar=h[0],br=h[1],cr=h[2],dr=h[3],er=h[4];
        for(int j=0;j<80;j++){
            int rnd=j/16; uint32_t f,t;
            if(rnd==0) f=bl^cl^dl; else if(rnd==1) f=(bl&cl)|(~bl&dl); else if(rnd==2) f=(bl|~cl)^dl; else if(rnd==3) f=(bl&dl)|(cl&~dl); else f=bl^(cl|~dl);
            t=ROTL(al+f+X[rl[j]]+KL[rnd], sl[j])+el; al=el;el=dl;dl=ROTL(cl,10);cl=bl;bl=t;
            int rndr=j/16; uint32_t fr;
            if(rndr==0) fr=br^(cr|~dr); else if(rndr==1) fr=(br&dr)|(cr&~dr); else if(rndr==2) fr=(br|~cr)^dr; else if(rndr==3) fr=(br&cr)|(~br&dr); else fr=br^cr^dr;
            t=ROTL(ar+fr+X[rr[j]]+KR[rndr], sr[j])+er; ar=er;er=dr;dr=ROTL(cr,10);cr=br;br=t;
        }
        uint32_t tmp=h[1]+cl+dr; h[1]=h[2]+dl+er; h[2]=h[3]+el+ar; h[3]=h[4]+al+br; h[4]=h[0]+bl+cr; h[0]=tmp;
    }
    for(int i=0;i<5;i++){ out[i*4]=(uint8_t)h[i]; out[i*4+1]=(uint8_t)(h[i]>>8); out[i*4+2]=(uint8_t)(h[i]>>16); out[i*4+3]=(uint8_t)(h[i]>>24); }
}

/* hash160 of the compressed pubkey of a point -> 20 bytes */
static void h160_pt(const pt *p, uint8_t out[20]){
    uint8_t comp[33], sh[32];
    comp[0] = (p->y[0] & 1u) ? 0x03 : 0x02;
    fe_to_be(comp+1, p->x);
    sha256(comp, 33, sh);
    ripemd160(sh, 32, out);
}

/* =========================================================================
 * Exported scan: test `count` sequential keys starting at start_priv.
 * Returns 1 and sets *found_offset if a key's hash160 == target, else 0.
 * ========================================================================= */
EXPORT int scan_block(const uint8_t start_priv[32], uint64_t count,
                      const uint8_t target[20], uint64_t *found_offset){
    pt cur; scalar_mul_G(&cur, start_priv);
    pt G; fe_copy(G.x, GX); fe_copy(G.y, GY); G.inf=0;
    uint8_t h[20];
    for(uint64_t i=0;i<count;i++){
        h160_pt(&cur, h);
        if(memcmp(h, target, 20)==0){ *found_offset=i; return 1; }
        pt_add(&cur, &cur, &G);
    }
    return 0;
}

/* =========================================================================
 * Fast scan with Montgomery batch inversion: one modular inverse per BATCH
 * keys instead of one per key. Uses precomputed multiples j*G and computes
 * P0 + j*G for the whole batch, then steps the base by BATCH*G.
 * ========================================================================= */
#define BATCH 1024
static int g_tab_ready = 0;
static pt g_mult[BATCH+1];   /* g_mult[j] = j*G, j = 1..BATCH */

static void build_table(void){
    if(g_tab_ready) return;
    pt G; fe_copy(G.x,GX); fe_copy(G.y,GY); G.inf=0;
    g_mult[1]=G;
    for(int j=2;j<=BATCH;j++) pt_add(&g_mult[j], &g_mult[j-1], &G);
    g_tab_ready=1;
}

EXPORT int scan_block2(const uint8_t start_priv[32], uint64_t count,
                       const uint8_t target[20], uint64_t *found_offset){
    build_table();
    pt P0; scalar_mul_G(&P0, start_priv);
    uint8_t h[20], comp[33], sh[32];
    fe d[BATCH], pref[BATCH];
    uint64_t processed=0;
    while(processed < count){
        uint64_t rem = count - processed;
        int this_n = (rem < (uint64_t)BATCH) ? (int)rem : BATCH;
        /* key offset 0 of this batch = P0 itself */
        h160_pt(&P0, h);
        if(memcmp(h,target,20)==0){ *found_offset=processed; return 1; }
        int m = this_n - 1;   /* keys 1..m use batch inversion */
        if(m > 0){
            for(int j=1;j<=m;j++) fe_sub(d[j-1], g_mult[j].x, P0.x);
            fe_copy(pref[0], d[0]);
            for(int j=1;j<m;j++) fe_mul(pref[j], pref[j-1], d[j]);
            fe inv_all; fe_inv(inv_all, pref[m-1]);
            for(int j=m;j>=1;j--){
                fe inv_j;
                if(j==1) fe_copy(inv_j, inv_all);
                else fe_mul(inv_j, inv_all, pref[j-2]);
                fe_mul(inv_all, inv_all, d[j-1]);
                /* point P0 + j*G */
                fe num, lam, x3, y3, t;
                fe_sub(num, g_mult[j].y, P0.y);
                fe_mul(lam, num, inv_j);
                fe_mul(x3, lam, lam);
                fe_sub(x3, x3, P0.x); fe_sub(x3, x3, g_mult[j].x);
                fe_sub(t, P0.x, x3);
                fe_mul(y3, lam, t);
                fe_sub(y3, y3, P0.y);
                comp[0]=(y3[0]&1u)?0x03:0x02;
                fe_to_be(comp+1, x3);
                sha256(comp,33,sh); ripemd160(sh,32,h);
                if(memcmp(h,target,20)==0){ *found_offset=processed+(uint64_t)j; return 1; }
            }
        }
        pt_add(&P0, &P0, &g_mult[this_n]);   /* advance base by this_n*G */
        processed += (uint64_t)this_n;
    }
    return 0;
}

/* test: hash160 of key k (big-endian 32 bytes) -> 20 bytes */
EXPORT void t_h160(const uint8_t k[32], uint8_t out[20]){
    pt p; scalar_mul_G(&p, k); h160_pt(&p, out);
}

/* ---- exported test entrypoints (big-endian 32-byte in/out) ---- */
EXPORT void t_add(const uint8_t a[32], const uint8_t b[32], uint8_t out[32]){
    fe x,y,r; fe_from_be(x,a); fe_from_be(y,b); fe_add(r,x,y); fe_to_be(out,r);
}
EXPORT void t_sub(const uint8_t a[32], const uint8_t b[32], uint8_t out[32]){
    fe x,y,r; fe_from_be(x,a); fe_from_be(y,b); fe_sub(r,x,y); fe_to_be(out,r);
}
EXPORT void t_mul(const uint8_t a[32], const uint8_t b[32], uint8_t out[32]){
    fe x,y,r; fe_from_be(x,a); fe_from_be(y,b); fe_mul(r,x,y); fe_to_be(out,r);
}
EXPORT void t_inv(const uint8_t a[32], uint8_t out[32]){
    fe x,r; fe_from_be(x,a); fe_inv(r,x); fe_to_be(out,r);
}
