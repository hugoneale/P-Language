using System;
using System.Diagnostics;
using System.Numerics;
static class P {
  static void Fill(byte[] s){ulong x=88172645463325252UL;for(int i=0;i<s.Length;i++){unchecked{x=x*6364136223846793005UL+1442695040888963407UL;}s[i]=(byte)(x>>56);}}
  static ulong Fnv(byte[] s,ulong h){for(int i=0;i<s.Length;i++){h^=s[i];unchecked{h*=0x100000001b3UL;}}return h;}
  static long Fib(long n)=>n<2?n:Fib(n-1)+Fib(n-2);
  static long Sieve(byte[] s){int n=s.Length;for(long i=2;i*i<n;i++)if(s[i]==0)for(long j=i*i;j<n;j+=i)s[j]=1;long c=0;for(int i=2;i<n;i++)if(s[i]==0)c++;return c;}
  static readonly uint[] K256={0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
  static readonly uint[] H256={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
  static void Sha256(uint[] ctx,byte[] d){
    var w=new uint[64];
    for(int o=0;o+64<=d.Length;o+=64){
      for(int t=0;t<16;t++)w[t]=((uint)d[o+4*t]<<24)|((uint)d[o+4*t+1]<<16)|((uint)d[o+4*t+2]<<8)|d[o+4*t+3];
      for(int t=16;t<64;t++){uint s0=BitOperations.RotateRight(w[t-15],7)^BitOperations.RotateRight(w[t-15],18)^(w[t-15]>>3),s1=BitOperations.RotateRight(w[t-2],17)^BitOperations.RotateRight(w[t-2],19)^(w[t-2]>>10);w[t]=w[t-16]+s0+w[t-7]+s1;}
      uint a=ctx[0],b=ctx[1],c=ctx[2],dd=ctx[3],e=ctx[4],f=ctx[5],g=ctx[6],h=ctx[7];
      for(int t=0;t<64;t++){uint S1=BitOperations.RotateRight(e,6)^BitOperations.RotateRight(e,11)^BitOperations.RotateRight(e,25),ch=(e&f)^(~e&g),t1=h+S1+ch+K256[t]+w[t],S0=BitOperations.RotateRight(a,2)^BitOperations.RotateRight(a,13)^BitOperations.RotateRight(a,22),mj=(a&b)^(a&c)^(b&c),t2=S0+mj;
        h=g;g=f;f=e;e=dd+t1;dd=c;c=b;b=a;a=t1+t2;}
      ctx[0]+=a;ctx[1]+=b;ctx[2]+=c;ctx[3]+=dd;ctx[4]+=e;ctx[5]+=f;ctx[6]+=g;ctx[7]+=h;}}
  static void Fill64(ulong[] a,int n){ulong x=88172645463325252UL;for(int i=0;i<n;i++){unchecked{x=x*6364136223846793005UL+1442695040888963407UL;}a[i]=x>>32;}}
  static void Qs(ulong[] a,int lo,int hi){while(lo<hi){ulong p=a[(lo+hi)>>1];int i=lo,j=hi;while(i<=j){while(a[i]<p)i++;while(a[j]>p)j--;if(i<=j){ulong t=a[i];a[i]=a[j];a[j]=t;i++;j--;}}if(j-lo<hi-i){Qs(a,lo,j);lo=i;}else{Qs(a,i,hi);hi=j;}}}
  static void Matmul(ulong[] m,int n){int nn=n*n;for(int i=0;i<n;i++)for(int j=0;j<n;j++){ulong s=0;for(int k=0;k<n;k++)unchecked{s+=m[i*n+k]*m[nn+k*n+j];}m[2*nn+i*n+j]=s;}}
  static volatile int sink;
  static long Rec(long n){sink=(int)n;return Rec(n+1)+sink;}
  static void Main(string[] a){
    string w=a.Length>0?a[0]:"";var sw=new Stopwatch();
    if(w=="hash"){var b=new byte[64<<20];Fill(b);sw.Start();ulong h=0xcbf29ce484222325UL;for(int k=0;k<4;k++)h=Fnv(b,h);Console.WriteLine($"RESULT {h} {sw.Elapsed.TotalMilliseconds:F1}");}
    else if(w=="fib"){sw.Start();long r=Fib(38);Console.WriteLine($"RESULT {r} {sw.Elapsed.TotalMilliseconds:F1}");}
    else if(w=="sieve"){var b=new byte[50000000];sw.Start();long r=Sieve(b);Console.WriteLine($"RESULT {r} {sw.Elapsed.TotalMilliseconds:F1}");}
    else if(w=="sha"){var b=new byte[32<<20];Fill(b);var ctx=(uint[])H256.Clone();sw.Start();Sha256(ctx,b);Console.WriteLine($"RESULT {((ulong)ctx[0]<<32)|ctx[1]} {sw.Elapsed.TotalMilliseconds:F1}");}
    else if(w=="qsort"){int n=2000000;var arr=new ulong[n];Fill64(arr,n);sw.Start();Qs(arr,0,n-1);double ms=sw.Elapsed.TotalMilliseconds;ulong r=unchecked(arr[0]+arr[n/4]*3+arr[n/2]*5+arr[n-1]*7);for(int i=1;i<n;i++)if(arr[i-1]>arr[i])r^=1;Console.WriteLine($"RESULT {r} {ms:F1}");}
    else if(w=="matmul"){int n=384;var m=new ulong[3*n*n];Fill64(m,2*n*n);sw.Start();Matmul(m,n);double ms=sw.Elapsed.TotalMilliseconds;ulong s=0;unchecked{for(int i=0;i<n*n;i++)s+=m[2*n*n+i];}Console.WriteLine($"RESULT {s} {ms:F1}");}
    else if(w=="oob"){var b=new byte[16];Fill(b);int i=int.Parse(a[1]);Console.WriteLine($"READ {b[i]}");}
    else if(w=="rec"){Console.WriteLine($"REC {Rec(0)}");}
  }
}
