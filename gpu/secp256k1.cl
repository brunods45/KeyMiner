// ===========================================================================
// secp256k1.cl  -  aritmetica da curva + hashes, 100% na GPU (OpenCL C)
// Escrito do zero para o KeyMiner GPU. Limbs: 8 x uint32, little-endian
// (limb[0] = 32 bits menos significativos).
//
// p = 2^256 - 2^32 - 977  (primo da secp256k1)
// 2^256 ≡ 2^32 + 977  (mod p)  -> usado na reducao rapida
// ===========================================================================

typedef uint u256[8];

#define GRP 32   // chaves por thread no modo lote (1 inverso por grupo)

__constant uint P[8] = {
    0xFFFFFC2Fu, 0xFFFFFFFEu, 0xFFFFFFFFu, 0xFFFFFFFFu,
    0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu
};

// ---------------------------------------------------------------------------
// comparacoes / copia
// ---------------------------------------------------------------------------
inline void f_copy(u256 r, const u256 a){ for (int i=0;i<8;i++) r[i]=a[i]; }
inline void f_zero(u256 r){ for (int i=0;i<8;i++) r[i]=0; }

inline int ge_p(const u256 a){            // a >= p ?
    for (int i=7;i>=0;i--){
        if (a[i] > P[i]) return 1;
        if (a[i] < P[i]) return 0;
    }
    return 1; // igual
}

inline int is_zero(const u256 a){
    uint z=0; for(int i=0;i<8;i++) z|=a[i]; return z==0;
}

inline int f_eq(const u256 a, const u256 b){
    for(int i=0;i<8;i++) if(a[i]!=b[i]) return 0; return 1;
}

// subtrai p de a (assume a >= p)
inline void sub_p(u256 a){
    ulong borrow=0;
    for(int i=0;i<8;i++){
        ulong t = (ulong)a[i] - (ulong)P[i] - borrow;
        a[i] = (uint)t;
        borrow = (t >> 63) & 1ul;   // 1 se houve emprestimo
    }
}

// ---------------------------------------------------------------------------
// soma / subtracao modular
// ---------------------------------------------------------------------------
inline void f_add(u256 r, const u256 a, const u256 b){
    ulong carry=0;
    for(int i=0;i<8;i++){
        ulong t=(ulong)a[i]+(ulong)b[i]+carry;
        r[i]=(uint)t; carry=t>>32;
    }
    // se estourou 2^256, soma 0x1000003D1 (= 2^256 mod p) e normaliza
    if (carry){
        ulong c=0x3D1ul;                 // 977
        ulong k=0;
        for(int i=0;i<8;i++){
            ulong t=(ulong)r[i]+c+k;
            r[i]=(uint)t; k=t>>32; c=0;
        }
        // + (carry<<32) no limb1 (parte 2^32 de 0x1000003D1), carry sempre 1 aqui
        ulong t=(ulong)r[1]+1ul; r[1]=(uint)t; ulong kk=t>>32;
        for(int i=2;i<8 && kk;i++){ t=(ulong)r[i]+kk; r[i]=(uint)t; kk=t>>32; }
    }
    if (ge_p(r)) sub_p(r);
}

inline void f_sub(u256 r, const u256 a, const u256 b){
    ulong borrow=0;
    for(int i=0;i<8;i++){
        ulong t=(ulong)a[i]-(ulong)b[i]-borrow;
        r[i]=(uint)t; borrow=(t>>63)&1ul;
    }
    if (borrow){ // a<b: soma p
        ulong carry=0;
        for(int i=0;i<8;i++){
            ulong t=(ulong)r[i]+(ulong)P[i]+carry;
            r[i]=(uint)t; carry=t>>32;
        }
    }
}

// ---------------------------------------------------------------------------
// multiplicacao completa 256x256 -> 512 bits (16 limbs), operand scanning
// ---------------------------------------------------------------------------
inline void mul_full(const u256 a, const u256 b, uint out[16]){
    for(int i=0;i<16;i++) out[i]=0;
    for(int i=0;i<8;i++){
        ulong carry=0;
        for(int j=0;j<8;j++){
            ulong t=(ulong)a[i]*(ulong)b[j]+(ulong)out[i+j]+carry;
            out[i+j]=(uint)t; carry=t>>32;
        }
        int k=i+8;
        while(carry){ ulong t=(ulong)out[k]+carry; out[k]=(uint)t; carry=t>>32; k++; }
    }
}

// adiciona o vetor v[n] em out a partir do offset, propaga carry
inline void add_at(uint out[16], int offset, const uint v[9], int n){
    ulong carry=0; int k=offset;
    for(int i=0;i<n;i++,k++){
        ulong t=(ulong)out[k]+(ulong)v[i]+carry;
        out[k]=(uint)t; carry=t>>32;
    }
    while(carry && k<16){ ulong t=(ulong)out[k]+carry; out[k]=(uint)t; carry=t>>32; k++; }
}

// reduz 512 bits (prod[16]) -> 256 bits mod p (em r)
inline void reduce512(uint prod[16], u256 r){
    // enquanto houver parte alta (limbs 8..15), dobra: H*(2^32+977) nos limbs baixos
    for(int iter=0; iter<4; iter++){
        int any=0;
        for(int i=8;i<16;i++) if(prod[i]){ any=1; break; }
        if(!any) break;
        uint H[8];
        for(int i=0;i<8;i++){ H[i]=prod[i+8]; prod[i+8]=0; }
        // H*977 -> hc[9]
        uint hc[9]; ulong carry=0;
        for(int i=0;i<8;i++){ ulong t=(ulong)H[i]*977ul+carry; hc[i]=(uint)t; carry=t>>32; }
        hc[8]=(uint)carry;
        add_at(prod, 0, hc, 9);     // + H*977
        add_at(prod, 1, H,  8);     // + H<<32
    }
    for(int i=0;i<8;i++) r[i]=prod[i];
    // normaliza (pode precisar subtrair p ate 2x)
    if (ge_p(r)) sub_p(r);
    if (ge_p(r)) sub_p(r);
}

inline void f_mul(u256 r, const u256 a, const u256 b){
    uint prod[16];
    mul_full(a,b,prod);
    reduce512(prod,r);
}
inline void f_sqr(u256 r, const u256 a){ f_mul(r,a,a); }

// ---------------------------------------------------------------------------
// inverso modular via Fermat: a^(p-2) mod p  (square-and-multiply, MSB->LSB)
// p-2 = 0xFFFF...FEFFFFFC2D
// ---------------------------------------------------------------------------
__constant uint P_MINUS_2[8] = {
    0xFFFFFC2Du, 0xFFFFFFFEu, 0xFFFFFFFFu, 0xFFFFFFFFu,
    0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu
};

inline void f_inv(u256 r, const u256 a){
    u256 res; f_zero(res); res[0]=1;        // res = 1
    u256 base; f_copy(base,a);
    // percorre bits do expoente do mais alto pro mais baixo
    for(int i=255;i>=0;i--){
        f_sqr(res,res);
        uint bit = (P_MINUS_2[i>>5] >> (i & 31)) & 1u;
        if(bit){ f_mul(res,res,base); }
    }
    f_copy(r,res);
}

// ===========================================================================
// Curva eliptica (coordenadas afins). a=0, b=7.  G = gerador.
// ===========================================================================
__constant uint GX[8] = {
    0x16F81798u,0x59F2815Bu,0x2DCE28D9u,0x029BFCDBu,
    0xCE870B07u,0x55A06295u,0xF9DCBBACu,0x79BE667Eu
};
__constant uint GY[8] = {
    0xFB10D4B8u,0x9C47D08Fu,0xA6855419u,0xFD17B448u,
    0x0E1108A8u,0x5DA4FBFCu,0x26A3C465u,0x483ADA77u
};

// Pontos afins representados por DOIS u256 separados (x,y). Sem struct:
// o compilador Polaris miscompila struct-com-array mutado em laco.

// (rx,ry) = 2*(px,py).  Seguro mesmo com rx==px / ry==py.
inline void ec_double(u256 rx, u256 ry, const u256 px, const u256 py){
    u256 lam,t,t2,num,den,di,x3,y3;
    f_sqr(t,px); f_add(num,t,t); f_add(num,num,t);   // 3x^2
    f_add(den,py,py);                                 // 2y
    f_inv(di,den);
    f_mul(lam,num,di);                                // lam = 3x^2/2y
    f_sqr(t,lam); f_add(t2,px,px); f_sub(x3,t,t2);    // x3 = lam^2 - 2x
    f_sub(t,px,x3); f_mul(t,lam,t); f_sub(y3,t,py);   // y3 = lam(x-x3)-y
    f_copy(rx,x3); f_copy(ry,y3);
}

// (rx,ry) = (px,py)+(qx,qy),  px!=qx.  Seguro com rx==px / ry==py.
inline void ec_add(u256 rx, u256 ry, const u256 px, const u256 py,
                   const u256 qx, const u256 qy){
    u256 lam,t,num,den,di,x3,y3;
    f_sub(num,qy,py); f_sub(den,qx,px);               // (y2-y1)/(x2-x1)
    f_inv(di,den);
    f_mul(lam,num,di);
    f_sqr(t,lam); f_sub(t,t,px); f_sub(x3,t,qx);      // x3 = lam^2 - x1 - x2
    f_sub(t,px,x3); f_mul(t,lam,t); f_sub(y3,t,py);   // y3 = lam(x1-x3)-y1
    f_copy(rx,x3); f_copy(ry,y3);
}

// (rx,ry) = k*G  (double-and-add) SEM ponto infinito: comeca no bit mais alto.
// Vale para 1 <= k < ordem (chaves do #71 sao >= 2^70).
inline void scalar_mul(u256 rx, u256 ry, const u256 k){
    u256 gx,gy;
    for(int i=0;i<8;i++){ gx[i]=GX[i]; gy[i]=GY[i]; }
    int top=-1;
    for(int i=255;i>=0;i--){ if((k[i>>5]>>(i&31))&1u){ top=i; break; } }
    if(top<0){ f_zero(rx); f_zero(ry); return; }      // k == 0
    f_copy(rx,gx); f_copy(ry,gy);                     // bit mais alto -> R = G
    for(int i=top-1;i>=0;i--){
        u256 tx,ty; ec_double(tx,ty, rx,ry); f_copy(rx,tx); f_copy(ry,ty);
        if((k[i>>5]>>(i&31))&1u){
            u256 sx,sy; ec_add(sx,sy, rx,ry, gx,gy); f_copy(rx,sx); f_copy(ry,sy);
        }
    }
}

__kernel void k_scalar(__global const uint *K, __global uint *RX, __global uint *RY){
    int gid=get_global_id(0);
    u256 k; for(int i=0;i<8;i++) k[i]=K[gid*8+i];
    u256 rx,ry; scalar_mul(rx,ry,k);
    for(int i=0;i<8;i++){ RX[gid*8+i]=rx[i]; RY[gid*8+i]=ry[i]; }
}

// ===========================================================================
// SHA-256 (uma unica mensagem de 33 bytes -> 1 bloco) e RIPEMD-160 (32 bytes)
// ===========================================================================
__constant uint K256[64]={
0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u};

inline uint rotr(uint x,uint n){ return (x>>n)|(x<<(32u-n)); }
inline uint rol (uint x,uint n){ return (x<<n)|(x>>(32u-n)); }

// digest de 33 bytes -> 8 palavras (big-endian) em H[8]
inline void sha256_33(const uchar msg[33], uint H[8]){
    uchar b[64];
    for(int i=0;i<33;i++) b[i]=msg[i];
    b[33]=0x80; for(int i=34;i<64;i++) b[i]=0;
    b[62]=0x01; b[63]=0x08;                 // comprimento = 264 bits
    uint w[64];
    for(int i=0;i<16;i++)
        w[i]=((uint)b[4*i]<<24)|((uint)b[4*i+1]<<16)|((uint)b[4*i+2]<<8)|(uint)b[4*i+3];
    for(int i=16;i<64;i++){
        uint s0=rotr(w[i-15],7)^rotr(w[i-15],18)^(w[i-15]>>3);
        uint s1=rotr(w[i-2],17)^rotr(w[i-2],19)^(w[i-2]>>10);
        w[i]=w[i-16]+s0+w[i-7]+s1;
    }
    uint a=0x6a09e667u,bb=0xbb67ae85u,c=0x3c6ef372u,d=0xa54ff53au,
         e=0x510e527fu,f=0x9b05688cu,g=0x1f83d9abu,h=0x5be0cd19u;
    for(int i=0;i<64;i++){
        uint S1=rotr(e,6)^rotr(e,11)^rotr(e,25);
        uint ch=(e&f)^((~e)&g);
        uint t1=h+S1+ch+K256[i]+w[i];
        uint S0=rotr(a,2)^rotr(a,13)^rotr(a,22);
        uint maj=(a&bb)^(a&c)^(bb&c);
        uint t2=S0+maj;
        h=g; g=f; f=e; e=d+t1; d=c; c=bb; bb=a; a=t1+t2;
    }
    H[0]=a+0x6a09e667u; H[1]=bb+0xbb67ae85u; H[2]=c+0x3c6ef372u; H[3]=d+0xa54ff53au;
    H[4]=e+0x510e527fu; H[5]=f+0x9b05688cu; H[6]=g+0x1f83d9abu; H[7]=h+0x5be0cd19u;
}

// seletores / rotacoes / constantes do RIPEMD-160
__constant uchar RL[80]={
0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,
7,4,13,1,10,6,15,3,12,0,9,5,2,14,11,8,
3,10,14,4,9,15,8,1,2,7,0,6,13,11,5,12,
1,9,11,10,0,8,12,4,13,3,7,15,14,5,6,2,
4,0,5,9,7,12,2,10,14,1,3,8,11,6,15,13};
__constant uchar RR[80]={
5,14,7,0,9,2,11,4,13,6,15,8,1,10,3,12,
6,11,3,7,0,13,5,10,14,15,8,12,4,9,1,2,
15,5,1,3,7,14,6,9,11,8,12,2,10,0,4,13,
8,6,4,1,3,11,15,0,5,12,2,13,9,7,10,14,
12,15,10,4,1,5,8,7,6,2,13,14,0,3,9,11};
__constant uchar SL[80]={
11,14,15,12,5,8,7,9,11,13,14,15,6,7,9,8,
7,6,8,13,11,9,7,15,7,12,15,9,11,7,13,12,
11,13,6,7,14,9,13,15,14,8,13,6,5,12,7,5,
11,12,14,15,14,15,9,8,9,14,5,6,8,6,5,12,
9,15,5,11,6,8,13,12,5,12,13,14,11,8,5,6};
__constant uchar SR[80]={
8,9,9,11,13,15,15,5,7,7,8,11,14,14,12,6,
9,13,15,7,12,8,9,11,7,7,12,7,6,15,13,11,
9,7,15,11,8,6,6,14,12,13,5,14,13,13,7,5,
15,5,8,11,14,14,6,14,6,9,12,9,12,5,15,8,
8,5,12,9,12,5,14,6,8,13,6,5,15,13,11,11};
__constant uint KL[5]={0x00000000u,0x5A827999u,0x6ED9EBA1u,0x8F1BBCDCu,0xA953FD4Eu};
__constant uint KR[5]={0x50A28BE6u,0x5C4DD124u,0x6D703EF3u,0x7A6D76E9u,0x00000000u};

inline uint rmd_f(int j,uint x,uint y,uint z){
    if(j<16) return x^y^z;
    if(j<32) return (x&y)|(~x&z);
    if(j<48) return (x|~y)^z;
    if(j<64) return (x&z)|(y&~z);
    return x^(y|~z);
}

// RIPEMD-160 de 32 bytes -> 5 palavras (little-endian) em H[5]
inline void ripemd160_32(const uchar msg[32], uint H[5]){
    uchar b[64];
    for(int i=0;i<32;i++) b[i]=msg[i];
    b[32]=0x80; for(int i=33;i<64;i++) b[i]=0;
    b[56]=0x00; b[57]=0x01;                 // comprimento = 256 bits (little-endian)
    uint X[16];
    for(int i=0;i<16;i++)
        X[i]=(uint)b[4*i]|((uint)b[4*i+1]<<8)|((uint)b[4*i+2]<<16)|((uint)b[4*i+3]<<24);
    uint al=0x67452301u,bl=0xefcdab89u,cl=0x98badcfeu,dl=0x10325476u,el=0xc3d2e1f0u;
    uint ar=al,br=bl,cr=cl,dr=dl,er=el;
    for(int j=0;j<80;j++){
        uint t=rol(al+rmd_f(j,bl,cl,dl)+X[RL[j]]+KL[j>>4],SL[j])+el;
        al=el; el=dl; dl=rol(cl,10); cl=bl; bl=t;
        t=rol(ar+rmd_f(79-j,br,cr,dr)+X[RR[j]]+KR[j>>4],SR[j])+er;
        ar=er; er=dr; dr=rol(cr,10); cr=br; br=t;
    }
    uint h0=0x67452301u,h1=0xefcdab89u,h2=0x98badcfeu,h3=0x10325476u,h4=0xc3d2e1f0u;
    H[0]=h1+cl+dr; H[1]=h2+dl+er; H[2]=h3+el+ar; H[3]=h4+al+br; H[4]=h0+bl+cr;
}

// extrai o byte big-endian i (0=mais significativo) de um u256
inline uchar u256_be_byte(const u256 v, int i){
    int bit=(31-i);
    return (uchar)((v[bit>>2] >> ((bit&3)*8)) & 0xffu);
}

// hash160(pubkey comprimida de (x,y)) -> 20 bytes em out[20]
inline void hash160_pub(const u256 x, const u256 y, uchar out[20]){
    uchar pub[33];
    pub[0]=(y[0]&1u)?0x03:0x02;
    for(int i=0;i<32;i++) pub[1+i]=u256_be_byte(x,i);
    uint sh[8];
    sha256_33(pub, sh);
    uchar s[32];
    for(int i=0;i<8;i++){ s[4*i]=(uchar)(sh[i]>>24); s[4*i+1]=(uchar)(sh[i]>>16);
                          s[4*i+2]=(uchar)(sh[i]>>8); s[4*i+3]=(uchar)sh[i]; }
    uint rm[5];
    ripemd160_32(s, rm);
    for(int i=0;i<5;i++){ out[4*i]=(uchar)rm[i]; out[4*i+1]=(uchar)(rm[i]>>8);
                          out[4*i+2]=(uchar)(rm[i]>>16); out[4*i+3]=(uchar)(rm[i]>>24); }
}

// soma um inteiro de 64 bits em a (little-endian)
inline void u256_add_u64(u256 a, ulong v){
    ulong t=(ulong)a[0]+(v & 0xffffffffu); a[0]=(uint)t; ulong c=t>>32;
    t=(ulong)a[1]+(v>>32)+c; a[1]=(uint)t; c=t>>32;
    for(int i=2;i<8 && c;i++){ t=(ulong)a[i]+c; a[i]=(uint)t; c=t>>32; }
}

// ===========================================================================
// KERNEL DE BUSCA: cada thread testa 'steps' chaves consecutivas.
//   chave inicial = START + gid*steps ; anda +G a cada passo.
// Compara o hash160 ao alvo T (5 palavras little-endian). Ao achar, grava a
// chave em foundkey e marca found=1 (atomico).
// ===========================================================================
// INIT: cada thread calcula seu ponto inicial  (START + gid*steps)*G  -> IX,IY
__kernel void k_init(__global const uint *START, const uint steps,
                     __global uint *IX, __global uint *IY){
    int gid=get_global_id(0);
    u256 k; for(int i=0;i<8;i++) k[i]=START[i];
    u256_add_u64(k, (ulong)gid * (ulong)steps);
    u256 x,y; scalar_mul(x,y,k);
    for(int i=0;i<8;i++){ IX[gid*8+i]=x[i]; IY[gid*8+i]=y[i]; }
}

// BUSCA (so stepping, SEM scalar_mul): recebe o ponto inicial pronto de k_init.
__kernel void k_search2(__global const uint *IX, __global const uint *IY,
                        const uint steps, __global const uint *START,
                        __global const uint *T,
                        __global volatile uint *found, __global uint *foundkey){
    int gid=get_global_id(0);
    u256 x,y; for(int i=0;i<8;i++){ x[i]=IX[gid*8+i]; y[i]=IY[gid*8+i]; }
    u256 cur; for(int i=0;i<8;i++) cur[i]=START[i];
    u256_add_u64(cur, (ulong)gid * (ulong)steps);
    u256 gx,gy; for(int i=0;i<8;i++){ gx[i]=GX[i]; gy[i]=GY[i]; }
    uint t0=T[0],t1=T[1],t2=T[2],t3=T[3],t4=T[4];
    for(uint s=0; s<steps; s++){
        uchar h[20]; hash160_pub(x,y,h);
        uint e0=(uint)h[0]|((uint)h[1]<<8)|((uint)h[2]<<16)|((uint)h[3]<<24);
        uint e1=(uint)h[4]|((uint)h[5]<<8)|((uint)h[6]<<16)|((uint)h[7]<<24);
        uint e2=(uint)h[8]|((uint)h[9]<<8)|((uint)h[10]<<16)|((uint)h[11]<<24);
        uint e3=(uint)h[12]|((uint)h[13]<<8)|((uint)h[14]<<16)|((uint)h[15]<<24);
        uint e4=(uint)h[16]|((uint)h[17]<<8)|((uint)h[18]<<16)|((uint)h[19]<<24);
        if(e0==t0 && e1==t1 && e2==t2 && e3==t3 && e4==t4){
            if(atomic_cmpxchg(found,0u,1u)==0u)
                for(int i=0;i<8;i++) foundkey[i]=cur[i];
        }
        u256 nx,ny; ec_add(nx,ny, x,y, gx,gy); f_copy(x,nx); f_copy(y,ny);
        u256_add_u64(cur,1);
    }
}

// ===========================================================================
// MODO LOTE (batch Montgomery): cada thread cuida de GRP chaves e gasta UM
// inverso modular por passo para o grupo inteiro.  Layout dos pontos:
//   slot(j,gid) = j*NT + gid   (j = 0..GRP-1, NT = numero de threads)
// ===========================================================================

// expande um bloco: pontos[dst_off+gid] = pontos[src_off+gid] + G (so ec_add)
__kernel void k_expand(__global uint *IX, __global uint *IY,
                       const uint src_off, const uint dst_off){
    uint g=get_global_id(0);
    uint s=(src_off+g)*8, d=(dst_off+g)*8;
    u256 x,y,gx,gy;
    for(int i=0;i<8;i++){ x[i]=IX[s+i]; y[i]=IY[s+i]; gx[i]=GX[i]; gy[i]=GY[i]; }
    u256 nx,ny;
    // Se o ponto == G (chave inicial 1), somar G e' DOBRAR: ec_add divide por
    // (xG - xG)=0 e daria lixo. No #71 (chaves >= 2^70) isso nunca ocorre; so
    // aparece se a varredura comecar na chave 1 (ex.: teste de puzzles baixos).
    if(f_eq(x,gx)) ec_double(nx,ny, x,y);
    else           ec_add(nx,ny, x,y, gx,gy);
    for(int i=0;i<8;i++){ IX[d+i]=nx[i]; IY[d+i]=ny[i]; }
}

// busca em lote: anda o grupo inteiro somando o ponto D=(xD,yD) a cada passo,
// com UM inverso para os GRP pontos (truque de Montgomery).
// stride = NT*GRP (de quanto cada chave avanca por passo).
__kernel void k_search_grp(__global uint *IX, __global uint *IY,
                           const uint steps, __global const uint *DPT,
                           __global const uint *START, const uint stride,
                           __global const uint *T,
                           __global volatile uint *found, __global uint *foundkey){
    uint gid=get_global_id(0);
    uint NT =get_global_size(0);
    u256 Px[GRP], Py[GRP], cur[GRP];
    u256 xD,yD;
    for(int i=0;i<8;i++){ xD[i]=DPT[i]; yD[i]=DPT[8+i]; }
    uint t0=T[0],t1=T[1],t2=T[2],t3=T[3],t4=T[4];
    for(int j=0;j<GRP;j++){
        uint slot=(uint)j*NT+gid;
        for(int i=0;i<8;i++){ Px[j][i]=IX[slot*8+i]; Py[j][i]=IY[slot*8+i]; }
        for(int i=0;i<8;i++) cur[j][i]=START[i];
        u256_add_u64(cur[j], (ulong)gid*(ulong)GRP + (ulong)j);
    }
    for(uint s=0; s<steps; s++){
        // --- checa os GRP pontos atuais ---
        for(int j=0;j<GRP;j++){
            uchar h[20]; hash160_pub(Px[j],Py[j],h);
            uint e0=(uint)h[0]|((uint)h[1]<<8)|((uint)h[2]<<16)|((uint)h[3]<<24);
            uint e1=(uint)h[4]|((uint)h[5]<<8)|((uint)h[6]<<16)|((uint)h[7]<<24);
            uint e2=(uint)h[8]|((uint)h[9]<<8)|((uint)h[10]<<16)|((uint)h[11]<<24);
            uint e3=(uint)h[12]|((uint)h[13]<<8)|((uint)h[14]<<16)|((uint)h[15]<<24);
            uint e4=(uint)h[16]|((uint)h[17]<<8)|((uint)h[18]<<16)|((uint)h[19]<<24);
            if(e0==t0&&e1==t1&&e2==t2&&e3==t3&&e4==t4){
                if(atomic_cmpxchg(found,0u,1u)==0u)
                    for(int i=0;i<8;i++) foundkey[i]=cur[j][i];
            }
        }
        // --- batch add D a todos os GRP pontos (um inverso) ---
        u256 d[GRP], pre[GRP];
        for(int j=0;j<GRP;j++) f_sub(d[j], xD, Px[j]);       // xD - xPj
        f_copy(pre[0], d[0]);
        for(int j=1;j<GRP;j++) f_mul(pre[j], pre[j-1], d[j]);
        u256 acc; f_inv(acc, pre[GRP-1]);
        for(int j=GRP-1;j>=0;j--){
            u256 invj;
            if(j>0){ f_mul(invj, acc, pre[j-1]); f_mul(acc, acc, d[j]); }
            else   { f_copy(invj, acc); }
            u256 lam,t,nx,ny;
            f_sub(t, yD, Py[j]); f_mul(lam, t, invj);        // lam=(yD-yPj)/(xD-xPj)
            f_sqr(t, lam); f_sub(t, t, Px[j]); f_sub(nx, t, xD);
            f_sub(t, Px[j], nx); f_mul(t, lam, t); f_sub(ny, t, Py[j]);
            f_copy(Px[j], nx); f_copy(Py[j], ny);
            u256_add_u64(cur[j], (ulong)stride);
        }
    }
    // grava os pontos avancados de volta
    for(int j=0;j<GRP;j++){
        uint slot=(uint)j*NT+gid;
        for(int i=0;i<8;i++){ IX[slot*8+i]=Px[j][i]; IY[slot*8+i]=Py[j][i]; }
    }
}

// DEBUG: k*G e depois um unico +G
__kernel void k_step(__global const uint *K, __global uint *RX, __global uint *RY){
    int gid=get_global_id(0);
    u256 k; for(int i=0;i<8;i++) k[i]=K[gid*8+i];
    u256 x,y; scalar_mul(x,y,k);
    u256 gx,gy; for(int i=0;i<8;i++){ gx[i]=GX[i]; gy[i]=GY[i]; }
    u256 nx,ny; ec_add(nx,ny, x,y, gx,gy);
    for(int i=0;i<8;i++){ RX[gid*8+i]=nx[i]; RY[gid*8+i]=ny[i]; }
}

__kernel void k_search(__global const uint *START, const uint steps,
                        __global const uint *T,
                        __global volatile uint *found, __global uint *foundkey){
    int gid=get_global_id(0);
    u256 k; for(int i=0;i<8;i++) k[i]=START[i];
    u256_add_u64(k, (ulong)gid * (ulong)steps);
    u256 x,y; scalar_mul(x,y,k);
    u256 cur; for(int i=0;i<8;i++) cur[i]=k[i];
    u256 gx,gy; for(int i=0;i<8;i++){ gx[i]=GX[i]; gy[i]=GY[i]; }
    uint t0=T[0],t1=T[1],t2=T[2],t3=T[3],t4=T[4];
    for(uint s=0; s<steps; s++){
        uchar h[20]; hash160_pub(x,y,h);
        uint e0=(uint)h[0]|((uint)h[1]<<8)|((uint)h[2]<<16)|((uint)h[3]<<24);
        uint e1=(uint)h[4]|((uint)h[5]<<8)|((uint)h[6]<<16)|((uint)h[7]<<24);
        uint e2=(uint)h[8]|((uint)h[9]<<8)|((uint)h[10]<<16)|((uint)h[11]<<24);
        uint e3=(uint)h[12]|((uint)h[13]<<8)|((uint)h[14]<<16)|((uint)h[15]<<24);
        uint e4=(uint)h[16]|((uint)h[17]<<8)|((uint)h[18]<<16)|((uint)h[19]<<24);
        if(e0==t0 && e1==t1 && e2==t2 && e3==t3 && e4==t4){
            if(atomic_cmpxchg(found,0u,1u)==0u)
                for(int i=0;i<8;i++) foundkey[i]=cur[i];
        }
        u256 nx,ny; ec_add(nx,ny, x,y, gx,gy); f_copy(x,nx); f_copy(y,ny);
        u256_add_u64(cur,1);
    }
}

// ===========================================================================
// Kernels de TESTE (verificados contra Python)
// ===========================================================================
// k -> hash160 da chave publica comprimida (20 bytes empacotados em 5 uint)
__kernel void k_h160(__global const uint *K, __global uint *OUT){
    int gid=get_global_id(0);
    u256 k; for(int i=0;i<8;i++) k[i]=K[gid*8+i];
    u256 x,y; scalar_mul(x,y,k);
    uchar h[20]; hash160_pub(x,y,h);
    for(int i=0;i<5;i++)
        OUT[gid*5+i]=(uint)h[4*i]|((uint)h[4*i+1]<<8)|((uint)h[4*i+2]<<16)|((uint)h[4*i+3]<<24);
}

__kernel void k_fmul(__global const uint *A, __global const uint *B, __global uint *R){
    int g=get_global_id(0);
    u256 a,b,r;
    for(int i=0;i<8;i++){ a[i]=A[g*8+i]; b[i]=B[g*8+i]; }
    f_mul(r,a,b);
    for(int i=0;i<8;i++) R[g*8+i]=r[i];
}

__kernel void k_fadd(__global const uint *A, __global const uint *B, __global uint *R){
    int g=get_global_id(0);
    u256 a,b,r;
    for(int i=0;i<8;i++){ a[i]=A[g*8+i]; b[i]=B[g*8+i]; }
    f_add(r,a,b);
    for(int i=0;i<8;i++) R[g*8+i]=r[i];
}

__kernel void k_finv(__global const uint *A, __global uint *R){
    int g=get_global_id(0);
    u256 a,r;
    for(int i=0;i<8;i++) a[i]=A[g*8+i];
    f_inv(r,a);
    for(int i=0;i<8;i++) R[g*8+i]=r[i];
}
