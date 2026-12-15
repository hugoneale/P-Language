#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec/1e6;}
/* ---- kernels ---- */
static void fill(uint8_t*s,size_t n){uint64_t x=88172645463325252ULL;for(size_t i=0;i<n;i++){x=x*6364136223846793005ULL+1442695040888963407ULL;s[i]=(uint8_t)(x>>56);}}
static uint64_t fnv(const uint8_t*s,size_t n,uint64_t h){for(size_t i=0;i<n;i++){h^=s[i];h*=0x100000001b3ULL;}return h;}
static int64_t fib(int64_t n){return n<2?n:fib(n-1)+fib(n-2);}
static int64_t sieve(uint8_t*s,size_t n){for(size_t i=2;i*i<n;i++)if(!s[i])for(size_t j=i*i;j<n;j+=i)s[j]=1;int64_t c=0;for(size_t i=2;i<n;i++)if(!s[i])c++;return c;}
static uint8_t get(const uint8_t*s,size_t i){return s[i];}
static volatile int64_t sink;
static int64_t rec(int64_t n){sink=n;return rec(n+1)+sink;}
static const uint32_t K256[64]={0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
static const uint32_t H256[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
#define ROR(x,n) (((x)>>(n))|((x)<<(32-(n))))
static void sha256(uint32_t*ctx,const uint8_t*d,size_t len){
  uint32_t*h=ctx,*w=ctx+8;
  for(size_t b=0;b<len/64;b++,d+=64){
    for(int t=0;t<16;t++)w[t]=(uint32_t)d[4*t]<<24|(uint32_t)d[4*t+1]<<16|(uint32_t)d[4*t+2]<<8|d[4*t+3];
    for(int t=16;t<64;t++){uint32_t s0=ROR(w[t-15],7)^ROR(w[t-15],18)^(w[t-15]>>3),s1=ROR(w[t-2],17)^ROR(w[t-2],19)^(w[t-2]>>10);w[t]=w[t-16]+s0+w[t-7]+s1;}
    uint32_t a=h[0],b_=h[1],c=h[2],dd=h[3],e=h[4],f=h[5],g=h[6],hh=h[7];
    for(int t=0;t<64;t++){uint32_t S1=ROR(e,6)^ROR(e,11)^ROR(e,25),ch=(e&f)^(~e&g),t1=hh+S1+ch+K256[t]+w[t],S0=ROR(a,2)^ROR(a,13)^ROR(a,22),mj=(a&b_)^(a&c)^(b_&c),t2=S0+mj;
      hh=g;g=f;f=e;e=dd+t1;dd=c;c=b_;b_=a;a=t1+t2;}
    h[0]+=a;h[1]+=b_;h[2]+=c;h[3]+=dd;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=hh;}}
static void fill64(uint64_t*a,size_t n){uint64_t x=88172645463325252ULL;for(size_t i=0;i<n;i++){x=x*6364136223846793005ULL+1442695040888963407ULL;a[i]=x>>32;}}
static void qs(uint64_t*a,int64_t lo,int64_t hi){while(lo<hi){uint64_t p=a[(lo+hi)>>1];int64_t i=lo,j=hi;while(i<=j){while(a[i]<p)i++;while(a[j]>p)j--;if(i<=j){uint64_t t=a[i];a[i]=a[j];a[j]=t;i++;j--;}}if(j-lo<hi-i){qs(a,lo,j);lo=i;}else{qs(a,i,hi);hi=j;}}}
static void matmul(uint64_t*m,int64_t n){uint64_t*A=m,*B=m+n*n,*C=m+2*n*n;for(int64_t i=0;i<n;i++)for(int64_t j=0;j<n;j++){uint64_t s=0;for(int64_t k=0;k<n;k++)s+=A[i*n+k]*B[k*n+j];C[i*n+j]=s;}}
/* ---- harness ---- */
int main(int argc,char**argv){
  const char*w=argc>1?argv[1]:"";
  if(!strcmp(w,"hash")){size_t n=64u<<20;uint8_t*b=malloc(n);fill(b,n);double t=now();uint64_t h=0xcbf29ce484222325ULL;for(int k=0;k<4;k++)h=fnv(b,n,h);printf("RESULT %llu %.1f\n",(unsigned long long)h,now()-t);}
  else if(!strcmp(w,"fib")){double t=now();int64_t r=fib(38);printf("RESULT %lld %.1f\n",(long long)r,now()-t);}
  else if(!strcmp(w,"sieve")){size_t n=50000000;uint8_t*b=calloc(n,1);double t=now();int64_t r=sieve(b,n);printf("RESULT %lld %.1f\n",(long long)r,now()-t);}
  else if(!strcmp(w,"sha")){size_t n=32u<<20;uint8_t*b=malloc(n);fill(b,n);uint32_t ctx[136]={0};memcpy(ctx,H256,32);memcpy(ctx+72,K256,256);double t=now();sha256(ctx,b,n);printf("RESULT %llu %.1f\n",((unsigned long long)ctx[0]<<32)|ctx[1],now()-t);}
  else if(!strcmp(w,"qsort")){size_t n=2000000;uint64_t*a=malloc(n*8);fill64(a,n);double t=now();qs(a,0,n-1);double ms=now()-t;uint64_t r=a[0]+a[n/4]*3+a[n/2]*5+a[n-1]*7;for(size_t i=1;i<n;i++)if(a[i-1]>a[i])r^=1;printf("RESULT %llu %.1f\n",(unsigned long long)r,ms);}
  else if(!strcmp(w,"matmul")){int64_t n=384;uint64_t*m=calloc(3*n*n,8);fill64(m,2*n*n);double t=now();matmul(m,n);double ms=now()-t;uint64_t s=0;for(int64_t i=0;i<n*n;i++)s+=m[2*n*n+i];printf("RESULT %llu %.1f\n",(unsigned long long)s,ms);}
  else if(!strcmp(w,"oob")){uint8_t*b=malloc(16);fill(b,16);size_t i=strtoul(argv[2],0,10);printf("READ %u\n",get(b,i));}
  else if(!strcmp(w,"rec")){printf("REC %lld\n",(long long)rec(0));}
  return 0;}
