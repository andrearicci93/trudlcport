// mb_offline_test engine EXE: TruMotionBlur's own code (the source is included) on fake engine objects, in a process that has
// the exe mapped at its image base. The engine's own code runs for real where the plugin depends on it: the extras block
// (0x4f55b0 / 0x4f45c0), the skin palette (0x50f0e0) and the matrix product (0x49b650). Drawing uses a real D3D9 device.
#pragma warning(disable : 4505)         // plugin functions the test does not call
#include "../src/TruMotionBlur.cpp"

static int g_bad;
static void Expect(bool ok, const char *what) { printf("%-4s %s\n", ok ? "ok" : "FAIL", what); if (!ok) ++g_bad; }

// ---------------------------------------------------------------------------------------------------- fake engine objects
struct Obj { DWORD *vt; DWORD f[0x40]; };
static DWORD g_dm[0x100], g_renderer[0x400], g_scene[0x200], g_vfmt[0x40], g_descr[0x20];
static BYTE *g_owner;                                                          // [model+0x14]: +0xfa50 = current scene
static DWORD __fastcall Ret0(DWORD, DWORD) { return 0; }
static DWORD __fastcall RetField(DWORD self, DWORD) { return reinterpret_cast<Obj *>(self)->f[0]; }    // [obj+4]
static DWORD __fastcall RetField2(DWORD self, DWORD) { return reinterpret_cast<Obj *>(self)->f[1]; }   // [obj+8]
static DWORD g_vtModel[0x40], g_vtBuf[0x40];

// extras block: instance + manager with a new address for every copy, as the engine's frame arena
static BYTE g_arena[0x4000];
static int g_arenaAt;
static DWORD __fastcall ArenaAlloc(DWORD, DWORD, DWORD n) { const DWORD p = reinterpret_cast<DWORD>(g_arena + g_arenaAt); g_arenaAt += (n + 15) & ~15u; return p; }
static DWORD __fastcall Persist(DWORD, DWORD, DWORD n) { return reinterpret_cast<DWORD>(calloc(1, n)); }
static DWORD __fastcall One(DWORD, DWORD) { return 1; }
static DWORD __fastcall Drop1(DWORD, DWORD, DWORD) { return 0; }
static Obj g_mgr;
static DWORD __fastcall Manager(DWORD, DWORD) { return reinterpret_cast<DWORD>(&g_mgr); }

static void TestTag() {
    static DWORD vtMgr[0x40], vtInst[0x40], inst[0x20], drawable[4], rootObj[4], obj[4], objInst[0x20], mats[12 * 4];
    vtMgr[0x14 / 4] = reinterpret_cast<DWORD>(&One); vtMgr[0x94 / 4] = reinterpret_cast<DWORD>(&ArenaAlloc);
    vtMgr[0x98 / 4] = reinterpret_cast<DWORD>(&Persist); vtMgr[0xe0 / 4] = reinterpret_cast<DWORD>(&Drop1);
    g_mgr.vt = vtMgr;
    vtInst[0x6c / 4] = reinterpret_cast<DWORD>(&Manager);
    static Obj model; model.vt = g_vtModel; model.f[0] = reinterpret_cast<DWORD>(g_descr);
    g_descr[0x7c / 4] = 1;                                                    // one submesh record (0x30 bytes)
    inst[0] = reinterpret_cast<DWORD>(vtInst); inst[1] = reinterpret_cast<DWORD>(&model);
    inst[0x10 / 4] = inst[0x14 / 4] = reinterpret_cast<DWORD>(mats);
    rootObj[2] = 0x80; obj[0] = reinterpret_cast<DWORD>(rootObj); objInst[4] = reinterpret_cast<DWORD>(obj); drawable[1] = reinterpret_cast<DWORD>(objInst);
    DWORD old;
    VirtualProtect(reinterpret_cast<void *>(kSwitchByte & ~0xfffu), 0x1000, PAGE_EXECUTE_READWRITE, &old);
    *reinterpret_cast<BYTE *>(kSwitchByte) = 1;
    typedef void(__fastcall *SetBlur)(DWORD, DWORD, DWORD);
    const DWORD self = reinterpret_cast<DWORD>(inst), d = reinterpret_cast<DWORD>(drawable);
    DWORD last = 0;
    bool fresh = true, tagged = true, on = true;
    for (int frame = 0; frame < 4; ++frame) {
        *reinterpret_cast<BYTE *>(self + 8) = 0;                                 // the instance draw 0x50f7c0 clears it
        const int gate = Gate(d, self);
        on &= gate == 1;
        reinterpret_cast<SetBlur>(0x4f55b0)(self, 0, static_cast<DWORD>(gate));    // the engine's SetMotionBlur
        const DWORD block = inst[0x1c / 4];
        on &= *reinterpret_cast<BYTE *>(block + 0x88) == 1 && *reinterpret_cast<float *>(block + 0x84) == 1.0f;
        if (frame) { fresh &= block != last; tagged &= *reinterpret_cast<DWORD *>(block + kTag) == self; }
        last = block;
    }
    Expect(on, "gate -> engine SetMotionBlur: extras block enabled, strength 1.0");
    Expect(fresh, "the engine moves the extras block every frame (its address is no key)");
    Expect(tagged, "the block's copy carries the instance from the second frame on");
}

// ---------------------------------------------------------------------------------------------------- palette: plugin == engine
static float g_c85[42 * 4][4];
static int g_c85n;
static HRESULT __stdcall CatchVsConst(void *, UINT reg, const float *data, UINT n) {
    if (reg == 85) { g_c85n = static_cast<int>(n); memcpy(g_c85, data, n * 16); }
    return 0;
}
static HRESULT __stdcall Any(void *) { return 0; }

static __declspec(naked) void CallEnginePalette(DWORD, DWORD, DWORD, DWORD) {          // renderer, block, part, model
    __asm {
        push edi
        push ebx
        mov edi, [esp + 20]
        mov ecx, [esp + 24]
        push 0
        push 0
        push 0
        push 0
        push [esp + 32]         // block
        push [esp + 32]         // renderer
        mov eax, 0x50f0e0
        call eax
        add esp, 24
        pop ebx
        pop edi
        ret
    }
}

static const int kBones = 42, kAll = 60;
struct Block { DWORD total, pad[3]; float m[kAll][16]; float extra[kAll][4]; };
static Block g_block;
static DWORD g_part[0x20], g_boneList[kBones];
static Obj g_model;

static void Identity(float *m) { memset(m, 0, 64); m[0] = m[5] = m[10] = m[15] = 1.0f; }

static void TestPalette() {
    static DWORD vtDev[0x80];
    for (DWORD &v : vtDev) v = reinterpret_cast<DWORD>(&Any);
    vtDev[0x178 / 4] = reinterpret_cast<DWORD>(&CatchVsConst);
    static DWORD dev[4]; dev[0] = reinterpret_cast<DWORD>(vtDev);
    static alignas(16) DWORD rend[0x400];
    rend[3] = reinterpret_cast<DWORD>(dev);
    srand(5);
    g_block.total = kAll;
    for (auto &m : g_block.m) for (float &v : m) v = static_cast<float>(rand() % 2000 - 1000) / 100.0f;
    for (int b = 0; b < kBones; ++b) g_boneList[b] = static_cast<DWORD>((b * 17 + 3) % kAll);
    g_part[3] = kBones; g_part[4] = reinterpret_cast<DWORD>(g_boneList);
    CallEnginePalette(reinterpret_cast<DWORD>(rend), reinterpret_cast<DWORD>(&g_block), reinterpret_cast<DWORD>(g_part), reinterpret_cast<DWORD>(&g_model));
    static Draw d;
    const bool built = BuildPalette(d, reinterpret_cast<DWORD>(&g_block), reinterpret_cast<DWORD>(g_part));
    bool same = built && g_c85n == kBones * 4 && d.bones == kBones;
    for (int i = 0; same && i < kBones * 4; ++i) if (i % 4 != 3) same = !memcmp(g_c85[i], d.pal[i], 16);
    Expect(same, "bone palette: the plugin's rows equal the engine's 0x50f0e0 upload (42 bones, VS c85)");
}

// ---------------------------------------------------------------------------------------------------- history
static void TestHistory() {
    static History h;
    const double fps[] = {20, 30, 45, 60, 90, 144, 160, 240, 400};
    bool ok = true;
    const float scales[] = {1.0f, 2.0f};
    for (double f : fps) for (float scale : scales) {
        memset(&h, 0, sizeof(h));
        float vp[16]; Identity(vp);
        float pal[16] = {}, want = 0.0f, lo = 1e9f, hi = 0.0f;
        for (long k = 1; k < 400; ++k) {
            const double now = 1.0 + k / f + ((k * 7) % 5 - 2) * 0.0002;                 // jitter of +- 0.4 ms
            const float at[3] = {static_cast<float>(0.5 * (now - 1.0 - 200 / f)) * 0.1f, 0, 5};      // constant speed: 0.05 / s on screen
            Entry *e = h.Find(1, 2, k, now, at, nullptr);
            float age = 0;
            const Snap *p = e->Pick(now, kShutter * scale, &age);
            if (p && k > 100) { const float trail = (at[0] - p->at[0]) * TrailStrength(age, scale); if (trail < lo) lo = trail; if (trail > hi) hi = trail; }
            e->Push(now, kShutter * scale, vp, at, pal, 4);
        }
        want = 0.05f * kShutter * scale;
        printf("     %3.0f fps, scale %.0f: trail %.2f .. %.2f of the wanted length\n", f, scale, lo / want, hi / want);
        ok &= hi < 1.02f * want && lo > 0.93f * want;
    }
    Expect(ok, "history: the trail covers 1/30 s x scale at 20 .. 400 fps (93 .. 102 %)");
    memset(&h, 0, sizeof(h));
    float vp[16]; Identity(vp);
    const float a[3] = {0, 0, 5}, b[3] = {0.05f, 0, 5}, far_[3] = {1.2f, 0, 5};
    bool cut = false; float age;
    h.Find(1, 2, 1, 1.00, a, &cut)->Push(1.00, kShutter, vp, a, vp, 4);
    Expect(h.Find(1, 2, 2, 1.02, b, &cut)->Pick(1.02, kShutter, &age) && !cut, "history: small motion keeps the sample");
    Expect(!h.Find(1, 2, 3, 1.04, far_, &cut)->Pick(1.04, kShutter, &age) && cut, "history: a camera cut drops it");
    h.Find(1, 2, 4, 1.06, far_, &cut)->Push(1.06, kShutter, vp, far_, vp, 4);
    Expect(!h.Find(1, 2, 6, 1.08, far_, &cut)->Pick(1.08, kShutter, &age), "history: a frame without the batch drops it");
}

// ---------------------------------------------------------------------------------------------------- capture + replay
static const UINT W = 256, H = 128;
struct Vtx { float x, y, z; short n[4]; BYTE bw[4], bi[4]; };
static IDirect3DDevice9 *g_d;
static IDirect3DTexture9 *g_src;
static IDirect3DSurface9 *g_srcS, *g_zs;
static IDirect3DVertexShader9 *g_sceneVs;
static IDirect3DPixelShader9 *g_scenePs;
static Obj g_vb, g_ib;
static DWORD g_sub[0x10], g_batch[0x10];
static alignas(16) BYTE g_extras[0x90];

static bool ReadBack(DWORD *out) {
    IDirect3DSurface9 *sys = nullptr;
    D3DLOCKED_RECT lr = {};
    bool ok = SUCCEEDED(g_d->CreateOffscreenPlainSurface(W, H, D3DFMT_A8R8G8B8, D3DPOOL_SYSTEMMEM, &sys, nullptr)) &&
              SUCCEEDED(g_d->GetRenderTargetData(g_srcS, sys)) && SUCCEEDED(sys->LockRect(&lr, nullptr, D3DLOCK_READONLY));
    if (ok) { for (UINT y = 0; y < H; ++y) memcpy(out + y * W, static_cast<BYTE *>(lr.pBits) + y * lr.Pitch, W * 4); sys->UnlockRect(); }
    if (sys) sys->Release();
    return ok;
}

static bool Setup() {
    HWND wnd = CreateWindowA("STATIC", "mb", WS_POPUP, 0, 0, W, H, nullptr, nullptr, nullptr, nullptr);
    IDirect3D9 *d3d = Direct3DCreate9(D3D_SDK_VERSION);
    D3DPRESENT_PARAMETERS pp = {};
    pp.BackBufferWidth = W; pp.BackBufferHeight = H; pp.BackBufferFormat = D3DFMT_X8R8G8B8; pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    pp.hDeviceWindow = wnd; pp.Windowed = TRUE;
    if (!d3d || FAILED(d3d->CreateDevice(D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, wnd, D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_PUREDEVICE, &pp, &g_d))) return false;
    IDirect3DTexture9 *z = nullptr;
    const D3DVERTEXELEMENT9 me[] = {{0, 0, D3DDECLTYPE_FLOAT3, 0, D3DDECLUSAGE_POSITION, 0}, {0, 12, D3DDECLTYPE_SHORT4, 0, D3DDECLUSAGE_NORMAL, 0},
                                    {0, 20, D3DDECLTYPE_UBYTE4N, 0, D3DDECLUSAGE_BLENDWEIGHT, 0}, {0, 24, D3DDECLTYPE_UBYTE4N, 0, D3DDECLUSAGE_BLENDINDICES, 0}, D3DDECL_END()};
    IDirect3DVertexDeclaration9 *decl = nullptr;
    IDirect3DVertexBuffer9 *vb = nullptr; IDirect3DIndexBuffer9 *ib = nullptr;
    if (FAILED(g_d->CreateVertexShader(g_vs_mb_test_scene, &g_sceneVs)) || FAILED(g_d->CreatePixelShader(g_ps_mb_test_scene, &g_scenePs))) return false;
    if (FAILED(g_d->CreateTexture(W, H, 1, D3DUSAGE_DEPTHSTENCIL, kINTZ, D3DPOOL_DEFAULT, &z, nullptr)) || FAILED(z->GetSurfaceLevel(0, &g_zs)) ||
        FAILED(g_d->CreateTexture(W, H, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &g_src, nullptr)) || FAILED(g_src->GetSurfaceLevel(0, &g_srcS)) ||
        FAILED(g_d->CreateVertexDeclaration(me, &decl)) || FAILED(g_d->CreateVertexBuffer(8 * sizeof(Vtx), 0, 0, D3DPOOL_DEFAULT, &vb, nullptr)) ||
        FAILED(g_d->CreateIndexBuffer(36 * 2, 0, D3DFMT_INDEX16, D3DPOOL_DEFAULT, &ib, nullptr))) return false;
    // a box, normals outwards along the diagonal, every corner on four other bones
    Vtx *v = nullptr; WORD *ix = nullptr;
    vb->Lock(0, 0, reinterpret_cast<void **>(&v), 0);
    for (int i = 0; i < 8; ++i) {
        const float x = i & 1 ? 1.0f : -1.0f, y = i & 2 ? 1.0f : -1.0f, z1 = i & 4 ? 1.0f : -1.0f;
        v[i] = {x, y, z1, {static_cast<short>(x * 18000), static_cast<short>(y * 18000), static_cast<short>(z1 * 18000), 0}, {100, 80, 50, 25},
                {static_cast<BYTE>(i * 5), static_cast<BYTE>(41 - i), static_cast<BYTE>(i * 3 + 1), static_cast<BYTE>(41)}};
    }
    vb->Unlock();
    static const WORD box[36] = {0, 2, 1, 1, 2, 3, 4, 5, 6, 5, 7, 6, 0, 1, 4, 1, 5, 4, 2, 6, 3, 3, 6, 7, 0, 4, 2, 2, 4, 6, 1, 3, 5, 3, 7, 5};
    ib->Lock(0, 0, reinterpret_cast<void **>(&ix), 0); memcpy(ix, box, sizeof(box)); ib->Unlock();
    // engine objects as the capture reads them
    g_dm[0x284 / 4] = reinterpret_cast<DWORD>(g_renderer); *reinterpret_cast<DWORD *>(kRenderGlobal) = reinterpret_cast<DWORD>(g_dm);
    g_renderer[3] = reinterpret_cast<DWORD>(g_d); g_renderer[0x1c / 4] = reinterpret_cast<DWORD>(g_vfmt); g_vfmt[0x24 / 4] = reinterpret_cast<DWORD>(decl);
    static DWORD vtVb[8], vtIb[8];
    vtVb[1] = reinterpret_cast<DWORD>(&Ret0); vtVb[2] = reinterpret_cast<DWORD>(&RetField); vtVb[4] = reinterpret_cast<DWORD>(&RetField2);
    vtIb[1] = reinterpret_cast<DWORD>(&RetField);
    g_vb.vt = vtVb; g_vb.f[0] = reinterpret_cast<DWORD>(vb); g_vb.f[1] = sizeof(Vtx);
    g_ib.vt = vtIb; g_ib.f[0] = reinterpret_cast<DWORD>(ib);
    g_owner = static_cast<BYTE *>(calloc(1, 0xfa60)); *reinterpret_cast<DWORD *>(g_owner + 0xfa50) = reinterpret_cast<DWORD>(g_scene);
    DWORD *model = reinterpret_cast<DWORD *>(&g_model);
    model[0x14 / 4] = reinterpret_cast<DWORD>(g_owner); model[0x40 / 4] = reinterpret_cast<DWORD>(&g_ib);
    g_part[0x18 / 4] = reinterpret_cast<DWORD>(&g_vb); g_part[0x28 / 4] = 8;
    g_batch[0x10 / 4] = reinterpret_cast<DWORD>(&g_model); g_batch[0x14 / 4] = reinterpret_cast<DWORD>(g_extras); g_batch[0x18 / 4] = reinterpret_cast<DWORD>(g_part);
    g_batch[0x1c / 4] = reinterpret_cast<DWORD>(g_sub); g_batch[0x24 / 4] = reinterpret_cast<DWORD>(&g_block); g_batch[0x28 / 4] = 12 << 1;
    *reinterpret_cast<float *>(g_extras + 0x84) = 1.0f; g_extras[0x88] = 1; *reinterpret_cast<DWORD *>(g_extras + kTag) = 0x1234;
    return true;
}

// the scene without blur: a striped box drawn with the engine's own skinning arithmetic (test shader); then the plugin's pass
// speed = world units per second along x; returns the picture of the last frame
static void Run(bool skinned, double fps, float speed, int frames, DWORD *out) {
    DWORD old;
    VirtualProtect(reinterpret_cast<void *>(kCullTable & ~0xfffu), 0x1000, PAGE_EXECUTE_READWRITE, &old);
    *reinterpret_cast<DWORD *>(kCullTable + 4) = D3DCULL_NONE;
    memset(&g_history, 0, sizeof(g_history));
    g_descr[1] = skinned ? 1 : 0;
    alignas(16) float proj[16] = {1.0f, 0, 0, 0, 0, 2.0f, 0, 0, 0, 0, 1.01f, 1, 0, 0, -1.01f, 0};         // z 1 .. 100, w = z
    memcpy(reinterpret_cast<float *>(g_renderer + 0x4f0 / 4), proj, 64); memcpy(reinterpret_cast<float *>(g_renderer + 0x570 / 4), proj, 64);
    g_d->SetRenderTarget(0, g_srcS); g_d->SetDepthStencilSurface(g_zs);
    g_now = 10.0;
    for (int k = 0; k < frames; ++k) {
        ++g_frameNo; g_now += 1.0 / fps;
        const float x = speed * static_cast<float>((k - (frames - 1)) / fps);                       // ends at x = 0
        for (auto &m : g_block.m) { Identity(m); m[12] = x; m[14] = 6.0f; }
        memcpy(g_renderer + 0x5b0 / 4, g_block.m[0], 64);
        g_d->BeginScene();
        g_d->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER, 0xff101010, 1.0f, 0);
        static float rows[kBones * 4][4];
        for (int b = 0; b < kBones; ++b) for (int r = 0; r < 3; ++r) for (int c = 0; c < 4; ++c) rows[4 * b + r][c] = g_block.m[g_boneList[b]][4 * c + r];
        g_d->SetVertexDeclaration(reinterpret_cast<IDirect3DVertexDeclaration9 *>(g_vfmt[0x24 / 4]));
        g_d->SetVertexShader(g_sceneVs); g_d->SetPixelShader(g_scenePs);
        g_d->SetVertexShaderConstantF(12, proj, 4); g_d->SetVertexShaderConstantF(85, rows[0], kBones * 4);
        g_d->SetStreamSource(0, reinterpret_cast<IDirect3DVertexBuffer9 *>(g_vb.f[0]), 0, sizeof(Vtx));
        g_d->SetIndices(reinterpret_cast<IDirect3DIndexBuffer9 *>(g_ib.f[0]));
        g_d->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE); g_d->SetRenderState(D3DRS_ZENABLE, D3DZB_TRUE); g_d->SetRenderState(D3DRS_ZWRITEENABLE, TRUE);
        g_d->SetRenderState(D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
        g_d->DrawIndexedPrimitive(D3DPT_TRIANGLELIST, 0, 0, 8, 0, 12);
        CaptureSafe(reinterpret_cast<DWORD>(g_batch), reinterpret_cast<DWORD>(g_extras));
        
        if (g_count) ReplaySafe(reinterpret_cast<DWORD>(g_scene));
        ReleaseDraws();
        g_d->EndScene();
    }
    ReadBack(out);
}

static int Diff(const DWORD *a, const DWORD *b, int tol) {
    int n = 0;
    for (UINT i = 0; i < W * H; ++i) for (int s = 0; s < 24; s += 8) if (abs(static_cast<int>(a[i] >> s & 255) - static_cast<int>(b[i] >> s & 255)) > tol) { ++n; break; }
    return n;
}

static void SaveBmp(const char *name, const DWORD *px) {
    char dir[MAX_PATH], path[MAX_PATH];
    if (!GetEnvironmentVariableA("MB_TEST_OUT", dir, MAX_PATH)) return;
    sprintf_s(path, "%s\\%s.bmp", dir, name);
    BITMAPFILEHEADER fh = {0x4d42, 54 + W * H * 4, 0, 0, 54};
    BITMAPINFOHEADER ih = {40, static_cast<LONG>(W), -static_cast<LONG>(H), 1, 32, BI_RGB, W * H * 4, 0, 0, 0, 0};
    FILE *f = nullptr;
    if (!fopen_s(&f, path, "wb") && f) { fwrite(&fh, 14, 1, f); fwrite(&ih, 40, 1, f); fwrite(px, 4, W * H, f); fclose(f); }
}

static LONG WINAPI Fault(EXCEPTION_POINTERS *e) {
    printf("FAIL exception %08lx at %p, address %08lx\n", e->ExceptionRecord->ExceptionCode, e->ExceptionRecord->ExceptionAddress,
           e->ExceptionRecord->NumberParameters > 1 ? static_cast<unsigned long>(e->ExceptionRecord->ExceptionInformation[1]) : 0ul);
    ExitProcess(3);
}

int EngineTest() {
    setvbuf(stdout, nullptr, _IONBF, 0);
    SetUnhandledExceptionFilter(Fault);
    Expect(*reinterpret_cast<const WORD *>(0x400000) == IMAGE_DOS_SIGNATURE, "exe image present at 0x400000");
    if (g_bad) return 1;
    InitializeCriticalSection(&g_logLock);
    char dir[MAX_PATH];
    GetTempPathA(MAX_PATH, dir);
    sprintf_s(g_logPath, "%smb_engine_test_%lu.log", dir, GetCurrentProcessId());
    QueryPerformanceFrequency(&g_freq);
    bool guards = true;
    for (const Guard &g : kGuards) guards &= Matches(g.va, g.orig, g.len);
    Expect(guards, "every render guard matches the exe");
    g_renderOk = true; g_strengthScale = 1.0f;
    for (DWORD &v : g_vtModel) v = reinterpret_cast<DWORD>(&RetField);
    g_model.vt = g_vtModel; g_model.f[0] = reinterpret_cast<DWORD>(g_descr); g_descr[1] = 1;
    TestTag();
    TestPalette();
    TestHistory();
    Expect(Setup(), "D3D9 pure HAL device, INTZ depth, fake batch of a 42-bone box");
    if (g_bad) return 1;
    static DWORD still[W * H], plain[W * H], slow[W * H], fast[W * H], rigid[W * H], scale2[W * H], show[W * H], refresh[W * H];
    g_strengthScale = 1.0f;
    const float speed = 60.0f;
    Run(true, 30, speed, 1, plain);                                                       // first sight: nothing drawn = the scene itself
    Expect(g_stDrawn == 0 && g_stFirst == 1, "first frame: no history, nothing drawn");
    Run(true, 60, 0.0f, 10, still);
    Expect(g_stDrawn == 9 && Diff(plain, still, 0) == 0, "standing still: 9 draws, the picture equals the scene pixel for pixel");
    g_stDrawn = 0;
    Run(true, 30, speed, 12, slow); SaveBmp("skinned_30fps", slow); SaveBmp("scene", plain);
    printf("     moving at 30 fps: %d pixels changed, drawn %ld, longest trail %.1f px\n", Diff(plain, slow, 2), g_stDrawn, g_stTrail);
    Expect(g_stDrawn == 11 && Diff(plain, slow, 2) > 1500, "moving: the skinned box leaves a trail");
    Run(true, 150, speed, 40, fast); SaveBmp("skinned_150fps", fast);
    printf("     150 fps against 30 fps: %d pixels differ by more than 3\n", Diff(slow, fast, 3));
    Expect(Diff(slow, fast, 3) < 60, "the trail at 150 fps equals the one at 30 fps");
    Run(false, 30, speed, 12, rigid);
    SaveBmp("rigid_30fps", rigid);
    printf("     skinned against rigid: %d pixels differ by more than 1, %d by more than 8; rigid trail %d px changed\n", Diff(slow, rigid, 1), Diff(slow, rigid, 8), Diff(plain, rigid, 2));
    Expect(Diff(slow, rigid, 1) < 30, "skinned (42 bones, vertex texture) equals rigid (World)");
    g_strengthScale = 2.0f; Run(true, 60, speed, 40, scale2); SaveBmp("skinned_scale2", scale2);
    Expect(Diff(plain, scale2, 2) > Diff(plain, slow, 2) * 5 / 4, "StrengthScale 2 makes the trail longer");
    g_strengthScale = 1.0f; g_show = 1; Run(true, 60, speed, 20, show); SaveBmp("show", show); g_show = 0;
    int red = 0, box = 0;
    for (UINT i = 0; i < W * H; ++i) if (plain[i] != plain[0]) { ++box; red += (show[i] & 0xff) == 64; }          // blue 0.25 = drawn by the pass
    printf("     Show=1: %d of the object's %d pixels drawn by the pass\n", red, box);
    Expect(red == box, "Show=1 paints the whole moving object: the blur VS rounds to the engine's depth on every pixel");
    // the same after a device reset path: resources released and made again
    ReleaseResources();
    Run(true, 30, speed, 12, refresh);
    Expect(Diff(slow, refresh, 0) == 0, "after a release of all D3D objects the picture is the same");
    Expect(g_errors == 0 && g_renderOk && g_stFormat == 0 && g_stOverflow == 0, "no D3D error, no fault, nothing skipped");
    FILE *f = nullptr;
    if (!fopen_s(&f, g_logPath, "r") && f) { char line[512]; while (fgets(line, sizeof(line), f)) printf("     log: %s", line); fclose(f); }
    DeleteFileA(g_logPath);
    printf("%s\n", g_bad ? "RESULT FAIL" : "RESULT PASS");
    return g_bad ? 1 : 0;
}
