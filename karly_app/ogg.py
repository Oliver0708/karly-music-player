"""Ogg 페이지를 조금씩 받아 Opus 패킷으로 꺼내는 해석기 (ffmpeg 출력을 흘려보내며 읽으려고 직접 씀)."""
from __future__ import annotations

import struct

_HDR = struct.Struct("<4sBBqIIIB")   # OggS, 버전, 종류, granule, serial, 순번, CRC, 조각 수


class OggPacketReader:
    def __init__(self) -> None:
        self._buf = bytearray()
        self._partial = bytearray()

    def feed(self, data: bytes) -> list[bytes]:
        """받은 바이트를 넣고, 완성된 패킷 목록을 돌려줌."""
        self._buf += data
        out: list[bytes] = []
        while True:
            if len(self._buf) < _HDR.size:
                break
            if self._buf[:4] != b"OggS":
                i = self._buf.find(b"OggS", 1)     # 동기 맞추기
                if i < 0:
                    del self._buf[:-3]
                    break
                del self._buf[:i]
                continue
            nseg = self._buf[26]
            head = _HDR.size + nseg
            if len(self._buf) < head:
                break
            lacing = self._buf[_HDR.size:head]
            body = head + sum(lacing)
            if len(self._buf) < body:
                break
            pos = head
            for lv in lacing:
                self._partial += self._buf[pos:pos + lv]
                pos += lv
                if lv < 255:                        # 255보다 작으면 패킷 끝
                    out.append(bytes(self._partial))
                    self._partial.clear()
            del self._buf[:body]
        return out


def _crc_table() -> list[int]:
    out = []
    for i in range(256):
        r = i << 24
        for _ in range(8):
            r = ((r << 1) ^ 0x04C11DB7) if r & 0x80000000 else r << 1
        out.append(r & 0xFFFFFFFF)
    return out


_CRC = _crc_table()


class OggOpusWriter:
    """Opus 패킷(48kHz 스테레오, 20ms) → ffmpeg가 읽는 Ogg. 한 페이지에 패킷 하나라 바로바로 풀림."""

    def __init__(self) -> None:
        self._seq = self._granule = 0

    def _page(self, packet: bytes, kind: int) -> bytes:
        lacing = bytes([255] * (len(packet) // 255) + [len(packet) % 255])
        page = bytearray(_HDR.pack(b"OggS", 0, kind, self._granule, 0x4B41524C, self._seq, 0, len(lacing)) + lacing + packet)
        crc = 0
        for b in page:
            crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC[(crc >> 24) ^ b]
        page[22:26] = struct.pack("<I", crc)
        self._seq += 1
        return bytes(page)

    def head(self) -> bytes:
        return (self._page(b"OpusHead" + struct.pack("<BBHIhB", 1, 2, 0, 48000, 0, 0), 2)
                + self._page(b"OpusTags" + struct.pack("<I", 5) + b"karly" + struct.pack("<I", 0), 0))

    def packet(self, opus: bytes) -> bytes:
        self._granule += 960
        return self._page(opus, 0)


def opus_audio_packets(packets: list[bytes]) -> list[bytes]:
    return [p for p in packets if not (p.startswith(b"OpusHead") or p.startswith(b"OpusTags"))]
