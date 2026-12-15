#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec/1e6;}
extern void fill(uint8_t*,size_t); extern uint64_t fnv(const uint8_t*,size_t,uint64_t); extern int64_t fib(int64_t);
extern int64_t sieve(uint8_t*,size_t); extern uint8_t get(const uint8_t*,size_t); extern int64_t rec(int64_t);
int main(int argc,char**argv){
  const char*w=argc>1?argv[1]:"";
  if(!strcmp(w,"hash")){size_t n=64u<<20;uint8_t*b=malloc(n);fill(b,n);double t=now();uint64_t h=0xcbf29ce484222325ULL;for(int k=0;k<4;k++)h=fnv(b,n,h);printf("RESULT %llu %.1f\n",(unsigned long long)h,now()-t);}
  else if(!strcmp(w,"fib")){double t=now();int64_t r=fib(38);printf("RESULT %lld %.1f\n",(long long)r,now()-t);}
  else if(!strcmp(w,"sieve")){size_t n=50000000;uint8_t*b=calloc(n,1);double t=now();int64_t r=sieve(b,n);printf("RESULT %lld %.1f\n",(long long)r,now()-t);}
  else if(!strcmp(w,"oob")){uint8_t*b=malloc(16);fill(b,16);size_t i=strtoul(argv[2],0,10);printf("READ %u\n",get(b,i));}
  else if(!strcmp(w,"rec")){printf("REC %lld\n",(long long)rec(0));}
  return 0;}
