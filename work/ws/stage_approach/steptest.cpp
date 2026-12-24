// Runs the game's own enemy approach function (tru.exe 0x647080) with its real bytes, outside the game: original against the 2-byte correction.
#include <windows.h>
#include <cstdio>
#include <cmath>
#include <cstring>
#include <cstdlib>
typedef unsigned char B;
static B exe[16000000];
alignas(16) static B inst[0x2f0]; static B brain[0x3000]; static B node[0x400]; static B *pnode=node;
static float *P(){return (float*)(inst+0x20);}
static void __cdecl SetPos(B *i, const float *v, const char *){ memcpy(i+0x20,v,16); }
static B *code;   // copy of 0x647080..0x6471b0, only its two calls are pointed elsewhere
static void Call(DWORD at,DWORD want,DWORD to){ B*p=code+at-0x647080; if(p[0]!=0xe8||at+5+*(DWORD*)(p+1)!=want){printf("no call at %08x\n",at);exit(3);} *(DWORD*)(p+1)=to-(DWORD)(p+5); }
static DWORD Off(DWORD va){ DWORD pe=*(DWORD*)(exe+60); int n=*(WORD*)(exe+pe+6); B *s=exe+pe+24+*(WORD*)(exe+pe+20); DWORD base=*(DWORD*)(exe+pe+52);
  for(int i=0;i<n;i++,s+=40){ DWORD v=base+*(DWORD*)(s+12); if(va>=v&&va<v+*(DWORD*)(s+16)) return *(DWORD*)(s+20)+va-v; } return 0; }
typedef void(__cdecl*Fn)(B*,const float*,float,float);
static void Patch(bool on){ B *a=code+0xd6,*b=code+0xdd; a[1]=on?0xda:0xd9; b[1]=on?0xf9:0xf1; FlushInstructionCache(GetCurrentProcess(),code,0x130); }
static float Dist(const float*t){float x=t[0]-P()[0],y=t[1]-P()[1],z=t[2]-P()[2];return sqrtf(x*x+y*y+z*z);}
int main(int c,char**v){ FILE*f=fopen(v[1],"rb"); fread(exe,1,sizeof exe,f); fclose(f); code=(B*)VirtualAlloc(0,0x1000,MEM_RESERVE|MEM_COMMIT,PAGE_EXECUTE_READWRITE); memcpy(code,exe+Off(0x647080),0x130);
  B *g=code+0x800; memcpy(g,exe+Off(0x6703a0),7); Call(0x6470a9,0x6703a0,(DWORD)g);
  Call(0x64718c,0x60f680,(DWORD)&SetPos); Fn fn=(Fn)code;
  const B w1[]={0xdd,0xd9},w2[]={0xde,0xf1}; if(memcmp(code+0xd6,w1,2)||memcmp(code+0xdd,w2,2)){puts("bytes differ");return 1;}
  *(B***)(inst+0x2d0)=&pnode; *(B**)(node+0x2ec)=brain; float *dt=(float*)(brain+0x1254+0x9ec);
  puts("pounce from 2700 units, step 94.82, stop 316.1 (yeti record 0x5e9c)\n  fps | original: time to reach, speed, swing after | corrected: the same");
  static const float FPS[]={30,45,60,72,100,144,165}; for(float fps:FPS){ printf("%5.0f |",fps); for(int m=0;m<2;m++){ Patch(m); *dt=30/fps; alignas(16) float t[4]={2700,0,0,1}; memset(P(),0,16); P()[3]=1; int n=0; float first=0;
      while(Dist(t)>317&&n<5000){ float b=P()[0]; fn(inst,t,94.82f,316.1f); if(!n) first=P()[0]-b; n++; }
      float lo=1e9f,hi=0; for(int k=0;k<60;k++){ t[0]+=(k%2?3.f:-2.f)*30/fps; fn(inst,t,94.82f,316.1f); float d=Dist(t); lo=fminf(lo,d); hi=fmaxf(hi,d);} printf("  %.3f s %6.0f u/s  dist %.0f-%.0f %s",n/fps,first*fps,lo,hi,m?"\n":"|"); } }
  // at one Xbox frame (1.0) the correction must not change a single bit
  srand(7); int same=0,n=200000,over=0,overc=0; *dt=1; for(int i=0;i<n;i++){ alignas(16) float p[4],t[4],r[4]; for(int k=0;k<3;k++){p[k]=(rand()-16384)*.4f; t[k]=p[k]+(rand()-16384)*.12f;} p[3]=t[3]=1; float st=rand()%2000*.1f,mn=rand()%5000*.1f;
     memcpy(P(),p,16); Patch(0); fn(inst,t,st,mn); memcpy(r,P(),16); memcpy(P(),p,16); Patch(1); fn(inst,t,st,mn); same+=!memcmp(r,P(),16); }
  printf("at 30 fps bit-identical: %d of %d\n",same,n);
  // above 30 fps: never closer than the stop distance (no overshoot)
  for(int i=0;i<n;i++){ *dt=.18f+.8f*rand()/32767; alignas(16) float p[4]={0,0,0,1},t[4]; for(int k=0;k<3;k++) t[k]=(rand()-16384)*.05f; t[3]=1; float st=1+rand()%2000*.1f,mn=rand()%3000*.1f; memcpy(P(),p,16); float d=Dist(t); if(d<=mn) continue;
     Patch(0); fn(inst,t,st,mn); float m1=sqrtf(P()[0]*P()[0]+P()[1]*P()[1]+P()[2]*P()[2]); memcpy(P(),p,16); Patch(1); fn(inst,t,st,mn); float m2=sqrtf(P()[0]*P()[0]+P()[1]*P()[1]+P()[2]*P()[2]); over+=m1>(d-mn)*1.001f+.01f; overc+=m2>(d-mn)*1.001f+.01f||m2>st**dt*1.001f+.01f; }
  printf("steps past the stop distance: original %d, corrected %d (or faster than the limit) of %d\n",over,overc,n); }
