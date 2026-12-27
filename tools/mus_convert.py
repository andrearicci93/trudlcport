"""mus_convert.py - Xbox music control files (music\\<name>\\<name>.mus) as PC files by their layout ('musconv').

tools/music_convert.py learned the byte order of every word of the first 0x2560 bytes from the base game's file pairs. Here
the same bytes follow from the layout, so no table is needed: every word is one 32-bit number except the fields below.
  header    16 words: 'Mus!' (kept), [2] offset of the preset table, [4] format version (PC value), [6] songs, [7] tracks,
            [9] offset of the track records, [10] number and [11] offset of the marks, [12] samples, [13] programs, [14] presets
  0x40      offsets of the songs, then of the programs; at [2] the offsets of the presets; then the sample records
  sample    0x34 bytes: name[20], 8 words. They describe the .sam file, which is another one on the PC: the PC record is taken
  program   name[20], number of splits, per split 0x68 bytes with four single bytes (key and velocity range) at +0x40
  preset    name[20], bank, number, number of layers, per layer a word, four single bytes (the same ranges) and a word
  song      'QSMa' (kept), tempo, 4 x 16 bit, a word, 4 bytes (kept), the path of the source file and the event bytes (kept)
  marks     32-bit offsets into the events; track records of 0x58 bytes: numbers, [4] the samples of the track
A name field is 20 bytes whatever stands behind its end (left-overs of the authoring tool, the same on the PC).
Two things come from files of the player: the length of the track from the Xbox .mul (rounded to 256 samples like the PC
container, music_convert.convert_mul), and the version, the sample records and the drive letter of the path from the .mus of
a base game track in the player's bigfile.000 (they are the same in all of them). The .sam of a DLC track is the PC .sam of
that base game track. Anything that does not fit this layout is an error, never a guess.
Self-test on a made-up file: python -I tools/release/test_mus_convert.py
"""
import struct

PC_TRACK = 'l3_chapel_mus_01'                 # the base game track whose PC files give the samples (any one would do)
NAME, SAMPLE, SPLIT, LAYER, TRACK = 20, 0x34, 0x68, 12, 0x58
SPLIT_RANGES = 0x40                           # key and velocity range of a program split
HEADER = 0x40
VERSION, SONGS, TRACKS, TRACK_AT, MARKS, MARK_AT, SAMPLES, PROGRAMS, PRESETS = 4, 6, 7, 9, 10, 11, 12, 13, 14


def pc_name(ext):
    """name of the base game track's file in the player's bigfile.000 (spec 0xffffffff)"""
    return 'pc-w\\music\\%s\\%s.%s' % (PC_TRACK, PC_TRACK, ext)


def layout(d, endian):
    """(header words, {table: offsets}, start of the sample records) of a .mus file; ValueError when it does not fit"""
    if len(d) < HEADER or len(d) % 4 or d[:4] != b'Mus!': raise ValueError('no .mus file')
    h = struct.unpack_from(endian + '16I', d)
    presets_at = HEADER + 4 * (h[SONGS] + h[PROGRAMS]); samples_at = presets_at + 4 * h[PRESETS]
    if h[2] != presets_at or samples_at + SAMPLE * h[SAMPLES] > len(d): raise ValueError('.mus tables do not fit the header')
    first = struct.unpack_from('%s%dI' % (endian, h[SONGS] + h[PROGRAMS]), d, HEADER)
    tables = dict(songs=first[:h[SONGS]], programs=first[h[SONGS]:], presets=struct.unpack_from('%s%dI' % (endian, h[PRESETS]), d, presets_at))
    if h[SONGS] != 1 or not h[SAMPLES] or any(o % 4 or o < samples_at or o >= len(d) for t in tables.values() for o in t):
        raise ValueError('.mus tables: %d songs, an offset outside the file' % h[SONGS])
    if h[MARK_AT] + 4 * h[MARKS] != h[TRACK_AT] or h[TRACK_AT] + TRACK * h[TRACKS] != len(d) or h[MARK_AT] < tables['songs'][0] + 0x1c:
        raise ValueError('.mus marks and tracks do not end the file')
    return h, tables, samples_at


def count_at(d, at, limit):
    """a number of records in the Xbox file, at most limit of them"""
    n, = struct.unpack_from('>I', d, at)
    if not 0 < n <= limit: raise ValueError('.mus record with %d parts' % n)
    return n


def kept(d, h, tables):
    """[(start, end)] of the bytes that are no 32-bit numbers and stay as they are"""
    out = []
    for at in tables['programs']:
        n = count_at(d, at + NAME, (len(d) - at - NAME - 4) // SPLIT)
        out += [(at, at + NAME)] + [(at + NAME + 4 + SPLIT * k + SPLIT_RANGES,) * 2 for k in range(n)]
    for at in tables['presets']:
        n = count_at(d, at + NAME + 8, (len(d) - at - NAME - 12) // LAYER)
        out += [(at, at + NAME)] + [(at + NAME + 12 + LAYER * k + 4,) * 2 for k in range(n)]
    song = tables['songs'][0]
    out += [(song, song + 4), (song + 0x14, h[MARK_AT])]
    return [(a, b if b > a else a + 4) for a, b in out]    # a range field: its four bytes


def convert(xbox_mus, xbox_mul, pc_mus):
    """the PC .mus of an Xbox one; xbox_mul: the Xbox stream of the track, pc_mus: the PC .mus of a base game track"""
    h, tables, samples_at = layout(xbox_mus, '>'); ph, ptables, psamples_at = layout(pc_mus, '<')
    out = bytearray(struct.pack('<%dI' % (len(xbox_mus) // 4), *struct.unpack('>%dI' % (len(xbox_mus) // 4), xbox_mus)))
    out[:4] = xbox_mus[:4]
    struct.pack_into('<I', out, 4 * VERSION, ph[VERSION])
    for a, b in kept(xbox_mus, h, tables): out[a:b] = xbox_mus[a:b]
    if ph[SAMPLES] != h[SAMPLES]: raise ValueError('.mus of the PC game: %d samples, the Xbox file has %d' % (ph[SAMPLES], h[SAMPLES]))
    for k in range(h[SAMPLES]):
        a, b = samples_at + SAMPLE * k, psamples_at + SAMPLE * k
        if xbox_mus[a:a + 8] != pc_mus[b:b + 8]: raise ValueError('.mus of the PC game: sample %d has another name' % k)
        out[a:a + SAMPLE] = pc_mus[b:b + SAMPLE]
    song = tables['songs'][0]
    struct.pack_into('<4H', out, song + 8, *struct.unpack_from('>4H', xbox_mus, song + 8))
    out[song + 0x18] = pc_mus[ptables['songs'][0] + 0x18]                      # drive letter of the source file's path
    samples, = struct.unpack_from('>I', xbox_mul, 8)
    for k in range(h[TRACKS]): struct.pack_into('<I', out, h[TRACK_AT] + TRACK * k + 0x10, (samples + 128) // 256 * 256)
    return bytes(out)
