public class Bench {
  static void fill(byte[] s){long x=88172645463325252L;for(int i=0;i<s.length;i++){x=x*6364136223846793005L+1442695040888963407L;s[i]=(byte)(x>>>56);}}
  static long fnv(byte[] s,long h){for(int i=0;i<s.length;i++){h^=(s[i]&0xff);h*=0x100000001b3L;}return h;}
  static long fib(long n){return n<2?n:fib(n-1)+fib(n-2);}
  static long sieve(byte[] s){int n=s.length;for(long i=2;i*i<n;i++)if(s[(int)i]==0)for(long j=i*i;j<n;j+=i)s[(int)j]=1;long c=0;for(int i=2;i<n;i++)if(s[i]==0)c++;return c;}
  static final int[] K256={0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
  static final int[] H256={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
  static void sha256(int[] ctx,byte[] d){
    int[] w=new int[64];
    for(int o=0;o+64<=d.length;o+=64){
      for(int t=0;t<16;t++)w[t]=((d[o+4*t]&0xff)<<24)|((d[o+4*t+1]&0xff)<<16)|((d[o+4*t+2]&0xff)<<8)|(d[o+4*t+3]&0xff);
      for(int t=16;t<64;t++){int s0=Integer.rotateRight(w[t-15],7)^Integer.rotateRight(w[t-15],18)^(w[t-15]>>>3),s1=Integer.rotateRight(w[t-2],17)^Integer.rotateRight(w[t-2],19)^(w[t-2]>>>10);w[t]=w[t-16]+s0+w[t-7]+s1;}
      int a=ctx[0],b=ctx[1],c=ctx[2],dd=ctx[3],e=ctx[4],f=ctx[5],g=ctx[6],h=ctx[7];
      for(int t=0;t<64;t++){int S1=Integer.rotateRight(e,6)^Integer.rotateRight(e,11)^Integer.rotateRight(e,25),ch=(e&f)^(~e&g),t1=h+S1+ch+K256[t]+w[t],S0=Integer.rotateRight(a,2)^Integer.rotateRight(a,13)^Integer.rotateRight(a,22),mj=(a&b)^(a&c)^(b&c),t2=S0+mj;
        h=g;g=f;f=e;e=dd+t1;dd=c;c=b;b=a;a=t1+t2;}
      ctx[0]+=a;ctx[1]+=b;ctx[2]+=c;ctx[3]+=dd;ctx[4]+=e;ctx[5]+=f;ctx[6]+=g;ctx[7]+=h;}}
  static void fill64(long[] a,int n){long x=88172645463325252L;for(int i=0;i<n;i++){x=x*6364136223846793005L+1442695040888963407L;a[i]=x>>>32;}}
  static void qs(long[] a,int lo,int hi){while(lo<hi){long p=a[(lo+hi)>>>1];int i=lo,j=hi;while(i<=j){while(a[i]<p)i++;while(a[j]>p)j--;if(i<=j){long t=a[i];a[i]=a[j];a[j]=t;i++;j--;}}if(j-lo<hi-i){qs(a,lo,j);lo=i;}else{qs(a,i,hi);hi=j;}}}
  static void matmul(long[] m,int n){int nn=n*n;for(int i=0;i<n;i++)for(int j=0;j<n;j++){long s=0;for(int k=0;k<n;k++)s+=m[i*n+k]*m[nn+k*n+j];m[2*nn+i*n+j]=s;}}
  static volatile long sink;
  static long rec(long n){sink=n;return rec(n+1)+sink;}
  public static void main(String[] a){
    String w=a.length>0?a[0]:"";
    if(w.equals("hash")){byte[] b=new byte[64<<20];fill(b);long t=System.nanoTime();long h=0xcbf29ce484222325L;for(int k=0;k<4;k++)h=fnv(b,h);System.out.println("RESULT "+Long.toUnsignedString(h)+" "+String.format("%.1f",(System.nanoTime()-t)/1e6));}
    else if(w.equals("fib")){long t=System.nanoTime();long r=fib(38);System.out.println("RESULT "+r+" "+String.format("%.1f",(System.nanoTime()-t)/1e6));}
    else if(w.equals("sieve")){byte[] b=new byte[50000000];long t=System.nanoTime();long r=sieve(b);System.out.println("RESULT "+r+" "+String.format("%.1f",(System.nanoTime()-t)/1e6));}
    else if(w.equals("sha")){byte[] b=new byte[32<<20];fill(b);int[] ctx=H256.clone();long t=System.nanoTime();sha256(ctx,b);System.out.println("RESULT "+Long.toUnsignedString(((long)ctx[0]<<32)|(ctx[1]&0xffffffffL))+" "+String.format("%.1f",(System.nanoTime()-t)/1e6));}
    else if(w.equals("qsort")){int n=2000000;long[] arr=new long[n];fill64(arr,n);long t=System.nanoTime();qs(arr,0,n-1);double ms=(System.nanoTime()-t)/1e6;long r=arr[0]+arr[n/4]*3+arr[n/2]*5+arr[n-1]*7;for(int i=1;i<n;i++)if(arr[i-1]>arr[i])r^=1;System.out.println("RESULT "+Long.toUnsignedString(r)+" "+String.format("%.1f",ms));}
    else if(w.equals("matmul")){int n=384;long[] m=new long[3*n*n];fill64(m,2*n*n);long t=System.nanoTime();matmul(m,n);double ms=(System.nanoTime()-t)/1e6;long s=0;for(int i=0;i<n*n;i++)s+=m[2*n*n+i];System.out.println("RESULT "+Long.toUnsignedString(s)+" "+String.format("%.1f",ms));}
    else if(w.equals("oob")){byte[] b=new byte[16];fill(b);int i=Integer.parseInt(a[1]);System.out.println("READ "+(b[i]&0xff));}
    else if(w.equals("rec")){System.out.println("REC "+rec(0));}
  }
}
