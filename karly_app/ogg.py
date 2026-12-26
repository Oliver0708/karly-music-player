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


def opus_audio_packets(packets: list[bytes]) -> list[bytes]:
    return [p for p in packets if not (p.startswith(b"OpusHead") or p.startswith(b"OpusTags"))]
