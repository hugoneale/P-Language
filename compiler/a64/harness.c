/* AArch64 and RISC-V test harness: harness CODE.bin OFFSET arg...   args: integer, or @HEX for a byte buffer (passed as ptr,len). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <sys/mman.h>
typedef uint64_t (*fn6)(uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t);
int main(int argc,char**argv){
  FILE*f=fopen(argv[1],"rb");fseek(f,0,SEEK_END);long sz=ftell(f);rewind(f);
  uint8_t*code=mmap(0,(sz+4095)&~4095,PROT_READ|PROT_WRITE|PROT_EXEC,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
  if(fread(code,1,sz,f)!=(size_t)sz)return 2;fclose(f);
  __builtin___clear_cache((char*)code,(char*)code+sz);
  uint64_t lim=(uint64_t)__builtin_frame_address(0)-(1u<<18);
  /* patch stack limits listed in env PITH_PATCH (comma separated byte offsets) */
  char*pp=getenv("PITH_PATCH");
  while(pp&&*pp){long off=strtol(pp,&pp,10);uint32_t*w=(uint32_t*)(code+off);
    w[0]=0xD2800000|((lim&0xFFFF)<<5)|16;for(int h=1;h<4;h++)w[h]=0xF2800000|(h<<21)|(((lim>>(16*h))&0xFFFF)<<5)|16;
    if(*pp==',')pp++;}
  /* stack-limit literals (RISC-V): PITH_LIT="off,..." -> 8-byte limit written at code+off */
  char*lp=getenv("PITH_LIT");
  while(lp&&*lp){long off=strtol(lp,&lp,10);memcpy(code+off,&lim,8);if(*lp==',')lp++;}
  /* regions: PITH_REGIONS="off:size,..." -> zeroed memory, its address written at code+off */
  char*rp=getenv("PITH_REGIONS");
  while(rp&&*rp){long off=strtol(rp,&rp,10);rp++;long n=strtol(rp,&rp,10);void*m=0;if(posix_memalign(&m,64,n?n:1))return 3;memset(m,0,n);
    memcpy(code+off,&m,8);if(*rp==',')rp++;}
  __builtin___clear_cache((char*)code,(char*)code+sz);
  uint64_t a[6]={0};int na=0;uint8_t*bufs[6];size_t blen[6];int nb=0;int bidx[6];
  for(int i=3;i<argc;i++){
    if(argv[i][0]=='@'){size_t n=strlen(argv[i]+1)/2;uint8_t*b=malloc(n+1);for(size_t j=0;j<n;j++){unsigned v;sscanf(argv[i]+1+2*j,"%2x",&v);b[j]=v;}
      bufs[nb]=b;blen[nb]=n;bidx[nb++]=na;a[na++]=(uint64_t)b;a[na++]=n;}
    else a[na++]=(argv[i][0]=='-')?(uint64_t)strtoll(argv[i],0,10):strtoull(argv[i],0,10);
  }
  fn6 fn=(fn6)(code+strtol(argv[2],0,10));
  uint64_t r=fn(a[0],a[1],a[2],a[3],a[4],a[5]);
  printf("RET %llu\n",(unsigned long long)r);
  for(int i=0;i<nb;i++){printf("BUF ");for(size_t j=0;j<blen[i];j++)printf("%02x",bufs[i][j]);printf("\n");}
  fflush(stdout);return 0;}
