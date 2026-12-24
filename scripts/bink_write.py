"""Bink 1 (BIKi) writer: makes a .bik the game plays from any movie ffmpeg reads. Python and numpy, any system, no RAD Video Tools.

Made for the end credits: still text on black, with fades. A block of 8 x 8 pixels is one of three kinds:
  SKIP  the picture before is still right (difference per pixel up to THRESHOLD, not visible)
  FILL  one colour
  RAW   the 64 pixels as they are: no transform, no loss
so there is no motion search and no DCT. A movie with much motion would work too, but become very large.
Sound: Bink Audio in its DCT form, stereo, blocks of 2048 samples that overlap by 128, 0.75 s ahead of the picture as in the
game's own movies. The step size of each critical band follows the level of the band.

The bit stream was written from the public description of the format (https://wiki.multimedia.cx/index.php/Bink_Video and the
behaviour of FFmpeg's decoder); this is our own code and holds no part of either. A plane starts with its Huffman trees (all
tree 0 here: plain 4-bit symbols), then for each row of blocks the values that are not buffered yet: count, then values.
The planes come in the order Y, V, U, each on a 32-bit boundary; the first word of the picture is the offset of the V plane.

  convert(src, dst, ffmpeg, pool=None)    one movie; pool = concurrent.futures pool: picture and sound in parallel
  read_header(path)                       dict of the header fields, ValueError when it is not a whole Bink file
"""
import os, queue, struct, subprocess, tempfile, threading
import numpy as np

W, H, FPS, RATE = 1280, 720, 30, 44100
THRESHOLD = 3
SKIP, FILL, RAW = 0, 6, 9
REPEATS = ((32, 15), (12, 14), (8, 13), (4, 12))              # repeats of the last block type and their symbols
N, OVERLAP = 2048, 128
HOP = N - OVERLAP
PRELOAD = 18                                                  # blocks of sound in the first frame (as in the game's movies)
CHUNK = 1500                                                  # blocks of sound per task (65 s)
CRITICAL = (100, 200, 300, 400, 510, 630, 770, 920, 1080, 1270, 1480, 1720, 2000, 2320, 2700, 3150, 3700, 4400, 5300, 6400, 7700,
            9500, 12000, 15500, 24500)                        # critical bands of hearing, Hz
RUNS = (2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 32, 64)
LONGEST = [max((j for j in range(16) if RUNS[j] <= n), default=-1) for n in range(65)]        # longest run that fits
SHIFT = np.arange(17, dtype=np.uint32)
STEP = 0.15289164787221953823                                 # quantiser i = root * exp(i * STEP)


class Bits:
    """little-endian bit stream"""
    def __init__(self): self.out, self.acc, self.k = bytearray(), 0, 0

    def put(self, value, n):
        self.acc |= value << self.k; self.k += n
        if self.k > 512: self._flush()

    def _flush(self):
        n = self.k >> 3
        self.out += (self.acc & ((1 << n * 8) - 1)).to_bytes(n, 'little'); self.acc >>= n * 8; self.k &= 7

    def data(self, b):
        """whole bytes at any bit position"""
        self._flush(); x = self.acc | int.from_bytes(b, 'little') << self.k; n = len(b)
        x = x.to_bytes(n + 1, 'little'); self.out += x[:n]; self.acc = x[n]

    def array(self, bits):
        """array of 0 / 1"""
        n = bits.size; whole = n & ~7
        if whole: self.data(np.packbits(bits[:whole], bitorder='little').tobytes())
        for b in bits[whole:].tolist(): self.put(b, 1)

    def align(self): self.put(0, -(len(self.out) * 8 + self.k) % 32)

    def bytes(self):
        self.align(); self._flush(); return bytes(self.out)


# ---------------------------------------------------------------- picture
def count_bits(width, bw):
    """bits of the count in front of each kind of value"""
    lg = lambda x: (x + 511).bit_length()
    w = width >> 3
    return dict(types=lg(w), sub=lg(width >> 4), colours=lg(bw * 64), patterns=lg(bw << 3), rest=lg(w), runs=lg(bw * 48))


def put_types(o, row, bits):
    o.put(len(row), bits)
    if (row == row[0]).all(): o.put(1 | int(row[0]) << 1, 5); return
    o.put(0, 1); cut = np.flatnonzero(np.diff(row)) + 1
    for a, b in zip([0] + cut.tolist(), cut.tolist() + [len(row)]):
        v = int(row[a]); o.put(v, 4); k = b - a - 1
        for r, s in REPEATS:
            while k >= r: o.put(s, 4); k -= r
        for _ in range(k): o.put(v, 4)


def plane_bits(types, data):
    """one plane: types (rows x blocks), data = the colours of each row as bytes (b'' = none)"""
    bh, bw = types.shape; n = count_bits(bw * 8, bw); o = Bits()
    o.put(0, 4 + 4 + 64 + 4 + 4 * 4)                          # trees: types, sub types, 16 + 1 for colours, patterns, x, y, runs
    limit = (1 << n['types']) - 1; have = 0; rows = [y for y in range(bh) if data[y]]; rows.reverse(); read = -1; done = False
    same = (types == types[:, :1]).all(1)
    for y in range(bh):
        if have <= y:                                         # as many rows of one type as the count allows, else one row
            k = 1
            while same[y] and y + k < bh and (k + 1) * bw <= limit and same[y + k] and types[y + k, 0] == types[y, 0]: k += 1
            put_types(o, types[y:y + k].ravel(), n['types']); have = y + k
        if y == 0: o.put(0, n['sub'])
        if read < y and not done:                             # a count of 0 ends the colours of the plane: read the next row ahead
            if rows:
                read = rows.pop(); d = np.frombuffer(data[read], np.uint8)
                o.put(len(d), n['colours']); o.put(0, 1); o.data(((d >> 4) | (d << 4)).tobytes())
            else: o.put(0, n['colours']); done = True
        if y == 0: o.put(0, n['patterns'] + 4 * n['rest'] + n['runs'])
    return o.bytes()


def plane(cur, seen):
    """bits of one plane; seen = the picture the player has, brought up to date (None: the first picture)"""
    h, w = cur.shape; bh, bw = h >> 3, w >> 3; types = np.zeros((bh, bw), np.uint8); data = [b''] * bh
    if seen is None: ys, xs = [a.ravel() for a in np.indices((bh, bw))]
    else: ys, xs = np.nonzero((cur.view(np.uint64) != seen.view(np.uint64)).reshape(bh, 8, bw).any(1))
    if len(ys):
        c = cur.reshape(bh, 8, bw, 8)[ys, :, xs]
        if seen is not None:
            s = seen.reshape(bh, 8, bw, 8)[ys, :, xs]; far = (np.maximum(c, s) - np.minimum(c, s)).max((1, 2)) > THRESHOLD
            c, ys, xs = c[far], ys[far], xs[far]
    if seen is None: seen = np.empty((h, w), np.uint8)
    if len(ys):
        c = c.reshape(-1, 64); lo = c.min(1); flat = c.max(1) - lo <= 1; c[flat] = lo[flat, None]
        types[ys, xs] = np.where(flat, FILL, RAW); seen.reshape(bh, 8, bw, 8)[ys, :, xs] = c.reshape(-1, 8, 8)
        keep = np.ones(c.shape, bool); keep[flat, 1:] = False; ends = np.searchsorted(ys, np.arange(bh + 1))
        for y in range(bh):
            a, b = ends[y], ends[y + 1]
            if b > a: data[y] = c[a:b][keep[a:b]].tobytes()
    return plane_bits(types, data), seen


def frames(pipe, size, ahead=4):
    """whole frames from the pipe, read by a thread while the one before is worked on; a buffer stays valid for two steps"""
    free, full = queue.Queue(), queue.Queue()
    for _ in range(ahead + 2): free.put(bytearray(size))

    def read():
        try:
            while True:
                b = free.get(); m = memoryview(b); got = 0
                while b is not None and got < size:
                    k = pipe.readinto(m[got:])
                    if not k: full.put(ValueError('the last frame is cut') if got else None); return
                    got += k
                full.put(b)
        except (OSError, ValueError, TypeError) as e: full.put(ValueError(str(e)))
    threading.Thread(target=read, daemon=True).start(); held = []
    while True:
        b = full.get()
        if b is None: return
        if isinstance(b, ValueError): raise b
        yield b; held.append(b)
        if len(held) > 1: free.put(held.pop(0))


def video(src, ffmpeg, path):
    """picture packets of src into the file path; returns their sizes"""
    p = subprocess.Popen([ffmpeg, '-v', 'error', '-nostdin', '-i', src, '-map', '0:v:0', '-r', str(FPS), '-s', '%dx%d' % (W, H),
                          '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE, bufsize=0)
    fs = W * H * 3 // 2; sizes = []; seen = [None] * 3; last = None
    cut = ((0, W * H, H, W), (W * H * 5 // 4, fs, H // 2, W // 2), (W * H, W * H * 5 // 4, H // 2, W // 2))     # Y, V, U
    still = [plane_bits(np.zeros((h >> 3, w >> 3), np.uint8), [b''] * (h >> 3)) for _, _, h, w in cut]
    still = struct.pack('<I', 4 + len(still[0])) + b''.join(still)
    try:
        with open(path, 'wb') as f:
            for b in frames(p.stdout, fs):
                if b == last: pk = still
                else:
                    a = np.frombuffer(b, np.uint8); planes = []
                    for i, (s, e, h, w) in enumerate(cut):
                        bits, seen[i] = plane(a[s:e].reshape(h, w), seen[i]); planes.append(bits)
                    pk = struct.pack('<I', 4 + len(planes[0])) + b''.join(planes)
                f.write(pk); sizes.append(len(pk)); last = b
    except BaseException: p.kill(); raise
    if p.wait() or not sizes: raise ValueError('ffmpeg could not read the picture of %s to its end' % src)
    return sizes


# ---------------------------------------------------------------- sound
class Sound:
    def __init__(self):
        half = (RATE + 1) // 2; nb = 1
        while nb < 25 and half > CRITICAL[nb - 1]: nb += 1
        self.root = N ** .5 / 32768; self.q = np.exp(np.arange(96) * STEP)          # in units of root
        self.bands = np.array([2] + [(CRITICAL[i - 1] * N // half) & ~1 for i in range(1, nb)]); self.sizes = np.diff(np.append(self.bands, N))
        n = np.arange(N); self.turn = np.exp(-1j * np.pi * n / (2 * N)) / self.root; self.order = np.concatenate((n[::2], n[::-2]))
        self.share = np.linspace(.12, .4, nb)                 # step size against the level of the band
        self.groups = np.concatenate(([2], np.arange(10, N, 8))); self.ends = np.append(self.groups[1:], N)

    def first(self, o, v):
        """the two lowest coefficients: a float of 5 + 23 + 1 bits"""
        m, p = np.frexp(abs(v)); p = max(int(p), 0); m = min(int(round(abs(v) * 2. ** (23 - p))), (1 << 23) - 1)
        o.put(p | m << 5 | int(v < 0) << 28, 29)

    def block(self, o, channels):
        o.put(0, 2)
        for x in channels:                                    # DCT-II by an FFT of the same length
            c = (np.fft.fft(x[self.order]) * self.turn).real; self.first(o, c[0] / 2); self.first(o, c[1])
            m = np.abs(c[2:]); at = self.bands - 2
            level = np.sqrt(np.add.reduceat(m * m, at) / self.sizes); peak = np.maximum.reduceat(m, at)
            i = np.clip(np.log(np.maximum(np.maximum(level * self.share, peak / 16000), 1)) / STEP, 0, 95).astype(np.uint8)
            o.data(i.tobytes()); v = np.zeros(N, np.uint32); v[2:] = np.rint(m / np.repeat(self.q[i], self.sizes)); neg = c < 0
            width = np.frexp(np.maximum.reduceat(v, self.groups).astype(np.float64))[1]
            cut = np.flatnonzero(np.diff(width)) + 1; at, head = [], []            # runs of groups of the same width
            for a, b, k in zip([0] + cut.tolist(), cut.tolist() + [len(width)], width[np.append(0, cut)].tolist()):
                while a < b:
                    r = LONGEST[min(b - a, 64)]; at.append(a); head.append(k << 1 if r < 0 else 1 | r << 1 | k << 5); a += 1 if r < 0 else RUNS[r]
            k = np.repeat(width, self.ends - self.groups); w = v[2:]; hit = w != 0       # value, then its sign when it is not 0
            head = np.array(head, np.uint32); where = self.groups[at] - 2
            vals = np.insert(w | (neg[2:] & hit).astype(np.uint32) << k.astype(np.uint32), where, head)
            lens = np.insert(k + hit, where, np.where(head & 1, 9, 5)); vals, lens = vals[lens > 0], lens[lens > 0]
            o.array((((vals[:, None] >> SHIFT) & 1).astype(np.uint8))[SHIFT < lens[:, None]])
        o.align()


def pcm(src, ffmpeg):
    r = subprocess.run([ffmpeg, '-v', 'error', '-nostdin', '-i', src, '-map', '0:a:0', '-ac', '2', '-ar', str(RATE), '-f', 's16le', '-'],
                       stdout=subprocess.PIPE)
    if r.returncode or len(r.stdout) < 4: raise ValueError('ffmpeg could not read the sound of %s' % src)
    return np.frombuffer(r.stdout, '<i2').reshape(-1, 2)


def sound(samples):
    """sound blocks (bytes) of samples (whole hops + the overlap)"""
    s = Sound(); x = samples.T / 32768.; out = []
    for k in range(0, x.shape[1] - N + 1, HOP):
        o = Bits(); s.block(o, x[:, k:k + N]); out.append(o.bytes())
    return out


def sound_tasks(src, ffmpeg):
    x = pcm(src, ffmpeg); n = -(-len(x) // HOP); x = np.pad(x, ((0, n * HOP + OVERLAP - len(x)), (0, 0)))
    return [x[a * HOP:min(a + CHUNK, n) * HOP + OVERLAP] for a in range(0, n, CHUNK)]


# ---------------------------------------------------------------- file
def write(dst, vpath, sizes, blocks):
    """the .bik from the picture packets in vpath and the sound blocks"""
    n = len(sizes); sound_, at = [], 0
    for i in range(n):
        want = PRELOAD if i == 0 else -(-(i * RATE + RATE * FPS * 3 // 4) // (FPS * HOP))
        b = blocks[at:max(at, want)]; at += len(b); s = struct.pack('<I', len(b) * HOP * 4) + b''.join(b) if b else b''
        sound_.append(struct.pack('<I', len(s)) + s)
    head = 44 + 12 + 4 * (n + 1); pos = np.cumsum([head] + [len(s) + v for s, v in zip(sound_, sizes)]); size = int(pos[-1])
    if size >= 1 << 32: raise ValueError('the movie is too large for a Bink file')
    with open(dst, 'wb') as f, open(vpath, 'rb') as v:
        f.write(struct.pack('<4s10I', b'BIKi', size - 8, n, int(np.diff(pos).max()), n, W, H, FPS, 1, 0, 1))
        f.write(struct.pack('<IHHI', PRELOAD * HOP * 4, RATE, 0x7000, 0) + struct.pack('<%dI' % (n + 1), head | 1, *pos[1:].tolist()))
        for s, k in zip(sound_, sizes): f.write(s); f.write(v.read(k))
    return n, size


class Now:
    """a pool that works at once, in this process"""
    class Result:
        def __init__(self, v): self.v = v
        def result(self): return self.v
    def submit(self, fn, *a): return self.Result(fn(*a))


def start(src, dst, ffmpeg, pool):
    """starts the work for one movie; finish() waits for it and writes dst"""
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(dst) + '.', suffix='.part', dir=os.path.dirname(os.path.abspath(dst))); os.close(fd)
    try: return dict(dst=dst, tmp=tmp, video=pool.submit(video, src, ffmpeg, tmp), sound=[pool.submit(sound, t) for t in sound_tasks(src, ffmpeg)])
    except BaseException: os.remove(tmp); raise


def finish(job):
    new = job['tmp'][:-5] + '.new'
    try:
        r = write(new, job['tmp'], job['video'].result(), sum((s.result() for s in job['sound']), []))
        os.replace(new, job['dst']); return r
    finally:
        for p in (new, job['tmp']):
            if os.path.exists(p): os.remove(p)


def convert(src, dst, ffmpeg, pool=None): return finish(start(src, dst, ffmpeg, pool or Now()))


def read_header(path):
    with open(path, 'rb') as f: d = f.read(56)
    if len(d) < 44 or d[:3] != b'BIK' or d[3:4] not in b'fghi': raise ValueError('%s is not a Bink 1 movie' % path)
    size, frames, _, _, w, h, num, den, _, tracks = struct.unpack_from('<10I', d, 4)
    if size + 8 != os.path.getsize(path): raise ValueError('%s is not complete' % path)
    return dict(frames=frames, width=w, height=h, fps=num / max(den, 1), tracks=tracks, size=size + 8)
