#!/usr/bin/env python3
"""The network connection of the QuickCheck, both ends, read only (standard library): which adapter of this PC carries
the ssh connection to the device, which interface of the device, their connection speeds, and one verdict where the
copy is held up.

The device answers with its end (tru_recv.py --info: "ssh_link", from SSH_CONNECTION) and with the address the PC has
on that network ("client"); the adapter here is the one that holds this address - no name is resolved, nothing is
sent. Windows: GetAdaptersAddresses (iphlpapi, no PowerShell); Linux: /sys/class/net + "ip addr" (tru_recv.links).

  verdict(pc, device, stream_mb_s, copy_mb_s) -> dict(code, args): full, device_port, pc_port, both_ports, between,
  wlan, storage, slower, unknown (VERDICT_TEXTS = English; the window has its own texts Gui.Net.<code>)
"""
from __future__ import annotations

import os
import socket

import tru_recv

IF_ETHERNET, IF_WLAN = 6, 71                 # IANA ifType as GetAdaptersAddresses gives it
AF_INET, AF_INET6 = 2, 23                    # Windows values
FAST_MBIT = 1000                             # a connection of today: below it, that end holds the copy up
USABLE = 0.85                                # share of the connection speed a file stream reaches at best (100 Mbit/s:
                                             # 10.9 MB/s = 87 Mbit/s measured 21.12.2026)
FULL = 0.8                                   # from this share of the usable speed on the connection counts as used up
STORAGE = 0.6                                # the copy below this share of the bare stream: writing holds it up
VERDICT_TEXTS = {
    'full': 'the connection ({0}) is used up: only a faster one would help',
    'device_port': 'the device is connected with only {0} (this PC {1}): cable, switch or port on the device\'s side',
    'pc_port': 'this PC is connected with only {1} (the device {0}): cable, switch or port on this PC\'s side',
    'both_ports': 'both ends run at only {0} / {1}: cable, switch or router',
    'between': 'both ends {0} / {1}, yet measured only {2}: a switch, router or cable between them',
    'wlan': 'WLAN is part of the way ({0} / {1}), measured {2}: a network cable is usually faster',
    'game_drive': 'the network carries {0}, the drive of the game on the device writes only {1}: it holds the import up',
    'work_drive': 'the network carries {0}, the drive of the work folder on the device writes only {1}: it holds the '
                  'copy up',
    'storage': 'the network carries {0}, writing on the device only {1}: its storage holds the copy up',
    'slower': 'measured {2}, less than {0} / {1} allow: another transfer or a busy device',
    'unknown': 'connection speeds not readable, measured {2}',
}


def adapter_with(address: str, adapters: list[dict]) -> dict | None:
    """the adapter that holds this address, without its address list"""
    for adapter in adapters:
        if any(tru_recv.same_address(address, own) for own in adapter.get('addresses') or []):
            return {key: value for key, value in adapter.items() if key != 'addresses'}
    return None


def pc_link(client: str | None) -> dict:
    """the adapter of this PC for the connection the device sees coming from address client: name, kind (lan / wlan /
    other), speed (Mbit/s); {'error'} when it is not found (VPN, address translation) or not readable"""
    if not client:
        return dict(error='the device did not say which address the connection comes from')
    try:
        found = adapter_with(client, windows_adapters()) if os.name == 'nt' else tru_recv.link_with(client)
    except (OSError, AttributeError, ValueError) as exc:
        return dict(error='adapters not readable: %s' % exc)
    return found or dict(error='no adapter here holds the address the device sees (VPN, NAT?)')


def windows_adapters() -> list[dict]:
    """the adapters that are up: name (as in the network settings), description, kind, speed (Mbit/s), addresses"""
    import ctypes
    from ctypes import wintypes

    class SocketAddress(ctypes.Structure):
        """SOCKET_ADDRESS"""
        _fields_ = [('address', ctypes.c_void_p), ('length', ctypes.c_int)]

    class Unicast(ctypes.Structure):
        """the start of IP_ADAPTER_UNICAST_ADDRESS"""

    Unicast._fields_ = [('Length', wintypes.ULONG), ('Flags', wintypes.DWORD), ('Next', ctypes.POINTER(Unicast)),
                        ('Address', SocketAddress)]

    class Adapter(ctypes.Structure):
        """IP_ADAPTER_ADDRESSES up to the link speeds"""

    Adapter._fields_ = [
        ('Length', wintypes.ULONG), ('IfIndex', wintypes.DWORD), ('Next', ctypes.POINTER(Adapter)),
        ('AdapterName', ctypes.c_char_p), ('FirstUnicast', ctypes.POINTER(Unicast)), ('FirstAnycast', ctypes.c_void_p),
        ('FirstMulticast', ctypes.c_void_p), ('FirstDnsServer', ctypes.c_void_p), ('DnsSuffix', ctypes.c_wchar_p),
        ('Description', ctypes.c_wchar_p), ('FriendlyName', ctypes.c_wchar_p), ('PhysicalAddress', ctypes.c_ubyte * 8),
        ('PhysicalAddressLength', wintypes.DWORD), ('Flags', wintypes.DWORD), ('Mtu', wintypes.DWORD),
        ('IfType', wintypes.DWORD), ('OperStatus', ctypes.c_int), ('Ipv6IfIndex', wintypes.DWORD),
        ('ZoneIndices', wintypes.DWORD * 16), ('FirstPrefix', ctypes.c_void_p),
        ('TransmitLinkSpeed', ctypes.c_ulonglong), ('ReceiveLinkSpeed', ctypes.c_ulonglong)]

    get = ctypes.windll.iphlpapi.GetAdaptersAddresses
    get.argtypes = [wintypes.ULONG, wintypes.ULONG, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wintypes.ULONG)]
    get.restype = wintypes.ULONG
    size = wintypes.ULONG(32768)
    code = 111                                         # ERROR_BUFFER_OVERFLOW: size says what it needs
    for _attempt in range(3):
        buffer = ctypes.create_string_buffer(size.value)
        code = get(0, 0x0E, None, buffer, ctypes.byref(size))      # both families, no anycast / multicast / DNS
        if code != 111:
            break
    if code != 0:
        raise OSError('GetAdaptersAddresses: error %d' % code)
    out = []
    pointer = ctypes.cast(buffer, ctypes.POINTER(Adapter))
    while pointer:
        adapter = pointer.contents
        if adapter.OperStatus == 1:                    # IfOperStatusUp
            addresses = []
            entry = adapter.FirstUnicast
            while entry:
                raw = ctypes.string_at(entry.contents.Address.address, entry.contents.Address.length)
                addresses.append(sockaddr_text(raw))
                entry = entry.contents.Next
            out.append(dict(name=adapter.FriendlyName, description=adapter.Description,
                            kind={IF_ETHERNET: 'lan', IF_WLAN: 'wlan'}.get(adapter.IfType, 'other'),
                            speed=link_mbit(adapter.TransmitLinkSpeed), addresses=[a for a in addresses if a]))
        pointer = adapter.Next
    return out


def sockaddr_text(raw: bytes) -> str:
    """the address of a Windows sockaddr as text ('' for another family)"""
    family = int.from_bytes(raw[:2], 'little')
    if family == AF_INET:
        return socket.inet_ntop(socket.AF_INET, raw[4:8])
    if family == AF_INET6:
        return socket.inet_ntop(socket.AF_INET6, raw[8:24])
    return ''


def link_mbit(bits: int) -> int | None:
    """bit/s as Mbit/s, None when the driver does not know it (0 or all bits set)"""
    return round(bits / 1e6) if 0 < bits < 1 << 63 else None


def speed_text(mbit: float | None) -> str:
    """'1 Gbit/s' / '2.5 Gbit/s' / '100 Mbit/s' / '?'"""
    if not mbit:
        return '?'
    return '%g Gbit/s' % (mbit / 1000) if mbit >= 1000 else '%g Mbit/s' % mbit


def link_speed(link: dict) -> float | None:
    """Mbit/s of one end: the speed, for WLAN without one the receive rate of iw ('86.7 MBit/s ...')"""
    if link.get('speed'):
        return link['speed']
    rate = str((link.get('wlan') or {}).get('rx_bitrate') or '').split(' ', 1)[0]
    try:
        return float(rate)
    except ValueError:
        return None


def measured_text(mb_s: float | None) -> str:
    """'10.8 MB/s = 86 Mbit/s'"""
    return '%.1f MB/s = %.0f Mbit/s' % (mb_s, mb_s * 8) if mb_s else '?'


def slow_drive(drives: list[dict], stream_mb_s: float | None) -> dict | None:
    """the drive of the device that writes slower than the network delivers (the slowest one); None when none does.
    drives = tru_recv.drive_speeds: the work folder, then the game folder (the same drive counts as the game's)"""
    found = [(row['write_mb_s'], code) for row, code in zip(drives, ('work_drive', 'game_drive')) if row.get('write_mb_s')]
    if not found or not stream_mb_s or min(found)[0] >= stream_mb_s:
        return None
    speed, code = min(found)
    return dict(code=code, args=[measured_text(stream_mb_s), measured_text(speed)])


def verdict(pc: dict, device: dict, stream_mb_s: float | None, copy_mb_s: float | None,
            drives: list[dict] | None = None) -> dict:
    """where the copy is held up: dict(code, args) for VERDICT_TEXTS; args = device speed, PC speed, measured speed
    (storage, game_drive, work_drive: the bare stream and what the drive takes)"""
    slow = slow_drive(drives or [], stream_mb_s)
    if slow:
        return slow
    here, there = link_speed(pc), link_speed(device)
    args = [speed_text(there), speed_text(here), measured_text(stream_mb_s or copy_mb_s)]
    best = stream_mb_s or copy_mb_s
    if stream_mb_s and copy_mb_s and copy_mb_s < STORAGE * stream_mb_s:
        return dict(code='storage', args=[measured_text(stream_mb_s), measured_text(copy_mb_s)])
    if 'wlan' in (pc.get('kind'), device.get('kind')):
        return dict(code='wlan', args=args)
    if not here or not there or not best:
        return dict(code='unknown', args=args)
    limit = min(here, there)
    if best * 8 < FULL * USABLE * limit:
        slow_between = limit >= FAST_MBIT and best * 8 <= 100      # what a 100 Mbit/s piece of the way lets through
        return dict(code='between' if slow_between else 'slower', args=args)
    if limit >= FAST_MBIT:
        return dict(code='full', args=[speed_text(limit)] + args[1:])
    if here == there:
        return dict(code='both_ports', args=args)
    return dict(code='device_port' if there < here else 'pc_port', args=args)


def connection(info: dict, stream_mb_s: float | None, copy_mb_s: float | None, drives: list[dict] | None = None) -> dict:
    """the "network" part of a QuickCheck: both ends, the measured speeds and the verdict. info = tru_recv.info of the
    device (its ssh_link; an old receiver without it: unknown)"""
    ssh = info.get('ssh_link') or {}
    pc = pc_link(ssh.get('client'))
    device = ssh.get('link') or dict(error=ssh.get('error') or 'the device did not say its interface')
    return dict(pc=pc, device=device, stream_mb_s=stream_mb_s, copy_mb_s=copy_mb_s,
                verdict=verdict(pc, device, stream_mb_s, copy_mb_s, drives))


def end_text(link: dict) -> str:
    """one end: '"Ethernet" LAN 1 Gbit/s' / '"wlan0" WLAN 86.7 Mbit/s, -52 dBm, 5180 MHz' / 'not known (...)'"""
    if link.get('error'):
        return 'not known (%s)' % link['error']
    text = '"%s" %s %s' % (link.get('name'), (link.get('kind') or '?').upper(), speed_text(link_speed(link)))
    return ', '.join([text] + wlan_parts(link))


def wlan_parts(link: dict) -> list[str]:
    """signal and frequency of a WLAN end as iw gives them ('-52 dBm', '5180 MHz')"""
    wlan = link.get('wlan') or {}
    parts = [str(wlan['signal'])] if wlan.get('signal') else []
    return parts + (['%s MHz' % wlan['freq']] if wlan.get('freq') else [])


def connection_lines(network: dict) -> list[str]:
    """the two ends and the verdict for the QuickCheck text"""
    found = network['verdict']
    return ['  this PC:   %s' % end_text(network['pc']), '  device:    %s' % end_text(network['device']),
            '  held up:   %s' % VERDICT_TEXTS[found['code']].format(*found['args'])]
