// Gameplay profiler used by TruLoadBench.asi (developer tool, isolated copy only).
//
// After a unit is loaded it holds the scene and runs the modes of the ini key Play in turn, several rounds, so every
// mode is compared on the same scene and close in time. One line per frame goes to the log:
//   F <unit> <round> <mode> total present update render drawApi create gpu draws prims targets creates   (ms / counts)
// plus the CPU time of every thread per mode (T lines), the GPU time per render target (G lines, mode "gpu") and the
// main thread's samples (P lines: the innermost addresses of the exe on its stack).
//
// Modes: normal; free = main thread on every core; nodraw = draw calls are not sent to Direct3D (what is left is the
// game's own CPU time); gpu = timestamp queries at every render target change; sample = stack samples every 1 ms.
#pragma once
#include <d3d9.h>
#include <dxgi1_4.h>
#include <tlhelp32.h>
#include <intrin.h>
#include <psapi.h>
#pragma comment(lib, "psapi.lib")
#include <map>

namespace play {

FILE *log;
double (*Now)();
HANDLE mainThread;
std::vector<std::string> modes;
int framesPerMode, rounds;
bool noDraw, gpuMode, sampling, perDraw;
IDirect3DDevice9 *device;

struct Frame { float total, present, update, render, draw, create, gpu; unsigned draws, prims, targets, creates; };
Frame cur;

// ------------------------------------------------------------ Direct3D hooks (the device's and swap chain's tables)

struct Hook { void **slot; void *mine, *old; };
std::vector<Hook> hooks;
template <class F> F Old(int i) { return reinterpret_cast<F>(hooks[i].old); }
enum { H_PRESENT, H_SWAP, H_TARGET, H_DP, H_DIP, H_DPUP, H_DIPUP, H_VS, H_PS, H_TEX, H_VB, H_IB, H_SETPS, H_BOOL, H_COUNT };

struct Seg { UINT w, h, fmt; DWORD caller; UINT prims; int warm; };
struct GpuFrame { IDirect3DQuery9 *disjoint, *freq, *stamp[96]; Seg seg[96]; int n; bool used; int frame; };
const int RING = 12;
GpuFrame ring[RING];
int gpuAt = -1, gpuFrameNo;
std::map<std::string, std::pair<double, unsigned>> passes;   // "unit WxH fmt" -> GPU ms, segments
std::vector<Frame> *frames;
std::string unitName;

// Pixel shaders by content, and the draws of the shader warm-up (one per shader and variant, 0x524df0).
struct Shader { unsigned long long hash; DWORD size; };
std::map<IDirect3DPixelShader9 *, Shader> shaders;
IDirect3DPixelShader9 *currentPs;
DWORD bools;              // the pixel shader's boolean constants: the driver compiles every combination on its own
bool skipWarm;            // SkipWarm=1: the draws of the warm-up are not sent
struct Variant { unsigned long long hash; DWORD bools; bool operator<(const Variant &o) const { return hash < o.hash || (hash == o.hash && bools < o.bools); } };
std::map<Variant, unsigned> used, warmed;
struct Warm { IDirect3DPixelShader9 *ps; Shader s; double ms; };
std::vector<Warm> warms;
void Stamp(GpuFrame &g) {
    if (!g.stamp[g.n]) device->CreateQuery(D3DQUERYTYPE_TIMESTAMP, &g.stamp[g.n]);
    if (g.stamp[g.n]) g.stamp[g.n]->Issue(D3DISSUE_END);
    ++g.n;
}
// perDraw: one more time stamp in front of every draw call, so that each draw has its own GPU time.
void MarkDraw(void *caller, UINT prims) {
    if (gpuAt < 0 || !perDraw || ring[gpuAt].n >= 95) return;
    GpuFrame &g = ring[gpuAt];
    Seg e = g.seg[g.n - 1];
    e.caller = reinterpret_cast<DWORD>(caller); e.prims = prims; e.warm = -1;
    if (e.caller == 0x524f09) { e.warm = static_cast<int>(warms.size()); warms.push_back({currentPs, shaders[currentPs], -1}); }
    g.seg[g.n] = e;
    Stamp(g);
}
bool Count(void *caller) {
    bool warm = reinterpret_cast<DWORD>(caller) == 0x524f09;
    auto i = shaders.find(currentPs);
    if (i != shaders.end()) ++(warm ? warmed : used)[{i->second.hash, bools}];
    return warm && skipWarm;
}
void Mark(IDirect3DSurface9 *s) {
    if (gpuAt < 0) return;
    GpuFrame &g = ring[gpuAt];
    if (g.n >= 95) return;
    Seg &e = g.seg[g.n];
    e = {}; e.warm = -1;
    D3DSURFACE_DESC d;
    if (s && SUCCEEDED(s->GetDesc(&d))) { e.w = d.Width; e.h = d.Height; e.fmt = d.Format; }
    Stamp(g);
}
void Collect(GpuFrame &g, bool wait) {
    if (!g.used) return;
    BOOL dis = TRUE; UINT64 freq = 0, t[96] = {};
    DWORD f = wait ? D3DGETDATA_FLUSH : 0;
    double until = Now() + 200;
    auto get = [&](IDirect3DQuery9 *q, void *p, DWORD n) {
        HRESULT r;
        while ((r = q->GetData(p, n, f)) == S_FALSE && wait && Now() < until) {}
        return r == S_OK;
    };
    if (!g.disjoint || !g.freq || !get(g.disjoint, &dis, sizeof(dis)) || !get(g.freq, &freq, sizeof(freq))) { g.used = false; return; }
    for (int i = 0; i < g.n; ++i) if (!g.stamp[i] || !get(g.stamp[i], &t[i], 8)) { g.used = false; return; }
    g.used = false;
    if (dis || !freq || g.n < 2) return;
    if (frames && g.frame < static_cast<int>(frames->size())) (*frames)[g.frame].gpu = static_cast<float>((t[g.n - 1] - t[0]) * 1000.0 / freq);
    for (int i = 0; i + 1 < g.n; ++i) {
        if (g.seg[i].warm >= 0) warms[g.seg[i].warm].ms = (t[i + 1] - t[i]) * 1000.0 / freq;
        char k[96];
        if (perDraw) sprintf(k, "%s draw@%lx/%u %ux%u %u", unitName.c_str(), g.seg[i].caller, g.seg[i].prims, g.seg[i].w, g.seg[i].h, g.seg[i].fmt);
        else sprintf(k, "%s %02d %ux%u %u", unitName.c_str(), i, g.seg[i].w, g.seg[i].h, g.seg[i].fmt);
        auto &p = passes[k];
        p.first += (t[i + 1] - t[i]) * 1000.0 / freq; ++p.second;
    }
}
void GpuBegin(int frameNo) {
    gpuAt = -1;
    if (!gpuMode || !device) return;
    int i = gpuFrameNo++ % RING;
    GpuFrame &g = ring[i];
    Collect(g, true);
    if (!g.disjoint) device->CreateQuery(D3DQUERYTYPE_TIMESTAMPDISJOINT, &g.disjoint);
    if (!g.freq) device->CreateQuery(D3DQUERYTYPE_TIMESTAMPFREQ, &g.freq);
    if (!g.disjoint || !g.freq) { gpuMode = false; fprintf(log, "ERROR no timestamp queries\n"); return; }
    g.n = 0; g.used = true; g.frame = frameNo;
    g.disjoint->Issue(D3DISSUE_BEGIN);
    gpuAt = i;
    IDirect3DSurface9 *s = nullptr;
    device->GetRenderTarget(0, &s);
    Mark(s);
    if (s) s->Release();
}
void GpuEnd() {
    if (gpuAt < 0) return;
    Mark(nullptr);
    GpuFrame &g = ring[gpuAt];
    g.freq->Issue(D3DISSUE_END);
    g.disjoint->Issue(D3DISSUE_END);
    gpuAt = -1;
}

HRESULT __stdcall Present(IDirect3DDevice9 *d, const RECT *a, const RECT *b, HWND w, const RGNDATA *r) {
    GpuEnd();
    double t = Now(); HRESULT h = Old<decltype(&Present)>(H_PRESENT)(d, a, b, w, r); cur.present += float(Now() - t); return h;
}
HRESULT __stdcall SwapPresent(IDirect3DSwapChain9 *d, const RECT *a, const RECT *b, HWND w, const RGNDATA *r, DWORD f) {
    GpuEnd();
    double t = Now(); HRESULT h = Old<decltype(&SwapPresent)>(H_SWAP)(d, a, b, w, r, f); cur.present += float(Now() - t); return h;
}
HRESULT __stdcall Target(IDirect3DDevice9 *d, DWORD i, IDirect3DSurface9 *s) {
    ++cur.targets;
    if (i == 0) Mark(s);
    return Old<decltype(&Target)>(H_TARGET)(d, i, s);
}
#define DRAW(call) ++cur.draws; cur.prims += n; MarkDraw(_ReturnAddress(), n); if (Count(_ReturnAddress()) || noDraw) return D3D_OK; double t = Now(); HRESULT h = call; cur.draw += float(Now() - t); return h
HRESULT __stdcall Dp(IDirect3DDevice9 *d, D3DPRIMITIVETYPE p, UINT s, UINT n) { DRAW(Old<decltype(&Dp)>(H_DP)(d, p, s, n)); }
HRESULT __stdcall Dip(IDirect3DDevice9 *d, D3DPRIMITIVETYPE p, INT b, UINT m, UINT v, UINT s, UINT n) {
    DRAW(Old<decltype(&Dip)>(H_DIP)(d, p, b, m, v, s, n));
}
HRESULT __stdcall DpUp(IDirect3DDevice9 *d, D3DPRIMITIVETYPE p, UINT n, const void *v, UINT s) { DRAW(Old<decltype(&DpUp)>(H_DPUP)(d, p, n, v, s)); }
HRESULT __stdcall DipUp(IDirect3DDevice9 *d, D3DPRIMITIVETYPE p, UINT m, UINT v, UINT n, const void *i, D3DFORMAT f, const void *x, UINT s) {
    DRAW(Old<decltype(&DipUp)>(H_DIPUP)(d, p, m, v, n, i, f, x, s));
}
#define CREATE(call) ++cur.creates; double t = Now(); HRESULT h = call; cur.create += float(Now() - t); return h
HRESULT __stdcall MakeVs(IDirect3DDevice9 *d, const DWORD *c, IDirect3DVertexShader9 **o) { CREATE(Old<decltype(&MakeVs)>(H_VS)(d, c, o)); }
HRESULT MakePsInner(IDirect3DDevice9 *d, const DWORD *c, IDirect3DPixelShader9 **o) {
    HRESULT h = Old<HRESULT(__stdcall *)(IDirect3DDevice9 *, const DWORD *, IDirect3DPixelShader9 **)>(H_PS)(d, c, o);
    if (SUCCEEDED(h) && o) {
        const DWORD *e = c + 1;   // to the end token, comments are skipped by their length
        while (*e != 0xffff) e += (*e & 0xffff) == 0xfffe ? 1 + (*e >> 16 & 0x7fff) : 1 + (*e >> 24 & 15);
        unsigned long long x = 14695981039346656037ull;
        for (const DWORD *p = c; p <= e; ++p) x = (x ^ *p) * 1099511628211ull;
        shaders[*o] = {x, static_cast<DWORD>(e - c + 1) * 4};
    }
    return h;
}
HRESULT __stdcall MakePs(IDirect3DDevice9 *d, const DWORD *c, IDirect3DPixelShader9 **o) { CREATE(MakePsInner(d, c, o)); }
HRESULT __stdcall SetPs(IDirect3DDevice9 *d, IDirect3DPixelShader9 *p) { currentPs = p; return Old<decltype(&SetPs)>(H_SETPS)(d, p); }
HRESULT __stdcall MakeTex(IDirect3DDevice9 *d, UINT w, UINT x, UINT l, DWORD u, D3DFORMAT f, D3DPOOL p, IDirect3DTexture9 **o, HANDLE *s) {
    CREATE(Old<decltype(&MakeTex)>(H_TEX)(d, w, x, l, u, f, p, o, s));
}
HRESULT __stdcall MakeVb(IDirect3DDevice9 *d, UINT n, DWORD u, DWORD f, D3DPOOL p, IDirect3DVertexBuffer9 **o, HANDLE *s) {
    CREATE(Old<decltype(&MakeVb)>(H_VB)(d, n, u, f, p, o, s));
}
HRESULT __stdcall MakeIb(IDirect3DDevice9 *d, UINT n, DWORD u, D3DFORMAT f, D3DPOOL p, IDirect3DIndexBuffer9 **o, HANDLE *s) {
    CREATE(Old<decltype(&MakeIb)>(H_IB)(d, n, u, f, p, o, s));
}

HRESULT __stdcall SetBools(IDirect3DDevice9 *d, UINT first, const BOOL *v, UINT n) {
    for (UINT i = 0; i < n && first + i < 32; ++i) if (v[i]) bools |= 1u << (first + i); else bools &= ~(1u << (first + i));
    return Old<decltype(&SetBools)>(H_BOOL)(d, first, v, n);
}

void Attach(IDirect3DDevice9 *d) {
    if (hooks.empty()) {
        IDirect3DSwapChain9 *s = nullptr;
        if (FAILED(d->GetSwapChain(0, &s))) { fprintf(log, "ERROR swap chain\n"); return; }
        void **v = *reinterpret_cast<void ***>(d), **w = *reinterpret_cast<void ***>(s);
        const struct { void **slot; void *mine; } all[H_COUNT] = {
            {v + 17, &Present}, {w + 3, &SwapPresent}, {v + 37, &Target}, {v + 81, &Dp}, {v + 82, &Dip}, {v + 83, &DpUp},
            {v + 84, &DipUp}, {v + 91, &MakeVs}, {v + 106, &MakePs}, {v + 23, &MakeTex}, {v + 26, &MakeVb}, {v + 27, &MakeIb},
            {v + 107, &SetPs}, {v + 113, &SetBools}};
        for (auto &a : all) hooks.push_back({a.slot, a.mine, *a.slot});
        s->Release();
        device = d;
    }
    for (Hook &h : hooks) if (*h.slot != h.mine) {   // the runtime may write its table again
        DWORD o; VirtualProtect(h.slot, 4, PAGE_EXECUTE_READWRITE, &o);
        h.old = *h.slot; *h.slot = h.mine;
    }
}

// ------------------------------------------------------------ threads and samples

std::map<DWORD, double> ThreadTimes() {
    std::map<DWORD, double> out;
    HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    THREADENTRY32 e = {sizeof(e)};
    for (BOOL ok = Thread32First(s, &e); ok; ok = Thread32Next(s, &e)) if (e.th32OwnerProcessID == GetCurrentProcessId()) {
        HANDLE t = OpenThread(THREAD_QUERY_INFORMATION, FALSE, e.th32ThreadID);
        FILETIME a, b, k, u;
        if (t && GetThreadTimes(t, &a, &b, &k, &u))
            out[e.th32ThreadID] = ((ULONGLONG(k.dwHighDateTime) << 32 | k.dwLowDateTime) + (ULONGLONG(u.dwHighDateTime) << 32 | u.dwLowDateTime)) / 1e4;
        if (t) CloseHandle(t);
    }
    CloseHandle(s);
    return out;
}

struct Stack { DWORD unit, eip, ret[10]; };
std::vector<Stack> stacks;
DWORD unitNo;
DWORD codeFrom = 0x401000, codeTo = 0x83e000;   // the exe's code
bool ReturnAddress(DWORD a) {
    if (a < codeFrom + 7 || a >= codeTo) return false;
    const BYTE *p = reinterpret_cast<const BYTE *>(a);
    return p[-5] == 0xe8 || p[-2] == 0xff || p[-3] == 0xff || p[-6] == 0xff;
}
void TakeSample() {
    static DWORD stack[4096];
    CONTEXT c = {}; c.ContextFlags = CONTEXT_CONTROL;
    SIZE_T got = 0;
    if (SuspendThread(mainThread) == DWORD(-1)) return;
    BOOL ok = GetThreadContext(mainThread, &c);
    if (ok) {
        MEMORY_BASIC_INFORMATION m;
        SIZE_T n = sizeof(stack);
        if (VirtualQuery(reinterpret_cast<void *>(c.Esp), &m, sizeof(m)))
            n = min(n, static_cast<SIZE_T>(static_cast<BYTE *>(m.BaseAddress) + m.RegionSize - reinterpret_cast<BYTE *>(c.Esp)));
        ReadProcessMemory(GetCurrentProcess(), reinterpret_cast<void *>(c.Esp), stack, n, &got);
    }
    ResumeThread(mainThread);
    if (!ok || stacks.size() == stacks.capacity()) return;
    Stack s = {unitNo, c.Eip, {}};
    int k = 0;
    for (size_t i = 0; i < got / 4 && k < 10; ++i) if (ReturnAddress(stack[i])) s.ret[k++] = stack[i];
    stacks.push_back(s);
}

// Video memory of this process: used and budget, fast (local) and shared (non local), in MB.
void VideoMemory(const char *when) {
    static IDXGIAdapter3 *a;
    static bool tried;
    if (!tried) {
        tried = true;
        typedef HRESULT(WINAPI * Make)(REFIID, void **);
        HMODULE m = LoadLibraryA("dxgi.dll");
        Make make = m ? reinterpret_cast<Make>(GetProcAddress(m, "CreateDXGIFactory1")) : nullptr;
        IDXGIFactory1 *f = nullptr; IDXGIAdapter1 *one = nullptr;
        if (make && SUCCEEDED(make(__uuidof(IDXGIFactory1), reinterpret_cast<void **>(&f))) && SUCCEEDED(f->EnumAdapters1(0, &one)))
            one->QueryInterface(__uuidof(IDXGIAdapter3), reinterpret_cast<void **>(&a));
    }
    if (!a) return;
    DXGI_QUERY_VIDEO_MEMORY_INFO l = {}, n = {};
    a->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &l); a->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL, &n);
    PROCESS_MEMORY_COUNTERS_EX c = {sizeof(c)};
    GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS *>(&c), sizeof(c));
    MEMORYSTATUSEX g = {sizeof(g)}; GlobalMemoryStatusEx(&g);
    fprintf(log, "V %.0f %s %s local %llu/%llu shared %llu/%llu private %lu freeRam %llu\n", Now(), unitName.c_str(), when, l.CurrentUsage >> 20,
            l.Budget >> 20, n.CurrentUsage >> 20, n.Budget >> 20, static_cast<unsigned long>(c.PrivateUsage >> 20), g.ullAvailPhys >> 20);
}

// ------------------------------------------------------------ the schedule

size_t at;           // mode + rounds * modes
unsigned done;       // frames in the current mode
double lastFrame;
std::vector<Frame> kept;
std::map<DWORD, double> before;
double modeStart;

void SetMode(const std::string &m) {
    noDraw = m == "nodraw"; gpuMode = m == "gpu"; sampling = m == "sample";
    DWORD_PTR p, s;
    GetProcessAffinityMask(GetCurrentProcess(), &p, &s);
    SetThreadAffinityMask(mainThread, m == "free" ? p : 1);   // 1 = what the game asks for
}
// Called around every gameplay frame. Returns true when the unit is finished.
void BeforeFrame(IDirect3DDevice9 *d) {
    if (d) Attach(d);
    if (done == 0) { SetMode(modes[at % modes.size()]); kept.clear(); frames = &kept; before = ThreadTimes(); modeStart = Now(); gpuFrameNo = 0; }
    cur = {};
    GpuBegin(static_cast<int>(done));
}
void WriteMode() {
    for (GpuFrame &g : ring) Collect(g, true);
    const char *m = modes[at % modes.size()].c_str();
    int r = static_cast<int>(at / modes.size());
    for (const Frame &f : kept)
        fprintf(log, "F %s %d %s %.3f %.3f %.3f %.3f %.3f %.3f %.3f %u %u %u %u\n", unitName.c_str(), r, m, f.total, f.present, f.update,
                f.render, f.draw, f.create, f.gpu, f.draws, f.prims, f.targets, f.creates);
    VideoMemory(m);
    double wall = Now() - modeStart;
    for (auto &t : ThreadTimes()) {
        double used = t.second - before[t.first];
        if (used > wall * 0.01)
            fprintf(log, "T %s %d %s %lu%s %.1f %.1f\n", unitName.c_str(), r, m, t.first, t.first == GetThreadId(mainThread) ? "*" : "", used, wall);
    }
    fflush(log);
}
bool AfterFrame() {
    double now = Now();
    cur.total = done ? float(now - lastFrame) : 0;   // whole frame, the message pump included
    lastFrame = now;
    kept.push_back(cur);
    if (++done < static_cast<unsigned>(framesPerMode)) return false;
    WriteMode();
    done = 0;
    if (++at < modes.size() * rounds) return false;
    at = 0; SetMode("normal"); frames = nullptr;
    return true;
}
// The loading screen: every frame with GPU times, written when the load ends.
void BeforeLoadFrame(IDirect3DDevice9 *d) {
    if (d) Attach(d);
    if (kept.empty()) { before = ThreadTimes(); modeStart = Now(); }
    frames = &kept; gpuMode = true; cur = {};
    GpuBegin(static_cast<int>(kept.size()));
}
void AfterLoadFrame(float ms) { GpuEnd(); cur.total = ms; kept.push_back(cur); }
void WriteLoad() {
    for (GpuFrame &g : ring) Collect(g, true);
    for (const Frame &f : kept)
        fprintf(log, "F %s 0 load %.3f %.3f %.3f %.3f %.3f %.3f %.3f %u %u %u %u\n", unitName.c_str(), f.total, f.present, f.update,
                f.render, f.draw, f.create, f.gpu, f.draws, f.prims, f.targets, f.creates);
    double wall = Now() - modeStart;
    for (auto &t : ThreadTimes()) if (t.second - before[t.first] > wall * 0.01)
        fprintf(log, "T %s 0 load %lu%s %.1f %.1f\n", unitName.c_str(), t.first, t.first == GetThreadId(mainThread) ? "*" : "", t.second - before[t.first], wall);
    for (const Warm &w : warms) fprintf(log, "W %s %p %016llx %lu %.3f\n", unitName.c_str(), static_cast<void *>(w.ps), w.s.hash, w.s.size, w.ms);
    warms.clear();
    kept.clear(); frames = nullptr; gpuMode = false;
    fflush(log);
}
void Finish() {
    for (int pass = 0; pass < 2; ++pass) for (auto &v : pass ? used : warmed)
        fprintf(log, "%s %016llx %lx %u\n", pass ? "USED" : "WARMED", v.first.hash, v.first.bools, v.second);
    for (auto &p : passes) fprintf(log, "G %s %.4f %u\n", p.first.c_str(), p.second.first / p.second.second, p.second.second);
    for (const Stack &s : stacks) {
        fprintf(log, "P %lu %lx", s.unit, s.eip);
        for (DWORD r : s.ret) if (r) fprintf(log, " %lx", r);
        fputc('\n', log);
    }
    HMODULE m[256]; DWORD n = 0;
    typedef BOOL(WINAPI * Enum)(HANDLE, HMODULE *, DWORD, LPDWORD);
    Enum e = reinterpret_cast<Enum>(GetProcAddress(GetModuleHandleA("kernel32"), "K32EnumProcessModules"));
    if (e && e(GetCurrentProcess(), m, sizeof(m), &n)) for (DWORD i = 0; i < min(n / 4, 256u); ++i) {
        char name[MAX_PATH]; GetModuleFileNameA(m[i], name, MAX_PATH);
        const BYTE *b = reinterpret_cast<const BYTE *>(m[i]);
        DWORD size = *reinterpret_cast<const DWORD *>(b + *reinterpret_cast<const DWORD *>(b + 0x3c) + 0x50);
        const char *leaf = strrchr(name, '\\');
        fprintf(log, "M %p %lx %s\n", static_cast<void *>(m[i]), size, leaf ? leaf + 1 : name);
    }
}

}  // namespace play
