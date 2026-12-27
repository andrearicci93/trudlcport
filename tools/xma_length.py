"""xma_length.py - how many samples a mono XMA1 sound of the Xbox decodes to, read from its frame headers without decoding it.

The size of a PC Wave section follows from it (pc_size), so the installer knows the section table of a DRM before ffmpeg runs.
Layout (ffmpeg libavcodec/wmaprodec.c, decode flags of the game's files): packets of 2048 bytes, 32 bits of head (4 number, 2,
15 bits left of the frame before, 11), then frames one behind the other across packets. Frame: 15 bits length, subframe sizes,
8 bits gain, optional 10-bit counts of samples cut at the start and at the end; its last bit: one more frame in this packet.
Checked on the 2 180 sounds of the DLC: 2 176 give the length ffmpeg decodes, the other 4 have another sound in the port.
Self-test: python -I tools/release/test_pc_layout.py
"""
import struct

PACKET, HEAD, LENGTH, FRAME, SHORTEST = 2048, 4, 15, 512, 128      # bytes, bytes, bits, samples, samples
TAIL = 128                                    # samples the decoder still gives after the last frame
PC_HEAD = 16 + 0x30 + 0x50                    # pre-header, FSB4 header, sample header of a PC Wave


def bits(data, at, count):
    """count (< 25) bits at bit position at, 0 behind the end"""
    word = int.from_bytes(data[at >> 3:(at >> 3) + 4].ljust(4, b'\0'), 'big')
    return word >> (32 - (at & 7) - count) & ((1 << count) - 1)


def cut(data, at):
    """samples the frame at bit position at drops at its start and end"""
    at += LENGTH + 1; done = 0                                 # one channel: its layout bit says nothing
    while done < FRAME - SHORTEST:
        split = bits(data, at, 1); at += 1
        if split: split += bits(data, at, 1); at += 1
        done += FRAME >> split
    at += 8; total = 0
    if not bits(data, at, 1): return 0
    at += 1
    for _ in range(2):
        given = bits(data, at, 1); at += 1
        if given: total += bits(data, at, 10); at += 10
    return total


def frames(data):
    """(the packets without their heads, bit positions of all frames in it)"""
    joined = b''.join(data[p + HEAD:p + PACKET] for p in range(0, len(data), PACKET)); room = 8 * (PACKET - HEAD); out = []
    for k in range(-(-len(data) // PACKET)):
        head, = struct.unpack_from('>I', data, k * PACKET); at = k * room + (head >> 11 & 0x7fff); stop = min((k + 1) * room, 8 * len(joined))
        while at < stop:
            size = bits(joined, at, LENGTH)
            if size in (0, 0x7fff): break
            out.append(at); at += size
            if at > stop or not bits(joined, at - 1, 1): break
    return joined, out


def samples(riff):
    """length of the sound in a RIFF file with XMA1 data; ValueError when there is none"""
    at = 12
    while riff[at:at + 4] != b'data':
        if at + 8 > len(riff): raise ValueError('no data chunk')
        size, = struct.unpack_from('<I', riff, at + 4); at += 8 + size + (size & 1)
    size, = struct.unpack_from('<I', riff, at + 4); joined, starts = frames(riff[at + 8:at + 8 + size])
    if not starts: raise ValueError('no XMA frames')
    return FRAME * len(starts) + TAIL - sum(cut(joined, p) for p in starts)


def pc_size(count):
    """bytes of the PC Wave section of so many samples: IMA blocks of 36 bytes for 64 samples, filled up to 32 bytes"""
    return PC_HEAD + (-(-count // 64) * 36 + 31) // 32 * 32
