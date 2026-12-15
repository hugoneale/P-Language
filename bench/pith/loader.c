/* Minimal Pith loader: maps verified native code, patches stack limits, runs the same harness as the other languages. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <sys/mman.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec/1e6;}
typedef void (*fill_t)(uint8_t*,size_t); typedef uint64_t (*fnv_t)(const uint8_t*,size_t,uint64_t); typedef int64_t (*fib_t)(int64_t);
typedef int64_t (*sieve_t)(uint8_t*,size_t); typedef int64_t (*get_t)(const uint8_t*,size_t,int64_t); typedef int64_t (*rec_t)(int64_t);
typedef void (*sha_t)(uint32_t*,size_t,const uint8_t*,size_t); typedef void (*fill64_t)(uint64_t*,size_t);
typedef void (*qsort_t)(uint64_t*,size_t,int64_t,int64_t); typedef void (*matmul_t)(uint64_t*,size_t,int64_t);
static const uint32_t K256[64]={0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
static const uint32_t H256[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
int main(int argc,char**argv){
  const char*w=argc>1?argv[1]:"";
  FILE*f=fopen("bench.bin","rb");fseek(f,0,SEEK_END);long sz=ftell(f);rewind(f);
  uint8_t*code=mmap(0,(sz+4095)&~4095,PROT_READ|PROT_WRITE|PROT_EXEC,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);fread(code,1,sz,f);fclose(f);
  uint64_t limit=(uint64_t)__builtin_frame_address(0)-(1u<<20);   /* 1 MiB of stack for Pith, per task */
  void*fn[16];char name[64];long off;int nf=0;char names[16][16];
  FILE*m=fopen("bench.bin.map","r");char kind[16];
  while(fscanf(m,"%15s",kind)==1){ if(!strcmp(kind,"fn")){fscanf(m,"%63s %ld",name,&off);strcpy(names[nf],name);fn[nf++]=code+off;} else {fscanf(m,"%ld",&off);memcpy(code+off,&limit,8);} }
  fclose(m);
  #define F(n) ({void*p=0;for(int k=0;k<nf;k++)if(!strcmp(names[k],n))p=fn[k];p;})
  fill_t fill=F("fill");fnv_t fnv=F("fnv");fib_t fib=F("fib");sieve_t sieve=F("sieve");get_t get=F("get");rec_t rec=F("rec");sha_t sha=F("sha256");fill64_t fill64=F("fill64");qsort_t qs=F("qsort");matmul_t matmul=F("matmul");
  if(!strcmp(w,"hash")){size_t n=64u<<20;uint8_t*b=malloc(n);fill(b,n);double t=now();uint64_t h=0xcbf29ce484222325ULL;for(int k=0;k<4;k++)h=fnv(b,n,h);printf("RESULT %llu %.1f\n",(unsigned long long)h,now()-t);}
  else if(!strcmp(w,"fib")){double t=now();int64_t r=fib(38);printf("RESULT %lld %.1f\n",(long long)r,now()-t);}
  else if(!strcmp(w,"sieve")){size_t n=50000000;uint8_t*b=calloc(n,1);double t=now();int64_t r=sieve(b,n);printf("RESULT %lld %.1f\n",(long long)r,now()-t);}
  else if(!strcmp(w,"sha")){size_t n=32u<<20;uint8_t*b=malloc(n);fill(b,n);uint32_t ctx[136]={0};memcpy(ctx,H256,32);memcpy(ctx+72,K256,256);double t=now();sha(ctx,sizeof ctx,b,n);printf("RESULT %llu %.1f\n",((unsigned long long)ctx[0]<<32)|ctx[1],now()-t);}
  else if(!strcmp(w,"qsort")){size_t n=2000000;uint64_t*a=malloc(n*8);fill64(a,n*8);double t=now();qs(a,n*8,0,n-1);double ms=now()-t;uint64_t r=a[0]+a[n/4]*3+a[n/2]*5+a[n-1]*7;for(size_t i=1;i<n;i++)if(a[i-1]>a[i])r^=1;printf("RESULT %llu %.1f\n",(unsigned long long)r,ms);}
  else if(!strcmp(w,"matmul")){int64_t n=384;uint64_t*m=calloc(3*n*n,8);fill64(m,2*n*n*8);double t=now();matmul(m,3*n*n*8,n);double ms=now()-t;uint64_t s=0;for(int64_t i=0;i<n*n;i++)s+=m[2*n*n+i];printf("RESULT %llu %.1f\n",(unsigned long long)s,ms);}
  else if(!strcmp(w,"oob")){uint8_t*b=malloc(16);fill(b,16);size_t i=strtoul(argv[2],0,10);printf("READ %lld\n",(long long)get(b,16,i));}
  else if(!strcmp(w,"rec")){printf("REC %lld\n",(long long)rec(0));}
  return 0;}
