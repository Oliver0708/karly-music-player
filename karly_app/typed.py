"""이 PC에서 직접 붙여넣어 연 링크 가운데 유튜브와 사운드클라우드가 아닌 곳. 목록에서 다시 틀 때, 여기 있는 것만 엶.
다른 사람의 목록이나 같이 듣기로 온 모르는 링크는 열지 않으려고 따로 적어 둠."""
from __future__ import annotations

import json
import logging
import os
import threading

from . import paths

log = logging.getLogger("karly.typed")
KEEP = 1000
_lock = threading.Lock()
_links: dict[str, None] = {}
_from = None


def _load():
    """처음 한 번 읽음. 자리가 바뀌면(시험) 다시."""
    global _from
    path = paths.data_dir() / "typed.json"
    if _from != path:
        _from = path
        _links.clear()
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
            _links.update((x, None) for x in rows[-KEEP:] if isinstance(x, str))
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            pass
    return path


def has(link: str) -> bool:
    with _lock:
        _load()
        return link in _links


def add(*links: str) -> None:
    with _lock:
        path = _load()
        if not (new := [x for x in links if x and x not in _links]):
            return
        _links.update((x, None) for x in new)
        while len(_links) > KEEP:
            del _links[next(iter(_links))]
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(list(_links), ensure_ascii=True), encoding="utf-8")
            os.replace(tmp, path)
        except (OSError, ValueError) as e:
            log.info("typed links not saved: %s", type(e).__name__)
