"""앱의 중심: 대기열과 혼자 듣기, 칼리 연결, 다 같이 듣기, 채팅, 같이 듣는 사람, 상태 표시, 새 버전 안내.

화면(ui/)은 server.py를 거쳐 이 클래스의 메서드를 부르고, 바뀐 상태는 emit으로 받습니다.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import os
import random
import re
import secrets
import sys
import threading
import time
import webbrowser
from collections import Counter, deque
from pathlib import Path
from typing import Awaitable, Callable, Optional

import aiohttp

from . import APP_VERSION, agree, front, genres, media, native, news, paths, related, search, speaker, sponsor, taste, themes, updater, winapp
from .access import WHY, Access
from .along import DELAY_MAX, Along
from .cache import ImageCache, emoji_url
from .days import Days
from .gate import MANY_FAILS, SHARE_REASONS, GateLink, ShareRun, device_name, stop_text
from .login_page import RICK
from .library import KEEP_FAVS, PC_SONGS, PCLists, RemoteCopy, clean_song, same, track_of
from .carry import SITES as FALLBACK_SITES, Carry
from .charts import Charts
from .chime import Chimer
from .loudness import Loudness
from .lyrics import LyricStore, bent, by_hand, parse, song_key
from .media import Track
from .party import Party
from .sing import Sing
from .video import Video
from .player import LocalPlayer, late_ms
from .presence import Presence
from .names import NAME, fit
from .net import link_in, same_gate
from .playorder import REPEATS, PlayOrder
from .plays import Plays, song_id
from .cards import Cards
from .previews import Previewer, first_link
from .resume import Resume
from .rooms import Rooms
from .settings import Settings
from .showing import Showing
from .taste import Taste
from .moods import Moods, home_ok
from .themes import Themes
from .titles import guesses, joined, key, singer
from .timeline import Timeline, can_fine, speed_of
from .vault import Vault
from .wishes import Wishes
from .years import Years

try:
    from . import mp3
except ImportError:                 # MP3로 저장을 뺀 앱: 버튼이 안 보이고 나머지는 그대로
    mp3 = None

try:
    from . import tools
except ImportError:                 # 음악 도구를 뺀 앱: 메뉴가 안 보이고 나머지는 그대로
    tools = None

log = logging.getLogger("karly.core")
BG_FILE = "background.jpg"
MAX_UPLOAD = 100 * 1024 * 1024
CHAT_KEEP = 200
READY_AHEAD_MS = 40_000      # 겹치기 이만큼 전부터 다음 곡의 음원 주소를 미리 찾음(거절당해 다시 찾아도 늦지 않게 넉넉히)
RELATED_LEFT = 1             # 앞으로 나올 곡이 이만큼 남으면 연관 곡을 미리 찾음('다음'을 눌렀을 때 기다리지 않게)
RELATED_DELAY_S = 1.0        # 찾기 전에 이만큼 쉼(곡을 잇달아 넣는 중일 수 있어서)
TODAY_N, TODAY_GAP_S = 10, 60.0     # 오늘의 추천 곡 수, 다시 고를 수 있기까지
RELATED_GAP_S = 6.0          # 저절로 찾을 때는 앞의 물음에서 이만큼 띄움(유튜브에 잇달아 묻지 않게)
RELATED_BEHIND = 30          # 다 들은 연관 곡은 이만큼만 대기열에 남겨 둠
SKIPS_WAIT_S = 1.5           # 음원이 준비된 뒤 광고 구간 답을 더 기다리는 시간
CUTS_WAIT_S = 4.0            # 가사를 찾기 전에 음악 아닌 구간의 답을 기다리는 시간. 더 늦으면 가사부터 보이고 답이 오면 다시 맞춤
FIT_WAIT_S = 4                      # 곡이 나오고 이만큼 뒤에 가사 시간을 맞추기 시작: 소리가 먼저 나오게
SPONSOR_REST_S = 300         # 광고 구간 서비스가 안 되면 이만큼 묻지 않음(곡마다 늦어지지 않게)
LIB_WAIT_S, GENRE_WAIT_S = 10, 45     # 칼리에게 목록을 부탁하고 기다리는 시간. 장르는 칼리가 곡을 모으느라 오래 걸릴 수 있음
BACK_TEXT = "칼리가 이 곡을 이어서 틀고 있어요. 다시 송출하기를 누르면 지금 나오는 자리부터 내 PC에서 보내요."
BACK_WAIT_S, BACK_REST_S = 2.0, 60      # 잠깐 끊긴 뒤 저절로 되가져오기까지, 그리고 다시 저절로 하기까지(인터넷이 계속 나쁘면 되풀이하지 않게)
GENRE_FIRST_S, GENRE_GAP_S = 20, 6       # 들은 곡의 장르는 앱을 켜고 이만큼 뒤부터, 물을 때마다 이만큼 쉬며 찾음
GENRE_REST_S, GENRE_REST_MAX_S = 600, 6 * 3600        # 장르 서비스가 안 되면 쉬는 시간. 잇달아 안 되면 두 배씩
FIND_JOBS, FIND_KEEP, FIND_KEEP_S = 2, 20, 600        # 검색 화면: 한 번에 묻는 수, 방금 찾은 검색어를 기억하는 수와 시간
BULK_GAP_S = .5              # 여러 곡을 칼리의 목록에 담을 때 한 곡마다 쉬는 시간(칼리는 10초에 30번까지 받고, 한 목록은 20곡까지)
LIB_BULK = 200               # 한 번에 고르는 곡 수
GO_OUT = ("recent_remove", "top_remove", "genre_remove", "fav_remove", "pl_remove")      # 여러 곡 빼기. 앞의 셋은 이 PC에서 바로 끝남
LIB_SONGS = 500              # 한 번에 대기열에 넣는 곡 수
LIB_COVERS = 60              # 그 가운데 큰 커버를 미리 받는 곡. 나머지는 보일 때 작은 것을, 나올 때 큰 것을 받음
NEXT_WAIT_S = 0.6            # 대기열을 잇달아 바꾸는 동안에는 마지막 것만 알림
OPEN_FAILS = 3               # 잇달아 이만큼 못 열면 멈춤
AGAIN_MS = 30_000            # 끊긴 곡을 새 주소로 다시 연 뒤 이만큼은 더 나와야 또 다시 열어 봄(끝없이 되풀이하지 않게)
COVER_JOBS, COVER_ASK, COVER_WAIT = 3, 60, 200     # 목록 커버: 한 번에 받는 수, 화면이 한 번에 묻는 수, 기다리는 줄
COVER_REST_S = 600           # 커버가 없던 곡은 이만큼 다시 찾지 않음
LOOK_KEYS = ("bg_mode", "bg_color", "bg_blur", "sky", "sky_clock", "side_open", "aside_open", "ticker", "rooms_open", "room_order", "friends_star", "up_split", "up_look", "recent_view", "pick_cards",
             "accent", "now_shape", "motion", "title_size", "lyric_size", "app_icon", "chat_tip", "own_bar", "share_way", "menu", "tabs", "parts_off", "chat_side", "fine", "motion_off", "moods")    # 화면 모양만 바꾸는 설정
LOOK_CHOICES = {"now_shape": ("record", "square", "cover"), "up_look": ("cards", "list"), "recent_view": ("list", "covers"), "motion": ("off", "normal", "more"),
                "title_size": ("s", "m", "l", "xl"), "lyric_size": ("s", "m", "l", "xl"), "app_icon": ("violet", "pink", "bright"),
                "share_way": ("link", "room", "pick"), "chat_side": ("right", "left", "off"), "moods": (True, False),
                "sky": ("dawn", "haze", "noon", "late", "blue", "lights", "night", "midnight", "small", "before"), "sky_clock": (True, False)}      # sky: ui/sky.js의 이름들
MENUS = {"menu": ("now", "find", "pick", "queue", "mine", "library", "tools"), "tabs": ("fav", "pl", "recent", "today", "genre", "chart"), "parts_off": ("next", "today"),
         "pick_cards": ("fav", "pl", "pl_in", "today", "genre", "genre_in", "chart")}      # 옮기고 숨길 수 있는 것, 카드로 볼 수 있는 자리의 이름. ui/app.js의 MENUS와 같음
# 세밀하게(설정 fine)의 이름과 범위. 화면(ui/app.js의 FINE, FINE_PICK)과 같음. 처음 값과 다른 것만 적어서, 나중에 처음 값이 좋아지면 안 건드린 사람도 따라감
FINE = {"r": (0, 200, 100), "row": (40, 64, 48), "bw": (0, 2.5, 1), "glow": (0, 150, 100), "speed": (0.5, 2, 1), "spring": (0, 150, None), "turn": (4, 30, 9)}
FINE_PICK = {"vinyl": ("accent", "cover"), "groove": ("fine", "wide", "smooth"), "bars": ("round", "dots"), "nb": ("4", "5")}


def fine_ok(v: Any) -> dict:
    """아는 이름과 범위 안의 값만 남김. 하나가 이상하면 그 하나만 버림."""
    out = {}
    for k, x in (v.items() if isinstance(v, dict) else ()):
        if k in FINE and type(x) in (int, float) and FINE[k][0] <= x <= FINE[k][1] and x != FINE[k][2]:
            out[k] = round(x, 2)
        elif k in FINE_PICK and isinstance(x, str) and (x in FINE_PICK[k] or k == "vinyl" and re.fullmatch(r"#[0-9a-fA-F]{6}", x)):
            out[k] = x
    return out


TOOL_JOBS = {"add", "drop", "again", "place", "tags", "picked", "shape", "measure", "check", "run", "stop", "show", "queue", "hear", "hush", "dropped"}
EMOJI_RE = re.compile(r"<a?:(\w{2,32}):(\d{5,25})>")
EMOJIS = 500                                                # 서버 하나에서 받는 이모지 수(부스트한 서버가 많으면 이만큼)


def _same(a: tuple, b: tuple) -> bool:
    return a[0] is b[0] and a[1] is b[1]


class Core:
    def __init__(self, loop: Optional[asyncio.AbstractEventLoop] = None, presence: Optional[Presence] = None,
                 browser: Callable[[str], object] = webbrowser.open):
        self.loop = loop or asyncio.get_event_loop()
        self.settings = Settings()
        media.set_route(self.settings.get("yt_route"))
        self.vault = Vault()
        self.browser = browser
        self.subscribers: set[Callable[[dict], Awaitable[None]]] = set()
        self.images = ImageCache()
        self._covering: list[Track] = []                     # 큰 커버를 받는 중인 곡
        self._cover_wait: dict[str, tuple[str, str]] = {}    # 목록 커버를 기다리는 곡: 화면이 부르는 이름 → (그림 주소, 파일)
        self._cover_miss: dict[str, float] = {}              # 커버가 없던 곡 → 다시 찾아볼 시각
        self._cover_jobs: set[asyncio.Task] = set()
        self.previewer = Previewer()
        self.cards = Cards(self._known_ms)      # 채팅에 올린 곡 링크의 카드
        self.presence = presence or Presence()
        self._set_presence()
        self.player = LocalPlayer(self._on_local_end, self.settings.get("volume"), self._on_local_error,
                                  self._on_local_cross, lambda: self.loop.call_soon_threadsafe(self._player_changed), self._on_broken)
        self.player.keep_pitch = self.settings.get("keep_pitch")
        self.loudness = Loudness(lambda: self.loop.call_soon_threadsafe(self._player_changed))      # 소리 크기 맞추기
        self.loudness.on, self.player.level = bool(self.settings.get("even")), self.loudness.db
        speaker.choose(self.settings.get("output"))
        speaker.on_move = lambda: self.emit("outputs", {})
        self.gate = GateLink(lambda: self.settings.get("gate_url"), lambda: self.settings.get("pin"),
                             self.vault.get, self._on_gate_event, lambda: (self.settings.get("front"), self.settings.get("front_pin")))
        self.order = PlayOrder(self.settings)      # 대기열, 반복, 섞기
        self._started = 0.0                        # 지금 곡을 틀기 시작한 시각
        self._done = -1.0                          # 대기열을 끝까지 다 들었을 때 그 마지막 곡의 _started
        self._readying: Optional[Track] = None     # 겹치려고 미리 주소를 찾는 중인 다음 곡
        self._early: Optional[Track] = None        # 앞 곡이 시작되자마자 주소를 찾아 둔 연관 곡
        self._not_ready: Optional[Track] = None    # 미리 찾지 못한 곡(겹치지 않고 보통대로 넘어감)
        self._bulk = False                         # 여러 곡을 목록에 담거나 빼는 중
        self._gone: Optional[tuple] = None         # 목록에서 마지막에 뺀 것: (번호, 되돌리는 일)
        self._gone_no = 0
        self._favs: list[dict] = []                # 하트를 누르고 칼리의 대답을 기다리는 곡
        self.recent = related.Recent()             # 내가 들은 링크 곡(연관 재생이 최근 곡을 빼려고)
        self.plays = Plays(self.recent.rows)       # 들은 횟수와 장르
        self.taste = Taste()                       # 배운 취향(연관 재생과 오늘의 추천이 고르는 차례)
        if self.settings.get("learn"):
            who = self.plays._who()
            self.taste.seed((who[i], self.plays._list(r, who[i]), r["n"]) for i, r in sorted(self.plays.rows.items(), key=lambda x: -x[1]["n"])[:50] if r["n"])
        self._picked: Optional[Track] = None       # 내가 직접 눌러서 튼 곡. 이 곡을 바꾸는 것은 싫어서 넘긴 것으로 안 셈
        self._today_job: Optional[asyncio.Task] = None
        self._today_at = 0.0                       # 오늘의 추천을 다시 고른 때(1분에 한 번)
        self.days = Days(Years())                  # 날마다 들은 시간과 곡(내 기록)
        self._ear = (0.0, 0)                       # 들은 시간을 마지막으로 셈한 때와 그때 곡의 자리
        self._genre_task: Optional[asyncio.Task] = None
        self._dropped: Optional[tuple] = None     # 대기열에서 방금 뺀 여러 곡(되돌리기 한 번)
        self._not_now: Optional[Track] = None    # 그 가운데 취향으로도 배운 연관 곡(되돌리면 배운 것도 취소)
        self._genre_more = asyncio.Event()         # 장르를 물어볼 곡이 새로 생김
        self._rel_task: Optional[asyncio.Task] = None
        self._rel_more: Optional[asyncio.Task] = None
        self._rel_tried: tuple = (None, None)      # (지금 곡, 대기열의 끝 곡): 이때는 연관 곡을 이미 찾아봄
        self._rel_now = asyncio.Event()            # 찾기 전의 쉬는 시간을 끝냄
        self._rel_asking, self._rel_asked = False, -1e9
        self._sponsor_rest = 0.0
        self._open_fails = 0
        self._again_ms: Optional[int] = None       # 지금 곡을 새 주소로 다시 열어 본 자리
        self._find_no = 0                          # 검색 화면이 마지막에 물은 것의 번호
        self._finding = asyncio.Semaphore(FIND_JOBS)
        self._found: dict[str, tuple[float, list[dict]]] = {}      # 방금 찾은 검색어 → 찾은 때와 곡
        self.lyric_store = LyricStore()
        self.themes = Themes(fine_ok)
        self.moods = Moods()
        self._opened: Optional[tuple] = None       # 받아서 미리 보는 테마 파일 하나
        self._worn: Optional[tuple] = None         # 테마를 쓰기 전의 화면(되돌리기 한 번)
        self.charts = Charts()
        self._charting = asyncio.Lock()            # 차트에 한 번에 하나씩만 물음
        self.lyrics: dict = {"track_id": None, "state": "off", "lines": [], "offset_ms": 0, "plain": [], "instrumental": False, "picked": False, "bent": False, "fit": ""}
        self._lyric_track: Optional[Track] = None
        self._lyric_rows: tuple = ("", {})         # 직접 찾기에서 마지막으로 찾은 것
        self._fitting: Optional[asyncio.Future] = None      # 소리를 견줘 가사 시간을 맞추는 일
        self._fit_stop = threading.Event()
        self._lyric_cut = 0                        # 지금 가사를 영상 시간으로 옮길 때 끼운 길이
        self._cut_jobs: dict[str, asyncio.Future] = {}       # 음악 아닌 구간을 묻는 중인 곡
        self._mp3_stop: Optional[threading.Event] = None     # MP3로 저장하는 중이면 그만두라는 신호
        self.tools = tools.Tools(self) if tools else None    # 내 파일을 손보는 도구
        self.pc_lists = PCLists()
        self.remote = RemoteCopy()                 # 칼리와 같이 쓰는 목록(마지막으로 받은 것)
        self.lib_state = "login"                   # ok | loading | offline | login | old(칼리 쪽이 옛 버전)
        self._asks: dict[int, asyncio.Future] = {}
        self._ask_no = 0
        self.conn: dict = {"state": "off"}
        self.me: dict = {}
        self.guilds: list[dict] = []
        self.features: list[str] = []
        self.update: dict = {"available": False, "required": False, "latest": None, "download": None}
        self.updater = updater.Updater(self.update, self.settings.get, lambda: self.emit("update", self.update),
                                       lambda text: self.emit("toast", {"text": text}), self._sharing,
                                       lambda: self.emit("confirm_update", {}), lambda: self._mp3_stop is not None or bool(self.tools and self.tools.busy), self._close_for_update)
        self.along = Along(self)                  # 다 같이 듣는 동안 내 PC에서도 듣기
        self.together: Optional[dict] = None      # {"guild_id", "run": ShareRun, "phase", ...} 다 같이 듣는 중
        self.share_state: dict = {}
        self._told_next: dict = {"songs": []}     # 디스코드 대기열에 보이라고 칼리에게 알려 둔 다음 곡
        self._next_job: Optional[asyncio.Task] = None
        self._back_at = -1e9                      # 마지막으로 저절로 되가져온 때
        self.share_checks: dict[str, dict] = {}
        self.chat = {"guild_id": None, "joined": False, "messages": deque(maxlen=CHAT_KEEP), "muted_until": None,
                     "listeners": [], "emojis": [], "notice": ""}
        self.hidden: set[int] = set()            # 내가 신고해서 가린 메시지
        self.busy = ""
        self.preparing = ""             # 음원을 준비 중인 곡 id (재생 버튼을 또 눌러도 다시 시작하지 않게)
        self._tick: Optional[asyncio.Task] = None
        self.rooms = Rooms(self)        # 서버별 채팅방
        self.sing = Sing(self)          # 노래방(혼자 부르기)
        self.full = None                # 창의 전체 화면(main.py가 넣음)
        self.video = Video(self)        # 유튜브 영상 보기(혼자, 같이)
        self.wishes = Wishes(self)      # 그 방에서 주고받는 신청곡
        self.party = Party(self)        # 고른 사람하고만 같이 듣기
        self.chimer = Chimer(self)     # 채팅 알림 소리
        self.resume = Resume(self)     # 껐다 켜도 대기열과 듣던 자리가 그대로
        self.carry = Carry(self)       # 넘기거나 끈 뒤 칼리가 남은 대기열까지 이어서 틀기
        self._look_job: Optional[asyncio.Task] = None
        self._look_at, self._looks = 0.0, 0                    # 안 닿는 칼리의 주소를 안내소에 물어볼 때와 물어본 횟수(_look_again)
        self.showing = Showing(self)    # 지금 듣는 곡을 친구에게 보여 주기
        self.window_ops: dict[str, Callable[[], None]] = {}   # 앱 창: close, hide, icon (main.py가 채움)
        self.bar: Optional[bool] = None                       # 맨 위 줄: 앱이 그림(True), 원래 제목 줄(False), 이 컴퓨터에는 없음(None). frame.py
        self.mini_on = False                                  # 작업표시줄의 작은 플레이어가 있는지(설정에 크기 고르기가 보임)
        self.beside_on: Optional[dict] = None                 # 디스코드 옆에 붙이기(beside.py): 이 컴퓨터에서 되면 {"on": 붙어 있음, "narrow": 떨어졌지만 아직 좁은 창}
        self.stay = ""                                        # 창만 닫으면 남는 곳: tray(윈도우), dock(Mac). 비면 X는 늘 끝내기
        self.autostart = None                                 # 디스코드 감시(autostart.py). 앱 창이 있을 때만 main.py가 채움
        self.first = None                                     # 처음 켤 때의 물음(agree.First). main.py가 채움
        self.window_up = False                                # 앱 창이 떴는지(감시는 그다음에만 넣음)
        self.access = Access(self)                            # 쓸 수 있는 사람인지. 확인되기 전에는 화면의 부탁을 받지 않음(server.py)

    # ---------------------------------------------------------------- 시작과 끝
    async def start(self) -> None:
        self.access.on = True
        self.resume.load()
        self.gate.start()
        self.loop.run_in_executor(None, can_fine)            # 배속을 처음 바꿀 때 기다리지 않게 미리 알아 둠
        self._tick = asyncio.create_task(self._ticker())
        self._genre_task = asyncio.create_task(self._find_genres())
        self.updater.start()

    async def shutdown(self) -> None:
        """앱을 닫을 때: 다 같이 듣는 중이면 칼리에게 넘기고(handoff) 끔."""
        await self.resume.close()
        self.stop_mp3()
        self._fit_stop.set()
        if self.tools:
            await self.tools.close()
        self.loudness.close()
        self.days.close()
        await self.sing.shutdown()
        await self.party.shutdown()
        if self.together and self.together.get("run") and self.together["run"].phase in ("live", "paused"):
            await self._hand(self.together["run"])
            await asyncio.sleep(0.3)
        if not await asyncio.to_thread(self.player.quit):
            logging.getLogger("karly").warning("스피커가 제때 닫히지 않았어요")
        self.presence.shutdown()
        for task in (self._tick, self._genre_task, self._next_job, self._rel_task, self._rel_more, self._look_job, *self._cover_jobs):
            if task:
                task.cancel()
        await self.gate.stop()
        await self.updater.stop()

    # ---------------------------------------------------------------- 화면으로 알리기
    def emit(self, kind: str, data: Optional[dict] = None) -> None:
        msg = {"kind": kind, "data": data if data is not None else {}}

        def go():
            for fn in list(self.subscribers):
                asyncio.ensure_future(fn(msg))
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            go()
        else:
            self.loop.call_soon_threadsafe(go)

    def snapshot(self) -> dict:
        return {
            "first": self.first.public() if self.first else None,
            "app": {"name": NAME, "wipe": "folder" if winapp.remover() else "trash" if agree.can_trash() else "", "version": APP_VERSION, "news": news.current(), "mp3": mp3 is not None, "tools": tools is not None, "autostart": self._autostart_public(), "bar": self.bar, "outputs": speaker.system is not None, "stay": self.stay, "mini": self.mini_on, "beside": self.beside_on, "paste": native.WIN or native.MAC},
            "access": self.access.public(), "conn": self.conn, "me": self.me, "guilds": self.guilds, "features": self.features,
            **self._queue_public(),
            "player": self._player_state(), "together": self._together_public(), "share": self.share_state,
            "lyrics": self.lyrics, "library": self.library_public(), "taste": self.taste.public(), "themes": self.themes.public(), "moods": self.moods.public(),
            "chat": self._chat_public(), "update": self.update, "rooms": self.rooms.public(), "party": self.party.public(), "video": self.video.public(), "sing": self.sing.public(),
            "rest": self.carry.public(), "presence": self.presence.status, "settings": self.public_settings(), "busy": self.busy,
            "tools": self.tools.public() if self.tools else None, "token_store": self.vault.where, "today_ms": self.days.today_ms(),
        }

    def public_settings(self) -> dict:
        s = dict(self.settings.values)
        s["logged_in"] = bool(self.vault.get())
        now = themes.look_of(s)
        s["theme"] = "start" if now == themes.START else next((r["id"] for r in self.themes.rows if r["look"] == now), "")      # 지금 화면과 같은 테마
        return s

    def _together_public(self) -> Optional[dict]:
        if not self.together:
            return None
        t = {k: v for k, v in self.together.items() if k != "run"}
        t["carry"] = self.carry.count()              # 넘기면 칼리가 이어서 틀 곡 수(접속구가 할 줄 알 때만)
        run = self.together.get("run")
        if run:
            t.update(phase=run.phase, played_ms=run.now_ms, moving=run.now_moving, bitrate_k=run.bitrate_k, queue_pos=run.queue_pos,
                     reason=run.reason, track_id=run.track.id)
        return t

    def _chat_public(self) -> dict:
        c = dict(self.chat)
        c["messages"] = [m for m in self.chat["messages"] if m.get("id") not in self.hidden]
        c["listeners"] = [self._decorate_person(p) for p in self.chat["listeners"]]
        c["emojis"] = [{**e, **self.images.emoji_names(e)}
                       for e in self.chat["emojis"] if str(e.get("id", "")).isdigit()]
        return c

    async def _ticker(self) -> None:
        """재생 위치를 1초마다 화면에 알리고 상태 표시를 맞춤."""
        last_presence = None
        while True:
            await asyncio.sleep(1.0)
            self.access.tick()
            self._look_again()
            self.player.meter = self.settings.get("motion") != "off" and "ring" not in str(self.settings.get("motion_off")) and "groove" not in self.settings.get("fine")
            loud = {"loud": self.player.loud} if self.player.meter and self.now_player is self.player and not self.video.on else {}
            self.emit("tick", {"player": {**self._player_state(), **loud}, "together": self._together_public(),
                               "presence": self.presence.status, "today_ms": self.days.today_ms()})
            self._plan_fade()
            if self.together:
                self.along.look()
            self._look_loudness()
            self._count_plays()
            self.showing.tick()
            self.resume.tick()
            cur, player = self.now_track, self.now_player
            run = self.together.get("run") if self.together else None
            open_song = cur and cur.kind == "web" and cur.page_url and not self.party.role and not self.video.on      # showing.py와 같은 규칙: 내 PC 파일과 고른 사람끼리 듣는 곡은 밖에 안 보임
            if open_song and (player.playing or run):
                paused = (run.phase == "paused") if run else player.paused
                pos = run.played_ms if run else player.position_ms
                key = (cur.id, paused, bool(run), pos // 15000, player.speed)
                if key != last_presence:
                    v = player.speed                   # 디스코드는 실제 시간으로 셈
                    self.presence.show(cur.title, cur.artist, int(pos / v), int(cur.duration_ms / v), bool(run), paused)
                    last_presence = key
            elif last_presence is not None:
                self.presence.clear()
                last_presence = None

    # ---------------------------------------------------------------- 대기열과 혼자 듣기
    @property
    def queue(self) -> list[Track]:
        return self.order.queue

    @queue.setter
    def queue(self, tracks: list[Track]) -> None:
        self.order.queue = tracks

    @property
    def index(self) -> int:
        return self.order.index

    @index.setter
    def index(self, i: int) -> None:
        self.order.index = i

    @property
    def current(self) -> Optional[Track]:
        return self.order.current

    @property
    def now_track(self) -> Optional[Track]:
        """지금 들리는 곡. 다른 사람이 만든 같이 듣기를 듣는 동안에는 그 곡(내 대기열은 그대로 쉬고 있음). 영상을 보는 중이면 그 영상."""
        if self.video.on:
            return self.video.track
        if self.sing.on:
            return self.sing.song
        return self.party.song if self.party.guest else self.current

    @property
    def now_player(self) -> LocalPlayer:
        return self.party.out if self.party.guest else self.sing.out if self.sing.on else self.player

    def _guest_only(self) -> bool:
        """다른 사람의 같이 듣기를 듣는 동안에는 내 곡을 틀거나 넘길 수 없음."""
        if self.party.guest:
            self.emit("toast", {"text": f"{self.party.host.get('name') or '만든 사람'}님이 튼 {'영상을 같이 보는' if self.video.on else '곡을 같이 듣는'} 중이에요. 나가면 내 곡을 틀 수 있어요."})
        return self.party.guest

    def _queue_public(self) -> dict:
        return {"queue": [t.public() for t in self.queue], "index": self.index, "next": self.order.upcoming(), "order": self.order.key(),
                "repeat": self.order.repeat, "shuffle": self.order.shuffle}

    def _queue_changed(self) -> None:
        self.emit("queue", self._queue_public())
        self.party.queue_moved()
        self.resume.changed()
        self._plan_fade()
        self._plan_related()
        self._tell_next()

    # ---- 디스코드의 '대기열' 버튼에 앱의 다음 곡도 나오게, 공유하는 동안만 칼리에게 알림
    def _next_songs(self) -> dict:
        run = self.together.get("run") if self.together else None
        if not run or run.cut_off:                          # 공유 중이 아니거나, 끊겨서 이어지지 않음
            return {"songs": []}
        up, repeat = self.order.upcoming(), self.order.repeat
        songs = self.carry.rows(up)
        return {"songs": songs, "total": len(up) if repeat == "off" else len(self.queue),
                "repeat": repeat, "guild_id": self.together["guild_id"]} if songs else {"songs": []}

    def _tell_next(self) -> None:
        if "queue_list" in self.features and (self._next_job is None or self._next_job.done()):
            self._next_job = asyncio.ensure_future(self._send_next())

    async def _send_next(self) -> None:
        while True:
            await asyncio.sleep(NEXT_WAIT_S)
            new = self._next_songs()
            if new == self._told_next or not await self.gate.send({"type": "queue_next", **new}):
                return
            self._told_next = new                 # 보내는 사이 또 바뀌었을 수 있어서 한 번 더 봄

    def set_mode(self, repeat: Optional[str] = None, shuffle: Optional[bool] = None) -> dict:
        """반복(off, all, one)과 섞기. 지금 나오는 곡은 건드리지 않고 다음 곡부터 바뀜."""
        if repeat is not None:
            if repeat not in REPEATS:
                return {"ok": False, "message": "반복은 끔, 전체, 한 곡 가운데 하나예요."}
            self.settings.update({"repeat": repeat})
        if shuffle is not None:
            self.order.set_shuffle(bool(shuffle))
        self._queue_changed()
        return {"ok": True}

    async def add_files(self, files: list[str], play: bool = False) -> int:
        tracks = []
        for f in files:
            if os.path.isfile(f):
                tracks.append(await asyncio.to_thread(media.probe_file, f))
        return await self._add(tracks, play)

    async def add_web(self, query: str, play: bool = False) -> dict:
        query = (query or "").strip()
        if not query:
            return {"ok": False, "message": "링크나 검색어를 넣어 주세요."}
        many = search.links_in(query)
        if many:
            return await self._add_links(many, play)
        self._busy("곡을 찾는 중…")
        try:
            t = await asyncio.to_thread(media.from_web, query)
        except ImportError:
            return {"ok": False, "message": "yt-dlp가 없어서 링크로 못 찾아요."}
        except ValueError as e:                     # 스포티파이 앨범 링크처럼 까닭을 아는 것
            return {"ok": False, "message": str(e)[:200] or "곡을 찾지 못했어요."}
        except Exception as e:
            return {"ok": False, "message": f"곡을 찾지 못했어요 ({type(e).__name__})"}
        finally:
            self._busy("")
        await self._add([t], play)
        return {"ok": True, "track": t.public()}

    async def find_songs(self, q: str) -> dict:
        """검색 화면: 찾은 곡을 보여 주기만 함. 잇달아 물으면 마지막 것만 찾음(유튜브에 헛되이 묻지 않게)."""
        q = " ".join(joined(str(q or "")).split())[:200]
        if not q:
            return {"ok": False, "message": "곡 이름이나 가수를 적어 주세요."}
        self._find_no += 1
        no, name = self._find_no, q.casefold()
        kept = self._found.get(name)
        if kept and time.monotonic() - kept[0] < FIND_KEEP_S:
            return {"ok": True, "songs": kept[1]}
        async with self._finding:
            if no != self._find_no:
                return {"ok": False, "old": True}
            try:
                songs = await asyncio.to_thread(search.find_many, q)
            except ImportError:
                return {"ok": False, "message": "yt-dlp가 없어서 찾지 못해요."}
            except Exception as e:
                log.info("search failed: %s", type(e).__name__)
                return {"ok": False, "message": "유튜브가 지금 대답하지 않아요. 인터넷을 확인하고 잠시 뒤 다시 찾아 주세요."}
        if songs:
            self._found.pop(name, None)
            self._found[name] = (time.monotonic(), songs)
            while len(self._found) > FIND_KEEP:
                del self._found[next(iter(self._found))]
        return {"ok": True, "songs": songs}

    async def chart(self, cc: str = "kr", again: bool = False) -> dict:
        """인기차트 탭: 그 나라의 목록(charts.py). again: 다시 받기를 누름."""
        async with self._charting:
            return await asyncio.to_thread(self.charts.get, str(cc), again is True)

    async def chart_song(self, id: str) -> dict:
        """차트에서 고른 한 곡을 유튜브에서 찾음."""
        async with self._charting:
            try:
                song = await asyncio.to_thread(self.charts.look, str(id))
            except Exception as e:
                log.info("chart song failed: %s", type(e).__name__)
                return {"ok": False, "message": "유튜브가 지금 대답하지 않아요. 잠시 뒤 다시 눌러 주세요."}
        return {"ok": True, "song": song} if song else {"ok": False, "message": "유튜브에서 이 곡을 찾지 못했어요."}

    async def _add_links(self, links: list[str], play: bool) -> dict:
        """여러 링크를 붙여넣은 순서대로 하나씩 넣음. 못 여는 링크는 건너뜀."""
        first, n = None, 0
        for i, url in enumerate(links):
            self._busy(f"곡을 찾는 중… ({i + 1}/{len(links)})")
            try:
                t = await asyncio.to_thread(media.from_web, url)
            except Exception as e:
                log.info("link skipped: %s", type(e).__name__)
                continue
            finally:
                self._busy("")
            await self._add([t], play and first is None)
            first, n = first or t, n + 1
        if not first:
            return {"ok": False, "message": "링크를 하나도 열지 못했어요."}
        return {"ok": True, "track": first.public(), "added": n, "failed": len(links) - n}

    def _busy(self, text: str) -> None:
        self.busy = text
        self.emit("busy", {"text": text})

    async def _add(self, tracks: list[Track], play: bool, first: bool = False) -> int:
        """play: 바로 틀기. first: 지금 곡 바로 다음에."""
        if not tracks:
            return 0
        self._drop_related()                                # 직접 넣은 곡이 먼저. 대기열이 끝나 가면 다시 골라 붙임
        idle = self.index < 0 and not self.video.on         # 영상을 보는 중이면 넣어만 둠
        at = self.order.add(tracks, tracks[0] if play else None)
        if first and self.index >= 0:
            self.order.next_many([t.id for t in tracks])
        self._queue_changed()
        asyncio.ensure_future(self._load_covers(tracks[:LIB_COVERS]))
        if (play or idle) and self.party.guest:             # 넣어만 둠
            if play:
                self._guest_only()
        elif play or idle:
            await self.play_index(at)
        return len(tracks)

    async def add_wished(self, tracks: list[Track]) -> None:
        """친구가 신청한 곡: 지금 곡 바로 다음에, 앞서 받은 신청곡이 이어져 있으면 그 뒤에. 틀던 곡이 다 끝나 있으면 바로 틂."""
        quiet = self.index < 0 or not self.player.playing and not self.preparing and self._done == self._started
        ahead = []
        for t in self.queue[self.index + 1:]:
            if not t.by:
                break
            ahead.append(t.id)
        self.order.add(tracks)
        self.order.next_many(ahead + [t.id for t in tracks])
        self._queue_changed()
        asyncio.ensure_future(self._load_covers(tracks[:LIB_COVERS]))
        if quiet and not self.video.on and not self.together:
            await self.play_index(self.order.find(tracks[0]))

    def _known_ms(self, url: str) -> int:
        """이 앱이 이미 아는 곡의 길이. 모르면 0."""
        vid = media.video_id(url)
        near = lambda u: bool(u) and (media.video_id(u) == vid if vid else u == url)
        return next((t.duration_ms for t in self.queue if t.duration_ms and near(t.page_url)), 0) \
            or next((int(r.get("duration_ms") or 0) for r in reversed(self.recent.rows) if near(r.get("url"))), 0)

    async def _load_covers(self, tracks: list[Track]) -> None:
        """앨범 커버는 재생을 막지 않게 뒤에서 받음. 못 받으면 지금처럼 색으로 그림."""
        self._covering += tracks
        for t in tracks:
            try:
                await self._load_cover(t)
            except Exception as e:
                log.info("cover failed: %s", type(e).__name__)
            finally:
                self._covering = [x for x in self._covering if x is not t]

    async def _load_cover(self, t: Track) -> None:
        if t.kind == "web":
            name = None
            for url in media.cover_urls(t.thumb):           # 유튜브는 위아래 검은 띠가 없는 그림부터
                name = await self.images.fetch(url)
                if name:
                    t.thumb = url                           # 칼리 음악 패널에도 같은 그림이 감
                    break
        else:
            name = await asyncio.to_thread(self.images.save_file_cover, t.src, media.extract_cover)
        if name and self.images.path_of(name):
            t.cover = name
            self._queue_changed()

    def covers(self, songs: list) -> dict:
        """목록에서 지금 보이는 줄의 작은 커버. 받아 둔 것은 바로 알려 주고, 없는 것은 뒤에서 몇 개씩 받아 'covers'로 알림."""
        names: dict[str, Optional[str]] = {}
        for s in list(songs or [])[:COVER_ASK]:
            chart = str(s.get("chart") or "") if isinstance(s, dict) else ""      # 인기차트의 줄: 아직 곡 주소가 없고 애플의 그림만 있음
            song = {} if chart else clean_song(s)
            key = str(s.get("key") or "") if song is not None else ""
            if not key:
                continue
            page = song.get("url", "")
            thumb = s.get("thumb") or next((t.thumb for t in self.queue if page and t.page_url == page), "")
            url = self.images.small_url(page, self.charts.cover(chart) if chart else thumb)
            ready = self.images.small_ready(url)
            if ready or not (url or song.get("path")) or self._cover_miss.get(key, 0) > time.monotonic():
                names[key] = ready
                continue
            self._cover_wait.pop(key, None)
            self._cover_wait[key] = (url, song.get("path", ""))
        while len(self._cover_wait) > COVER_WAIT:
            old = next(iter(self._cover_wait))              # 이미 지나간 줄. 다시 보이면 또 물어보게 알림
            self._cover_wait.pop(old)
            self.emit("covers", {old: None})
        for _ in range(min(COVER_JOBS - len(self._cover_jobs), len(self._cover_wait))):
            job = asyncio.ensure_future(self._get_covers())
            self._cover_jobs.add(job)
            job.add_done_callback(self._cover_jobs.discard)
        return {"ok": True, "names": names}

    async def _get_covers(self) -> None:
        async with aiohttp.ClientSession() as http:
            while self._cover_wait:
                key, (url, path) = self._cover_wait.popitem()       # 나중에 물은 것이 지금 보이는 것
                name = await self.images.small(url, path, http)
                if name is None:
                    self._cover_miss[key] = time.monotonic() + COVER_REST_S
                self.emit("covers", {key: name})

    async def cache_info(self) -> dict:
        return {"ok": True, "bytes": await asyncio.to_thread(self.images.used)}

    async def clear_cache(self) -> dict:
        """설정의 '캐시 초기화'. 듣는 중에 눌러도 소리와 지금 보이는 커버는 그대로."""
        if self._mp3_stop:
            return {"ok": False, "message": "MP3로 저장하는 중이에요. 끝난 뒤에 눌러 주세요."}
        cur = self.now_track
        self._cover_wait.clear()
        self._cover_miss.clear()
        await asyncio.to_thread(self.images.clear, cur.cover if cur else "")
        self.video.picks.clear()                            # 곡마다 골라 둔 영상
        for t in self.queue:
            if t.cover and not self.images.path_of(t.cover):
                t.cover = ""                                # 목록에는 작은 커버가 다시 오고, 큰 커버는 곡이 나올 때 다시 받음
        self.emit("covers_reset", {})
        self._queue_changed()
        asyncio.ensure_future(self._cache_people([self.me, *({"avatar": g.get("icon")} for g in self.guilds), *self.chat["listeners"], *self.chat["messages"]]))
        if self.chat["emojis"]:
            asyncio.ensure_future(self._cache_emojis(self.chat["emojis"]))
        self.rooms.draw_again()
        return await self.cache_info()

    async def play_index(self, i: int, start_ms: int = 0) -> None:
        """사람이 고른 곡 틀기."""
        if self._guest_only():
            return
        self._open_fails = 0
        if 0 <= i < len(self.queue):
            i = self.order.pick(i)
            self._picked = self.queue[i]
            await self._go(i, start_ms)

    async def _go(self, i: int, start_ms: int = 0, back: bool = False, follows: bool = False) -> None:
        """follows: 앞 곡이 저절로 끝나서 이어지는 곡(공유 중이면 소리가 커지며 시작함)."""
        if self.access.shut:
            return
        self.sing.leave()
        self.order.go(i, back)
        self._queue_changed()
        if self.together:
            await self._share_current(start_ms, follows)
            return
        await self._play_local(self.current, start_ms)

    async def _play_local(self, t: Track, start_ms: int = 0, again: bool = False) -> None:
        """again: 못 열었거나 끊긴 곡을 새 주소로 다시 여는 것."""
        self._again_ms = start_ms if again else None
        if self.party.guest or self.access.shut:
            return
        self.video.leave(tell=False)                         # 음악을 틀면 영상은 끝(같이 보던 사람에게는 곡이 새로 감)
        self.order.heard(t)
        self._started = time.monotonic()
        self._not_ready = None
        self._prep_gen = gen = getattr(self, "_prep_gen", 0) + 1       # 준비하는 사이 다른 곡을 누르면 앞의 것은 버림
        if t.kind == "web":
            self.player.stop()
            self.preparing = t.id
            self.party.warm(t)
            self._busy("음원을 준비하는 중…")
            self.emit("player", self._player_state())
            unopened = not t.found_at                       # 목록에서 온 곡: 지워진 영상일 수 있음
            try:
                await self._make_ready(t, self._say_wait)
            except Exception as e:
                logging.getLogger("karly").warning("음원 주소를 찾지 못함: %s %s", type(e).__name__, media.clean_error(e))
                if gen == self._prep_gen and self.current is t:
                    self._could_not_open(t, media.why(e), start_ms, unopened or getattr(e, "tried", False))
                return
            finally:
                if gen == self._prep_gen:
                    self.preparing = ""
                    self._busy("")
                    self.emit("player", self._player_state())
            if gen != self._prep_gen or self.together or self.party.guest or self.current is not t:
                return
        self.player.play(t, start_ms)
        self.emit("player", self._player_state())
        self._song_started(t, start_ms)

    def _on_broken(self, t: Track, pos_ms: int, e: media.AudioError, gen: int, held: bool) -> None:      # 재생 스레드에서 불림
        def go():
            if held:                                        # 미리 풀던 다음 곡: 차례가 되면 새 주소로
                media.forget_address(t)
                self._plan_fade()
            elif gen == self.player.gen and self.together:
                self.along.broke()
            elif gen == self.player.gen and self.current is t:
                asyncio.ensure_future(self._open_again(t, pos_ms, e.why))
        self.loop.call_soon_threadsafe(go)

    async def _open_again(self, t: Track, pos_ms: int, why: str) -> None:
        """못 열었거나 도중에 끊긴 링크 곡: 새 주소를 찾아 그 자리부터 한 번 더. 그래도 안 되면 까닭을 말하고 다음 곡으로."""
        media.forget_address(t)
        if self._again_ms is None or pos_ms > self._again_ms + AGAIN_MS:
            await self._play_local(t, pos_ms, again=True)
        else:
            self._could_not_open(t, why, pos_ms)

    def _could_not_open(self, t: Track, why: str, pos_ms: int = 0, skip: bool = True) -> None:
        """끝내 못 연 곡. 인터넷이 끊긴 것이면 다음 곡도 안 열리므로 넘어가지 않고 그 자리에 멈춤."""
        text = media.WHY_TEXT[why]
        if skip and why != "net" and self._skip_unopened(t, text):
            return
        self.player.stop()
        self.player.park(t, pos_ms)
        self.player.error = text
        self.emit("toast", {"text": text})
        self._player_changed()

    def _skip_unopened(self, t: Track, text: str) -> bool:
        """못 연 곡: 듣기가 멈추지 않게 다음 곡으로. 잇달아 안 되면 멈춤."""
        self._open_fails += 1
        i = self.order.after(auto=False)
        if self._open_fails >= OPEN_FAILS or i is None or self.queue[i] is t:
            self._open_fails = 0
            return False
        self.emit("toast", {"text": f"'{t.title[:40]}': {text} 다음 곡으로 넘어가요."})
        self.emit("unopened", {"url": t.page_url} if t.kind == "web" else {"path": t.src})
        asyncio.ensure_future(self._go(i))
        return True

    async def _make_ready(self, t: Track, say=None) -> None:
        """음원 주소와 건너뛸 구간을 같이 찾음. 건너뛸 구간은 못 찾아도 그냥 틂."""
        before = t.public()
        skips = asyncio.ensure_future(self._know_skips(t))
        try:
            await asyncio.to_thread(media.get_ready, t, say)
        except BaseException:
            skips.cancel()
            raise
        if self.settings.get("skip_sponsors"):              # 꺼 두었으면 가사에만 쓰므로 소리를 기다리게 하지 않음
            await asyncio.wait({skips}, timeout=SKIPS_WAIT_S)
        if t.public() != before and any(x is t for x in self.queue):
            self._queue_changed()                           # 목록에서 고른 곡은 이제야 길이와 가수를 앎: 화면의 재생바도 알아야 움직임

    async def _know_skips(self, t: Track) -> None:
        """건너뛸 구간을 정함. 구간은 가사 시간을 맞추는 데도 필요해서, 건너뛰기를 꺼 두어도 가사가 켜져 있으면 물어봄."""
        if self.settings.get("skip_sponsors") or self.settings.get("lyrics"):
            await self._know_cuts(t)
        if self.party.guest and t is self.party.song:       # 같이 듣는 곡에서 건너뛸 구간은 만든 사람이 정함
            return
        t.skips = list(t.cuts) if self.settings.get("skip_sponsors") else []

    async def _know_cuts(self, t: Track) -> None:
        vid = media.video_id(t.page_url) if t.kind == "web" else ""
        if not vid or t.skips_known:
            return
        job = self._cut_jobs.get(t.id)                      # 틀 준비와 가사가 같이 물어도 한 번만
        if job is None:
            if time.monotonic() < self._sponsor_rest:
                return
            job = self._cut_jobs[t.id] = asyncio.ensure_future(self._ask_cuts(t, vid))
            job.add_done_callback(lambda _: self._cut_jobs.pop(t.id, None))
        await asyncio.shield(job)

    async def _ask_cuts(self, t: Track, vid: str) -> None:
        try:
            t.cuts = await asyncio.to_thread(sponsor.lookup, vid, t.duration_ms)
            t.skips_known = True
        except Exception as e:
            log.info("sponsor lookup failed: %s", type(e).__name__)
            self._sponsor_rest = time.monotonic() + SPONSOR_REST_S

    def _song_started(self, t: Track, start_ms: int = 0) -> None:
        """곡이 나오기 시작함(혼자든 공유든)."""
        self.recent.add(t)
        self.moods.used(t.home)
        self.plays.begin(t, start_ms)
        self.taste.begin(t, start_ms)
        self._want_lyrics()
        if t.cover and not self.images.path_of(t.cover):    # 캐시를 비웠거나 오래돼 지워진 큰 커버
            t.cover = ""
        if not t.cover and not any(x is t for x in self._covering):
            asyncio.ensure_future(self._load_covers([t]))
        self.resume.sounded(t)

    # ---- 들은 횟수와 장르 (plays.py, genres.py)
    def _count_plays(self) -> None:
        """1초마다: 내가 튼 곡의 소리가 정말 나간 시간을 셈(멈춘 동안, 옮긴 자리, 남의 같이 듣기는 빼고). 30초를 넘으면 한 번."""
        now, (at, was) = time.monotonic(), self._ear
        t, run = self.current, self.together.get("run") if self.together else None
        if self.together:
            pos, speed = 0, run.speed if run else 1.0
            on = bool(run) and run.track is t and run.phase == "live" and run.now_moving
        else:
            p = self.player
            pos, speed = p.position_ms, p.speed
            on = p.playing and not p.paused and p.track is t and pos != was
        self._ear = (now, pos)
        if not t or not on or self.party.guest:
            return
        took = min(2.0, now - at) * 1000
        self.days.hear(took)
        if self._learning() and self.taste.hear(t, took * speed):
            self._learn(t, True)
        if self.plays.hear(t, took * speed):
            self.days.add(t)
            self._genre_more.set()
            self._lib_changed()

    def listened(self, span: str = "7") -> dict:
        """내 기록 화면: 최근 7일, 30일, 올해(year)나 지난 한 해("2026")에 들은 시간, 곡, 가수."""
        span = str(span)
        if span not in ("7", "30") and not re.fullmatch(r"2[0-9]{3}", span):
            span = "year"
        d = self.days.public(span)
        for s in d["songs"][:1]:                            # 크게 보이는 1위 곡: 받아 둔 큰 그림이 있으면 그것으로(새로 받지 않음)
            s["cover"] = self._ready_cover(s)
        return {"ok": True, **d}

    def _ready_cover(self, s: dict) -> str:
        big = self.images.local_name(s["thumb"]) or ""
        return big if big and self.images.path_of(big) else self.images.small_ready(self.images.small_url(s["url"], s["thumb"])) or ""

    def card(self) -> dict:
        """'이번 달 내 음악' 그림에 넣을 것. 커버는 이미 받아 둔 것만(새로 받지 않음)."""
        d = self.days.cards()
        for m in d["months"]:
            for s in m["songs"]:
                s["cover"] = self._ready_cover(s)
        return {"ok": bool(d["months"]), **d}

    async def _find_genres(self) -> None:
        """들은 곡의 장르를 하나씩 천천히 찾아 둠. 재생과 화면을 기다리게 하지 않고, 안 되면 오래 쉬었다 다시 함."""
        await asyncio.sleep(GENRE_FIRST_S)
        rest = GENRE_REST_S
        while True:
            self._genre_more.clear()
            song = None if self.access.shut else self.plays.unknown()
            if song is None:
                try:
                    await asyncio.wait_for(self._genre_more.wait(), 3600)
                except asyncio.TimeoutError:
                    pass
                continue
            try:
                found = ""
                for artist, title in genres.terms(song):
                    found = await asyncio.to_thread(genres.ask, song, artist, title)
                    await asyncio.sleep(GENRE_GAP_S)
                    if found:
                        break
                self.plays.learned(song["url"], found)
                rest = GENRE_REST_S
                self._lib_changed()
            except Exception as e:
                log.info("genre lookup failed: %s", type(e).__name__)
                await asyncio.sleep(rest)
                rest = min(rest * 2, GENRE_REST_MAX_S)

    def _say_wait(self, left: float) -> None:              # 작업 스레드에서 불림
        self.loop.call_soon_threadsafe(self._busy, f"유튜브가 음원을 열어 주기를 기다리는 중… (약 {int(left) + 1}초)" if left > 0
                                       else "유튜브가 거절해서 다른 방법으로 여는 중…")

    def _on_local_error(self, text: str) -> None:           # 재생 스레드에서 불림
        t = self.player.track
        lost = t is not None and t.kind == "file" and not os.path.isfile(t.src)      # 지웠거나 옮겼거나, 꽂아 둔 디스크를 뺐음

        def go():
            if lost and self.current is t and not self.together and not self.player.playing and not self.preparing:
                return self._could_not_open(t, "lost", self.player.position_ms)      # 듣기가 멈추지 않게 다음 곡으로
            if self.current:
                self.current.found_at = 0.0                 # 다음에 누르면 주소를 새로 찾음
            self.emit("toast", {"text": text})
            self.emit("player", self._player_state())
        self.loop.call_soon_threadsafe(go)

    def _player_state(self) -> dict:
        if self.video.on:
            return {**self.video.state(), "preparing": False}
        return {**self.now_player.state(), "preparing": bool(self.preparing) or self.sing.busy or self.party.wait in ("open", "join")}

    def _on_local_end(self, track: Track) -> None:      # 재생 스레드에서 불림
        def nxt():
            self._open_fails = 0
            self._log_no_cross(track)
            if self.current is track and not self.together and not self.player.playing:
                asyncio.ensure_future(self._after_local(track))
        self.loop.call_soon_threadsafe(nxt)

    def _log_no_cross(self, track: Track) -> None:
        """겹치기를 켜 두었는데 곡이 겹치지 않고 끝났으면 까닭을 기록에 남김."""
        p, nxt = self.player, self.order.peek()
        ms = media.fade_ms(self.settings.get("fade_s"), track, nxt, p.speed) if nxt else 0
        if self.current is not track or self.together or self.party.hosting or self.party.guest or p.playing or not self.settings.get("fade_s") or not (nxt or self.settings.get("related")):
            return
        short = p.ended_early_ms
        log.info("겹치기 안 됨: %s", "이어질 곡이 아직 없었음" if not nxt else "지금 곡의 길이를 모름" if not ms else
                 f"알려진 길이보다 {short / 1000:.1f}초 일찍 끝남" if short > late_ms(ms) else
                 "다음 곡의 주소를 못 찾음" if nxt is self._not_ready else "다음 곡의 주소를 아직 찾는 중" if nxt is self._readying else
                 p.no_cross or "끝나기 직전에 정해짐")

    async def _after_local(self, track: Track) -> None:
        """내 PC에서 한 곡을 끝까지 들었을 때."""
        started = self._started
        await self._breathe()
        if self.current is not track or self.together or self.player.playing or self._started != started:
            return                                          # 그 사이 다른 걸 눌렀음
        i = self.order.after(auto=True)
        if i is None:
            more = await self._more_related()
            if self.current is not track or self.together or self.player.playing or self._started != started:
                return                                      # 비슷한 곡을 찾는 사이 다른 걸 눌렀음: 찾았든 못 찾았든 건드리지 않음
            i = self.order.after(auto=True) if more else None
        if i is not None:
            await self._go(i)
        else:
            self.player.stop()
            self.player.park(track, 0)                      # 다 들었으니 다시 누르면 처음부터
            self._done = self._started
            self.emit("player", self._player_state())

    def _look_loudness(self) -> None:
        """소리 크기 맞추기: 지금 내 PC에서 나오는 곡과, 음원까지 준비된 다음 곡의 크기를 미리 재 둠. 통화방으로 나가는 소리는 따로 맞춤."""
        p, nxt = self.now_player, self.order.peek()
        if self.video.on or (self.together and not p.playing) or self.access.shut:
            return self.loudness.look()
        self.loudness.look(p.track if p.playing else None, nxt if nxt and not self.party.guest and media.is_sure(nxt) else None)

    # ---- 겹치기(페이드): 칼리 음악봇과 같은 규칙. 저절로 끝날 때만, 두 곡이 정한 초만큼 겹침
    def _plan_fade(self) -> None:
        """지금 곡이 끝나 갈 때 다음 곡을 미리 준비해 플레이어에 알려 둠. 1초마다, 그리고 대기열이나 반복이 바뀔 때마다 다시 봄."""
        p, cur = self.player, self.current
        if self.together:
            return self._ready_ahead()
        if not cur or not p.playing or p.track is not cur:
            return
        nxt = self.order.peek()
        if self.party.hosting:                              # 같이 듣는 동안에는 겹치지 않음. 다음 곡은 서로 미리 찾아 둠
            p.plan_fade(cur, None)
            self.party.tell_next(nxt)
            if nxt and nxt.kind == "web" and cur.duration_ms and p.left_ms <= READY_AHEAD_MS and nxt is not self._not_ready:
                self._ready_next(nxt)
                self.party.warm(nxt)
            else:
                self._ready_early(nxt)
            return
        ms = media.fade_ms(self.settings.get("fade_s"), cur, nxt, p.speed) if nxt else 0
        left = p.left_ms - ms
        if not ms or left > READY_AHEAD_MS or nxt is self._not_ready:
            p.plan_fade(cur, None)
            self._ready_early(nxt)
        elif media.is_sure(nxt):
            if p.left_ms > late_ms(ms) and not p.no_cross:  # 겹칠 자리를 지났어도 남은 만큼은 겹침(다음 곡을 늦게 찾았거나 끝 쪽으로 옮겼을 때)
                p.plan_fade(cur, nxt, ms)
        elif self._readying is None:
            p.plan_fade(cur, None)
            self._ready_next(nxt)

    def _ready_next(self, nxt: Track) -> None:
        if nxt.kind == "web" and self._readying is None and nxt is not self._not_ready and not media.is_sure(nxt):
            self._readying = nxt
            asyncio.ensure_future(self._get_next_ready(nxt))

    def _ready_early(self, nxt: Optional[Track]) -> None:
        """연관 곡은 넘겨 가며 듣는 일이 많아서 앞 곡이 나오면 바로 찾아 둠. 한 번만(오래 멈춰 두어도 되풀이해서 묻지 않게)."""
        if nxt and nxt.auto and nxt is not self._early and self._readying is None:
            self._early = nxt
            self._ready_next(nxt)

    def _ready_ahead(self) -> None:
        """공유 중: 지금 곡이 끝나 가면(연관 곡은 바로) 다음 곡의 음원 주소를 미리 찾아 둠(곡 사이가 짧아지게)."""
        run, nxt = self.together.get("run"), self.order.peek()
        if not run or run.phase != "live" or run.track is not self.current or not nxt or not run.track.duration_ms:
            return
        if Timeline(run.played_ms, run.speed, run.track.skips).length(run.track.duration_ms) <= READY_AHEAD_MS:
            self._ready_next(nxt)
        else:
            self._ready_early(nxt)

    async def _get_next_ready(self, t: Track) -> None:
        try:
            await self._make_ready(t)
        except Exception as e:
            log.info("next song not ready: %s %s", type(e).__name__, media.clean_error(e))
            self._not_ready = t
        finally:
            self._readying = None
        self._plan_fade()

    def _on_local_cross(self, old: Track, new: Track, gen: int) -> None:      # 재생 스레드에서 불림
        def go():
            if gen != self.player.gen or self.together:
                return                                      # 그 사이 사람이 다른 걸 눌렀음
            self._started = time.monotonic()
            self._not_ready = self._again_ms = None
            self._open_fails = 0
            log.info("겹치기: 다음 곡과 %.1f초 겹침(설정 %d초)", self.player.crossed_ms / 1000, self.settings.get("fade_s"))
            if self.order.peek() is new:
                self.order.go(self.order.after(auto=True))
            elif new in self.queue:                         # 겹치기 시작한 바로 그때 순서가 바뀜: 이미 나오는 곡을 따라감
                self.order.go(self.order.find(new))
            self._queue_changed()
            self._player_changed()
            self._song_started(new)
        self.loop.call_soon_threadsafe(go)

    def _player_changed(self) -> None:
        self.emit("player", self._player_state())

    # ---- 연관 재생: 대기열에 한 곡만 남으면(혼자 있는 곡이면 시작하고 곧) 비슷한 곡을 뒤에 붙임
    def _rel_at(self) -> tuple:
        return self.current, self.queue[-1] if self.queue else None

    def _rel_wanted(self) -> bool:
        return (bool(self.settings.get("related")) and self.current is not None and self.order.repeat == "off"
                and len(self.order.upcoming()) <= RELATED_LEFT)

    def _plan_related(self) -> None:
        if self._rel_wanted() and not _same(self._rel_tried, self._rel_at()) and not (self._rel_task and not self._rel_task.done()):
            self._ask_related(RELATED_DELAY_S)

    def _ask_related(self, delay: float = 0.0) -> None:
        self._rel_now.clear()
        self._rel_task = asyncio.ensure_future(self._fill_related(delay))
        # 찾는 사이 곡을 넣어서 답을 버렸으면 새 끝 곡으로 다시 봄
        self._rel_task.add_done_callback(lambda job: None if job.cancelled() else self._plan_related())

    # ---- 취향 (taste.py)
    def _learning(self) -> bool:
        """혼자 내 PC에서 듣는 동안만 배움."""
        return bool(self.settings.get("learn")) and not self.together and not self.party.hosting and not self.party.guest

    def _learn(self, t: Track, good: bool) -> None:
        vid = media.video_id(t.page_url) or "" if t.kind == "web" else ""
        who, genre = self._who_genre(vid or t.page_url, t.title, t.artist)
        self.taste.learn(who, genre, good, vid)
        self.emit("taste", self.taste.public())

    def _who_genre(self, sid: str, title: str, artist: str) -> tuple[str, str]:
        """곡의 가수와, 이미 아는 장르. 새로 묻지 않음."""
        r = self.plays.rows.get(sid)
        who = self.plays._who().get(sid, "") if r else singer(title, artist)
        return who, self.plays._list(r, who) if r else ""

    def _hearts(self) -> list[dict]:
        out: list[dict] = []
        seen: set[str] = set()
        for s in self.remote.data["favorites"] + self.pc_lists.favorites:
            k = song_id(s.get("url", "")) or s.get("path", "")
            if k and k not in seen:
                seen.add(k)
                out.append(s)
        return out

    def _taste_now(self) -> dict:
        """고를 때 쓰는 것: 하트가 가수마다 몇 곡인지, 가수마다 장르, 최근에 들은 150곡."""
        who, rows = self.plays._who(), self.plays.rows
        favs: Counter = Counter()
        for s in self._hearts():
            i = song_id(s.get("url", ""))
            favs[key(who[i] if i in rows else singer(s["title"], s.get("artist", "")))] += 1
        favs.pop("", None)
        genre = {}
        for i, r in rows.items():
            genre.setdefault(key(who[i]), self.plays._list(r, who[i]))
        late = sorted((r for r in rows.values() if r["last"]), key=lambda r: r["last"])[-taste.USED:]
        ids = {song_id(r["url"]) for r in late + self.recent.rows} | set(self.taste.used)
        return {"favs": favs, "genre": genre, "ids": ids, "names": {taste.song_key(r["title"]) for r in late + self.recent.rows} - {""}}

    async def _by_taste(self, seeds: list[tuple[str, str]], n: int, late: list[str] = ()) -> list[dict]:
        """씨에서 이어지는 믹스를 받아 취향 차례로 n곡. 모자라면 최근 150곡 규칙을 50곡으로 줄이고, 막은 것은 끝까지 안 풀음."""
        rows = await asyncio.to_thread(related.gather, seeds)
        now, no, never = self._taste_now(), self.taste.stopped(), self.taste.refused()
        here = {media.video_id(t.page_url) for t in self.queue} | {taste.song_key(t.title) for t in self.queue}
        good = []
        for e in rows:
            who = singer(str(e.get("title") or ""), str(e.get("channel") or e.get("uploader") or ""))
            name = taste.song_key(str(e.get("title") or ""))
            if e["id"] not in here and name not in here - {""} and e["id"] not in never and name not in never and not no(f"https://www.youtube.com/watch?v={e['id']}", str(e.get("title") or ""), who):
                good.append({**e, "who": who, "genre": now["genre"].get(key(who), ""), "name": name})
        fresh = [e for e in good if e["id"] not in now["ids"] and e["name"] not in now["names"]]
        if len(fresh) < n:
            near = set(self.recent.ids()) | {taste.song_key(r["title"]) for r in self.recent.rows}
            fresh += [e for e in good if e not in fresh and e["id"] not in near and e["name"] not in near]
        got = self.taste.choose(fresh, n, now["favs"], late)
        self.taste.note([e["id"] for e in got])
        return got

    def _heart_ids(self) -> list[str]:
        return [v for v in (media.video_id(s.get("url", "")) for s in self._hearts()) if v]

    async def _related_by_taste(self, last: Track) -> list[Track]:
        """붙일 곡 다섯. 씨는 이 대기열에서 내가 넣었거나 끝까지 들은 마지막 곡(싫어서 넘긴 연관 곡에서는 안 이어 감)과 하트 누른 곡 하나."""
        near = [t for t in self.queue if t.kind == "web" and (not t.auto or media.video_id(t.page_url) == self.taste.last)] or [last]
        at, hearts = media.video_id(near[-1].page_url), self._heart_ids()
        seeds = [(at, "heard")] if at else []
        if hearts:
            v = random.choice(hearts)
            seeds += [(v, "fav")] if v != at else []
        late = [self._who_genre(media.video_id(t.page_url) or "", t.title, t.artist)[0] for t in self.queue[-8:]]
        got = await self._by_taste(seeds, related.PICK, late) if seeds else []
        if not got:                                         # 후보가 없으면 그 전에 들은 곡의 믹스에서
            more = [(v, "heard") for v in self.recent.ids()[::-1] if v != at][:related.SEEDS - 1]
            got = await self._by_taste(more, related.PICK, late) if more else []
        return [related.track_of(e) for e in got]

    async def today(self, again: bool = False) -> dict:
        """추천곡 탭 맨 위의 '오늘의 추천' 열 곡. 탭을 열 때 하루 한 번만 만들고, 다시 고르기는 1분에 한 번."""
        if not self.settings.get("learn"):
            return {"ok": True, "off": True, "songs": []}
        day = time.strftime("%Y-%m-%d")
        if self._today_job and not self._today_job.done():
            return await asyncio.shield(self._today_job)
        if not again and self.taste.today.get("day") == day:
            return self._today_said()
        if again and time.monotonic() - self._today_at < TODAY_GAP_S:
            return {**self._today_said(), "ok": False, "message": "조금 전에 골랐어요. 1분 뒤에 다시 고를 수 있어요."}
        self._today_job = asyncio.ensure_future(self._pick_today(day))
        return await asyncio.shield(self._today_job)

    def _today_said(self) -> dict:
        no = self.taste.stopped()
        return {"ok": True, "songs": [s for s in self.taste.today.get("songs", []) if not no(s["url"], str(s.get("title") or ""), str(s.get("who") or ""))]}

    async def _pick_today(self, day: str) -> dict:
        hearts, heard = self._heart_ids(), [v for v in [self.taste.last, *self.recent.ids()[::-1]] if v]
        seeds = [(v, "fav") for v in random.sample(hearts, min(2, len(hearts)))]
        seeds += [(v, "heard") for v in dict.fromkeys(heard) if v not in {s for s, _ in seeds}][:4 - len(seeds)]
        if not seeds:
            return {"ok": True, "songs": [], "empty": True}
        try:
            got = await self._by_taste(seeds, TODAY_N)
        except Exception as e:
            log.info("today's songs failed: %s", type(e).__name__)
            return {**self._today_said(), "ok": False, "message": "지금은 추천을 받지 못했어요. 잠시 뒤 다시 해 주세요."}
        if not got:
            return {**self._today_said(), "ok": False, "message": "새로 고를 곡이 없었어요. 곡을 더 들은 뒤에 다시 해 주세요."}
        self._today_at = time.monotonic()
        songs = []
        for e in got:
            t = related.track_of(e)
            songs.append({"url": t.page_url, "title": t.title, "artist": e["who"] or t.artist, "duration_ms": t.duration_ms, "thumb": t.thumb if t.thumb.startswith("https://") else "", "who": e["who"], "why": e["why"]})
        self.taste.today = {"day": day, "songs": songs}
        self.taste.save()
        return self._today_said()

    async def taste_act(self, op: str, song: Optional[dict] = None, name: str = "", stops: bool = False) -> dict:
        """이런 곡은 그만(곡 하나나 그 가수), 풀기, 배운 취향 지우기."""
        s = clean_song(song or {}) if song else None
        if op == "who":                                     # 막기 전에 누구 곡인지 물어봄
            return {"ok": bool(s), "who": self._who_genre(song_id(s.get("url", "")), s["title"], s["artist"])[0] if s else ""}
        if op == "stop_song":
            ok = bool(s) and "url" in s and self.taste.stop(s)
        elif op == "stop_singer":
            ok = self.taste.stop({}, str(name))
        elif op == "unstop":
            ok = self.taste.unstop(song if isinstance(song, dict) else {})
        elif op == "wipe":
            ok = self.taste.wipe(bool(stops))
        else:
            return {"ok": False, "message": "할 수 없는 일이에요."}
        if ok and op.startswith("stop"):
            no = self.taste.stopped()
            ahead = {id(t) for t in self.queue[self.index + 1:] if t.auto and no(t.page_url, t.title, singer(t.title, t.artist))}
            if ahead and self.order.drop(lambda t: id(t) in ahead):
                self._rel_tried = (None, None)
                self._queue_changed()
        self.emit("taste", self.taste.public())
        return {"ok": ok, "message": "" if ok else "저장하지 못했어요. 디스크 공간을 확인해 주세요."}

    async def _fill_related(self, delay: float = 0.0) -> None:
        if delay:                                           # '다음'을 누르면(_rel_now) 바로 끝남
            try:
                await asyncio.wait_for(self._rel_now.wait(), max(delay, self._rel_asked + RELATED_GAP_S - time.monotonic()))
            except asyncio.TimeoutError:
                pass
        if not self._rel_wanted():
            return
        self._rel_tried = cur, last = self._rel_at()
        self._rel_asked = time.monotonic()
        seeds = [media.video_id(t.page_url) for t in (last, cur) if t.kind == "web"]
        seeds = list(dict.fromkeys(s for s in seeds + self.recent.ids()[::-1] if s))
        self._rel_asking = True
        try:
            if not seeds:
                got = []
            elif self.settings.get("learn"):
                got = await self._related_by_taste(last)
            else:
                no = self.taste.stopped()
                got = await asyncio.to_thread(related.find, seeds, self.recent, list(self.queue), lambda t: no(t.page_url, t.title, singer(t.title, t.artist)))
        except Exception as e:
            log.info("related songs failed: %s", type(e).__name__)
            return
        finally:
            self._rel_asking = False
        if not got or not self._rel_wanted() or self.queue[-1] is not last:      # 그 사이 다음 곡으로 넘어간 것은 괜찮음
            return
        for t in got:
            t.auto = True
        old = [t for t in self.queue[:self.index] if t.auto][:-RELATED_BEHIND]
        if old:
            ids = {id(t) for t in old}
            self.order.drop(lambda t: id(t) in ids)
        self.order.add(got, behind=True)
        self._queue_changed()
        asyncio.ensure_future(self._load_covers(got))

    async def _more_related(self) -> bool:
        """곡이 다 끝났는데 아직 못 붙였을 때 한 번 더 찾아봄. 이어서 틀 곡이 생겼으면 참.
        찾는 중에 '다음'을 또 눌러도 새로 찾지 않고 같은 답을 기다림."""
        if self._rel_more is None or self._rel_more.done():
            self._rel_more = asyncio.ensure_future(self._find_more())
        return await asyncio.shield(self._rel_more)

    async def _find_more(self) -> bool:
        """이미 묻는 중이면 그 답을 기다리고, 그 답이 쓸모없을 때만 한 번 새로 물음."""
        cur, end = self.current, time.monotonic() + 25
        if not cur or not self.settings.get("related"):
            return False
        self._busy("비슷한 곡을 찾는 중…")
        try:
            need = lambda: self.current is cur and self.order.peek() is None and time.monotonic() < end
            joined = True
            while joined and need():
                running = bool(self._rel_task) and not self._rel_task.done()
                joined = running and self._rel_asking
                if not running:
                    self._ask_related()
                self._rel_now.set()
                job = self._rel_task
                while need() and not job.done():            # 기다리는 사이 곡을 넣으면 바로 그 곡으로
                    await asyncio.wait({job}, timeout=.25)
        finally:
            self._busy("")
        return self.current is cur and self.order.peek() is not None

    def _drop_related(self) -> bool:
        """연관 재생이 붙였지만 아직 안 나온 곡을 뺌."""
        ahead = {id(t) for t in self.queue[self.index + 1:] if t.auto}
        self._rel_tried = (None, None)
        return self.order.drop(lambda t: id(t) in ahead) if ahead else False

    # ---- 가사
    def _want_lyrics(self) -> None:
        """지금 곡의 가사를 찾아 화면에 보냄. 꺼 두었으면 묻지 않음."""
        t = self.now_track
        if self._lyric_track is not t or not self.settings.get("lyrics") or self.video.on:
            self._fit_stop.set()                            # 견주던 곡이 지나감
        if not self.settings.get("lyrics") or not t or self.video.on:
            self._lyric_track = None
            if self.lyrics["state"] != "off":
                self._show_lyrics(None, "off")
            return
        sung = self.party.sing if self.party.guest and t is self.party.song else None
        if sung:                                            # 친구의 노래방: 부르는 사람이 보는 가사를 그대로
            self._lyric_track = t
            self._show_lyrics(t, sung["state"], sung["lines"], 0, sung["plain"], bool(sung.get("instrumental")))
            self.lyrics.update(offset_ms=0, fit="")
            return self.emit("lyrics", self.lyrics)
        if self._lyric_track is t:
            return
        self._lyric_track = t
        self._show_lyrics(t, "loading")
        asyncio.ensure_future(self._load_lyrics(t))

    async def _load_lyrics(self, t: Track) -> None:
        job = asyncio.ensure_future(self._know_skips(t))    # 음악 아닌 구간을 알아야 가사 시간이 맞음
        await asyncio.wait({job}, timeout=CUTS_WAIT_S)
        await self._find_lyrics(t)
        if not job.done():
            await job
            if t.cuts:                                      # 늦게 알게 됨: 그 구간으로 다시 맞춤
                await self._find_lyrics(t)

    async def _find_lyrics(self, t: Track, again: bool = False) -> None:
        if self._lyric_track is not t:
            return
        try:
            lines, cut, plain, tune = await asyncio.to_thread(self.lyric_store.load_all, t, list(t.cuts) if t.skips_known else None, again)
        except Exception as e:
            log.info("lyrics failed: %s", type(e).__name__)
            if self._lyric_track is t:
                self._show_lyrics(t, "error")
            return
        if self._lyric_track is t:
            self._show_lyrics(t, "ok" if lines else "none", lines, cut, plain, tune)
            if self.lyrics["fit"] == "want" and self._fitting is None and self.resume.still is None:      # 되살린 채 안 튼 곡은 틀 때
                self._fitting = asyncio.ensure_future(self._fit_lyrics())

    async def _fit_lyrics(self) -> None:
        """길이가 다른 영상: 음원의 소리와 견줘 가사 시간을 맞춤(lyrics.by_sound). 한 번에 한 곡, 소리가 나오고 조금 뒤에. 곡을 휙휙 넘기는 동안에는 시작하지 않음."""
        try:
            while (t := self._lyric_track) and self.lyric_store.fit_state(t) == "want":
                await asyncio.sleep(FIT_WAIT_S)
                if self._lyric_track is not t:
                    continue
                self._fit_stop = stop = threading.Event()
                await asyncio.to_thread(self.lyric_store.fit, t, stop)
                if self._lyric_track is t:
                    lines, cut, plain, tune = await asyncio.to_thread(self.lyric_store.load_all, t)
                    if self._lyric_track is t:
                        self._show_lyrics(t, "ok" if lines else "none", lines, cut, plain, tune)
        except Exception as e:
            log.info("lyric fit failed: %s", type(e).__name__)
        finally:
            self._fitting = None

    async def find_lyrics_again(self) -> dict:
        """가사 화면의 '다시 찾기'. 못 찾았거나 서비스가 안 됐던 곡만."""
        t = self._lyric_track
        if not t or self.lyrics["state"] not in ("none", "error"):
            return {"ok": False}
        self._show_lyrics(t, "loading")
        await self._find_lyrics(t, True)
        return {"ok": True}

    def _show_lyrics(self, t: Optional[Track], state: str, lines=None, cut_ms: int = 0, plain=None, instrumental: bool = False) -> None:
        self._lyric_cut = cut_ms
        self.lyrics = {"track_id": t.id if t else None, "state": state, "lines": lines or [],
                       "offset_ms": self.lyric_store.offset(t, cut_ms) if t else 0, "plain": plain or [], "instrumental": instrumental,
                       "picked": bool(t) and song_key(t) in self.lyric_store.picks, "bent": bool(lines) and bent(lines),
                       "fit": self.lyric_store.fit_state(t) if t and state in ("ok", "none") else ""}
        self.party.sing_new = True
        self.emit("lyrics", self.lyrics)

    # ---- 가사 직접 찾기: 곡 이름과 가수를 적어 찾고 하나를 고름. 그 곡은 다음에도 고른 가사로
    async def lyric_search(self, title: str = "", artist: str = "") -> dict:
        t = self._lyric_track
        if not t:
            return {"ok": False, "message": "지금 나오는 곡이 없어요."}
        if not str(title).strip():                          # 처음 열 때: 앱이 짐작한 이름으로
            artist, title = (guesses(t.title, t.artist) or [("", t.title)])[0]
        said = {"title": str(title)[:120], "artist": str(artist)[:80], "track_id": t.id}
        try:
            rows = await asyncio.to_thread(by_hand, said["title"], said["artist"], t)
        except (OSError, ValueError) as e:
            log.info("lyric search failed: %s", type(e).__name__)
            return {"ok": False, "message": "지금은 가사 서비스에 닿지 않아요. 잠시 뒤에 다시 찾아 주세요.", **said}
        self._lyric_rows = (t.id, {r["id"]: r for r in rows})
        now = self.lyric_store.picks.get(song_key(t))
        words = lambda r: re.sub(r"\s+", " ", re.sub(r"\[[\d:.]*\]", " ", str(r.get("syncedLyrics") or r.get("plainLyrics") or ""))).strip()[:60]
        return {"ok": True, **said, "ms": t.duration_ms, "rows": [{"id": r["id"], "title": str(r.get("trackName") or r.get("name") or "")[:120], "artist": str(r.get("artistName") or "")[:80], "album": str(r.get("albumName") or "")[:80],
                "ms": round(float(r["duration"]) * 1000) if isinstance(r.get("duration"), (int, float)) else 0, "timed": bool(r.get("syncedLyrics")), "bent": bool(r.get("syncedLyrics")) and bent(parse(r["syncedLyrics"])), "first": words(r), "on": r["id"] == now} for r in rows]}

    async def lyric_pick(self, track_id: str = "", id: int = 0) -> dict:
        t, (of, rows) = self._lyric_track, self._lyric_rows
        if not t or t.id != track_id or of != track_id or id not in rows:
            return {"ok": False, "message": "그사이 곡이 바뀌었어요. 다시 찾아 주세요."}
        await asyncio.to_thread(self.lyric_store.pick, t, rows[id])
        await self._find_lyrics(t)
        return {"ok": True}

    async def lyric_auto(self) -> dict:
        """직접 고른 가사를 잊고 앱이 찾은 것으로."""
        t = self._lyric_track
        if not t or not self.lyric_store.unpick(t):
            return {"ok": False, "message": "직접 고른 가사가 없어요."}
        self._show_lyrics(t, "loading")
        await self._find_lyrics(t)
        return {"ok": True}

    def set_lyric_sync(self, ms: int) -> dict:
        """이 곡의 가사를 ms만큼 늦게(+)나 빨리(-) 보이게. 곡마다 기억함."""
        t = self._lyric_track
        if not t or self.lyrics["state"] != "ok":
            return {"ok": False, "message": "지금 곡에는 맞출 가사가 없어요."}
        try:
            self.lyrics["offset_ms"] = self.lyric_store.set_offset(t, ms, self._lyric_cut)
        except OSError:
            return {"ok": False, "message": "맞춘 값을 저장하지 못했어요."}
        self.party.sing_new = True
        self.emit("lyrics", self.lyrics)
        return {"ok": True}

    # ---- 배속과 건너뛰기
    def set_speed(self, v: float) -> dict:
        """배속. 음정을 지킬지는 설정(keep_pitch). 앱을 다시 켜면 보통 빠르기로 돌아옴."""
        speed = speed_of(v)
        if self.party.guest:
            return {"ok": False, "message": "빠르기는 만든 사람이 정해요."}
        if speed is None:
            return {"ok": False, "message": "배속은 0.75배에서 2배까지예요."}
        self._apply_speed(speed)
        return {"ok": True}

    def _apply_speed(self, speed: float) -> None:
        keep = self.settings.get("keep_pitch")
        self.along.speed(speed, keep)
        self.player.set_speed(speed, keep)
        run = self.together.get("run") if self.together else None
        if run:
            run.set_speed(speed, keep)
        self._plan_fade()
        self._player_changed()

    async def _skips_changed(self) -> None:
        """건너뛰기를 켜거나 끔: 지금 곡에도 바로 걸리게 그 자리에서 다시 틂."""
        t = self.current
        if not t:
            return
        before, known = list(t.skips), t.skips_known
        self._sponsor_rest = 0.0
        await self._know_skips(t)
        if t.cuts and not known and self._lyric_track is t:
            asyncio.ensure_future(self._find_lyrics(t))     # 전에는 구간을 몰라서 못 맞춘 가사
        run = self.together.get("run") if self.together else None
        if self.current is t and list(t.skips) != before:
            if run and run.phase in ("live", "paused"):
                await run.seek(run.played_ms)
            elif self.player.playing and self.player.track is t:
                self.player.seek(self.player.position_ms)
            self._queue_changed()

    async def _breathe(self) -> None:
        """소리가 거의 없는 파일을 반복할 때 쉬지 않고 다시 틀지 않게, 1초도 안 돼 끝난 곡은 잠깐 쉼."""
        if time.monotonic() - self._started < 1.0:
            await asyncio.sleep(1.0)

    async def toggle(self) -> None:
        if self.sing.on:
            return await self.sing.toggle()
        run = self.together.get("run") if self.together else None
        if run:
            await (run.resume() if run.phase == "paused" else run.pause())
            return
        if self.video.on:
            return await self.video.toggle()
        if self.party.guest:
            self.party.toggle()
            return
        if self.preparing:
            self._prep_gen += 1                             # 준비 중에 누르면 취소
            self.preparing = ""
            self._busy("")
            self.emit("player", self._player_state())
            return
        if self.player.playing:
            self.player.resume() if self.player.paused else self.player.pause()
        elif self.current:
            self._open_fails = 0
            await self._play_local(self.current, self.player.position_ms if self.player.track is self.current and not self.player.at_end else 0)
        elif self.queue:
            await self.play_index(0)
        self.emit("player", self._player_state())

    async def next(self) -> None:
        if self.video.on:
            got = await self.video.skip()
            if not got["ok"]:
                self.emit("toast", {"text": got["message"]})
            return
        if self.sing.on:
            await self.sing.step(1)
            return
        if self._guest_only():
            return
        run = self.together.get("run") if self.together else None
        self._open_fails = 0
        if self.current and self.current is not self._picked and self._learning() and self.taste.quick(self.current):
            self._learn(self.current, False)
        i = self.order.after(auto=False, was=run.track if run else None)
        if i is None:
            cur = self.current
            more = await self._more_related()
            if self.current is not cur or run is not (self.together.get("run") if self.together else None):
                return                                      # 찾는 사이 다른 걸 눌렀음
            i = self.order.after(auto=False, was=run.track if run else None) if more else None
        if i is not None:
            await self._go(i)
        else:
            self.player.stop()
            if run and run.phase in ("starting", "queued", "live", "paused"):
                await self._stop_run(run, handoff=False)    # 안 멈추면 화면만 끝나고 통화방에는 계속 나감
            if self.together:
                await self._end_together("대기열이 끝났어요.")
            self.emit("player", self._player_state())

    async def prev(self) -> None:
        if self.video.on:
            return await self.video.seek(0)
        if self.sing.on:
            await self.sing.step(-1)
            return
        if self._guest_only():
            return
        i = self.order.before()
        pos = self.player.position_ms if not self.preparing or self.player.track is self.current else 0       # 다른 곡을 여는 중이면 앞 곡의 자리
        if not self.together and (pos > 4000 or (i is None and self.player.playing)):
            await self.seek(0)
        elif i is not None:
            await self._go(i, back=True)

    async def seek(self, pos_ms: int) -> None:
        if self.video.on:
            return await self.video.seek(pos_ms)
        if self.sing.on:
            return self.sing.seek(pos_ms)
        if self._guest_only():
            return
        run = self.together.get("run") if self.together else None
        if run:
            await run.seek(pos_ms)
        elif self.preparing and self.current:               # 아직 여는 중: 다 열리면 그 자리부터
            return await self._play_local(self.current, pos_ms)
        elif not self.resume.move(pos_ms):
            self._again_ms = None
            self.player.seek(pos_ms)
            self._plan_fade()
        self.emit("player", self._player_state())

    async def outputs(self) -> dict:
        """소리가 나갈 수 있는 장치들. 이름은 이 PC의 화면에만 보임."""
        try:
            got = await asyncio.to_thread(speaker.listing)
        except Exception as e:
            log.warning("소리 장치를 보지 못함: %s", type(e).__name__)
            got = None
        return {"ok": True, **got} if got else {"ok": False, "message": "소리 장치를 볼 수 없어요."}

    async def set_output(self, id: str = "") -> dict:
        """소리가 나갈 장치를 고름. 비우면 컴퓨터의 기본 장치. 틀던 곡은 곧바로 옮겨 감."""
        d = {}
        if id:
            got = await self.outputs()
            d = next(({"id": x["id"], "name": x["name"]} for x in got.get("devices", []) if x["id"] == str(id)), None)
            if d is None:
                return {"ok": False, "message": "그 장치가 지금은 없어요."}
        self.settings.update({"output": d})
        speaker.choose(d)
        return await self.outputs()

    def looking(self, room: str = "") -> dict:
        """화면이 알려 줌: 창이 맨 앞이고 펼쳐져 있는 채팅방. 없으면 빈 글. 보고 있는 방에서는 알림 소리가 안 남."""
        self.chimer.looking = str(room or "")[:30]
        return {"ok": True}

    def motion_broke(self, name: str = "", text: str = "") -> dict:
        """화면이 알려 줌: 움직임 하나에서 오류가 나서 그것만 껐음(ui/motion.js). 앱을 다시 켜면 또 해 봄."""
        log.warning("움직임 %s에서 오류가 나서 껐어요: %s", re.sub(r"[^a-z]", "", str(name))[:20], " ".join(re.sub(r"\?\S*", "", str(text)).split())[:400])
        return {"ok": True}

    def chime_test(self) -> dict:
        """설정의 '들어 보기'."""
        self.chimer.ring()
        return {"ok": True}

    def set_volume(self, v: float) -> None:
        self.player.set_volume(v)
        for out in (self.party.out, self.sing.out):
            if out:
                out.set_volume(v)
        self.settings.update({"volume": self.player.volume})
        if self.video.on:
            self._player_changed()

    async def remove(self, i: int) -> dict:
        """대기열에서 한 곡 빼기. 연관 재생이 넣은 곡이면 취향으로도 배움: 답의 learned가 참이고, queue_many("undo")로 되돌리면 배운 것도 취소."""
        learned = False
        if 0 <= i < len(self.queue):
            if i == self.index:
                self.player.stop()
            t, was, ahead = self.queue[i], list(self.queue), self.queue[self.index + 1:]
            mine = t.auto and i > self.index
            self.order.remove(i)
            if mine:
                self._rel_tried = self._rel_at()            # 싫어서 뺀 자리를 바로 또 채우지 않음
                learned = t.kind == "web" and self._learning()
            if learned:
                self._dropped, self._not_now = (was, [t], ahead), t
                self._dislike(t)
            self._queue_changed()
        return {"ok": True, "learned": learned}

    def _dislike(self, t: Track, back: bool = False) -> None:
        vid = media.video_id(t.page_url) or ""
        who, genre = self._who_genre(vid or t.page_url, t.title, t.artist)
        self.taste.not_now(t.title, who, genre, vid, back)
        self.emit("taste", self.taste.public())

    def reorder(self, a: int, b: int, order: str = "") -> dict:
        """'다음 곡'의 차례를 손으로 바꿈. order: 화면이 보고 있던 차례의 이름. 그사이 바뀌었으면 엉뚱한 곡을 옮기지 않게 그만둠."""
        if order != self.order.key():
            return {"ok": False, "changed": True, "message": "그사이 대기열이 바뀌어서 그대로 뒀어요. 다시 옮겨 주세요."}
        t = self.order.reorder(int(a), int(b))
        if t is None:
            return {"ok": False, "message": "그 자리로는 옮길 수 없어요."}
        t.auto = False                                      # 사람이 고른 곡이 됨: 연관 재생을 꺼도 남음
        self._queue_changed()
        return {"ok": True}

    def play_next(self, i: int) -> dict:
        """대기열의 곡을 지금 곡 바로 다음으로."""
        ok = self.order.play_next(int(i))
        if ok:
            self.queue[self.index + 1].auto = False         # 사람이 고른 곡이 됨
            self._queue_changed()
        return {"ok": ok}

    def queue_many(self, op: str, ids: list) -> dict:
        """대기열에서 고른 여러 곡(ids: 보이는 차례). op: next(지금 곡 바로 다음에, 그 차례대로) | remove(빼기) | undo(방금 뺀 것 되돌리기). 지금 곡은 안 건드림."""
        ids = [str(i) for i in list(ids or [])]
        if op == "next":
            n = self.order.next_many(ids)
            for t in self.queue[self.index + 1:self.index + 1 + n]:
                t.auto = False                              # 사람이 고른 곡이 됨
        elif op == "remove":
            pick, was, ahead = set(ids), list(self.queue), self.queue[self.index + 1:]
            gone = [t for t in was if t.id in pick and t is not self.current]
            n = len(gone)
            if self.order.drop(lambda t: t.id in pick):
                self._dropped = (was, gone, ahead)
                self._rel_tried = self._rel_at()            # 싫어서 뺀 자리를 바로 또 채우지 않음
        elif op == "undo" and self._dropped:
            n = self.order.put_back(*self._dropped)
            if n and self._not_now and self._not_now in self._dropped[1]:
                self._dislike(self._not_now, back=True)
            self._dropped = self._not_now = None
        else:
            n = 0
        if n:
            self._queue_changed()
        return {"ok": bool(n), "n": n, "message": "" if n else "그사이 대기열이 바뀌었어요."}

    def clear_queue(self) -> dict:
        """지금 곡만 두고 대기열을 비움."""
        self._dropped = None
        self._drop_related()
        n = self.order.clear()
        self._rel_tried = self._rel_at()                    # 비우자마자 연관 곡이 또 차지 않게. 곡이 끝나면 다시 찾음
        self._queue_changed()
        return {"ok": True, "removed": n}

    async def library(self) -> dict:
        folder = self.settings.get("music_dir")
        if not folder or not os.path.isdir(folder):
            return {"folder": folder, "files": [], "message": "내 음악 폴더를 골라 주세요."}
        files = await asyncio.to_thread(media.scan_folder, folder)
        return {"folder": folder, "files": files}

    # ---------------------------------------------------------------- 즐겨찾기, 플레이리스트, 최근, 추천곡, 장르
    def library_public(self) -> dict:
        return {"state": self.lib_state, "karly": self.remote.data, "pc": {"favorites": self.pc_lists.favorites, "playlists": self.pc_lists.playlists},
                "recent": self.recent.rows[::-1], "mine": self.plays.public()}

    def _lib_changed(self, state: Optional[str] = None) -> None:
        self.lib_state = state or self.lib_state
        self.emit("library", self.library_public())

    async def _ask_karly(self, op: str, wait_s: float = LIB_WAIT_S, **d) -> dict:
        """칼리에게 목록 일을 부탁하고 대답을 기다림."""
        self._ask_no += 1
        n, fut = self._ask_no, self.loop.create_future()
        self._asks[n] = fut
        try:
            if not await self.gate.send({"type": "lib", "id": n, "op": op, **d}):
                return {"ok": False, "reason": "offline", "message": "칼리에 연결되어 있지 않아요."}
            return await asyncio.wait_for(fut, wait_s)
        except asyncio.TimeoutError:
            return {"ok": False, "reason": "timeout", "message": "칼리가 대답하지 않아요. 잠시 뒤 다시 해 주세요."}
        finally:
            self._asks.pop(n, None)

    async def lib_refresh(self) -> dict:
        """칼리와 같이 쓰는 목록을 새로 받음(디스코드에서 바꾼 것도 보이게). 목록을 열 때만 부름."""
        if "library" not in self.features:
            self._lib_changed()                             # 칼리 없이도 '최근'은 이 PC에서 방금 들은 곡까지 보이게
            return {"ok": False}
        gid = self.settings.get("guild_id") or (self.guilds[0]["id"] if self.guilds else "")
        res = await self._ask_karly("home", guild_id=str(gid))
        if res.get("ok"):
            self.remote.take(res)
            self._lib_changed("ok")
        elif self.lib_state == "loading":
            self._lib_changed("old" if res.get("reason") == "no_musicbot" else "offline")
        else:
            self._lib_changed()
        return {"ok": bool(res.get("ok")), "message": res.get("message", "")}

    async def lib_act(self, op: str, where: str = "", **d) -> dict:
        """목록 고치기. where: karly(디스코드와 같이) | pc(이 PC에만). 비우면 알맞은 쪽."""
        song = clean_song(d.get("song") or {}) if "song" in d else None
        if "song" in d and not song:
            return {"ok": False, "message": "담을 수 없는 곡이에요."}
        if op in ("recent_remove", "top_remove", "genre_remove", "days_remove"):         # 이 PC가 적어 둔 들은 곡
            url = (song or {}).get("url", "")
            ok = self.recent.remove(url) if op == "recent_remove" else self.days.remove(url) if op == "days_remove" else self.plays.remove(op, url)
            self._lib_changed()
            return {"ok": ok, "where": "pc", "message": "" if ok else "저장하지 못했어요. 디스크 공간을 확인해 주세요."}
        if op == "genre_move":
            url, name = (song or {}).get("url", ""), str(d.get("genre") or "").strip()
            if song_id(url) not in self.plays.rows or len(name) > 40:
                return {"ok": False, "message": "이 곡은 이제 장르 목록에 없어요."}
            more = {}
            if d.get("undo"):
                ok = self.plays.undo_singer()
            elif d.get("all"):
                ok, who, n = self.plays.move_singer(url, name)
                more = {"who": who, "n": n}
            else:
                ok = self.plays.move(url, name)
                more = {"along": self.plays.along}
            if ok and not name:
                self._genre_more.set()                      # 아직 안 물어본 곡이면 이제 물어봄
            self._lib_changed()
            return {**more, "ok": ok, "where": "pc", "message": "" if ok else "저장하지 못했어요. 디스크 공간을 확인해 주세요."}
        local = song is not None and "path" in song
        if op == "fav_move":
            return await self._move_fav(song, where)
        if op == "fav_add" and not where:
            return await self._add_fav(song)
        if not where:
            where = "pc" if local or self.lib_state in ("login", "old") else "karly"
        if where == "pc":
            try:
                made = self.pc_lists.act(op, {**d, "song": song})
            except ValueError as e:
                return {"ok": False, "message": str(e)}
            except OSError:
                self.pc_lists = PCLists()                   # 저장이 안 됐으면 저장돼 있던 모습으로
                self._lib_changed()
                return {"ok": False, "message": "저장하지 못했어요. 디스크 공간을 확인해 주세요."}
            self._lib_changed()
            self._mood_gone(op, where, d)
            return {"ok": True, "where": "pc", "created": made}
        if local:
            return {"ok": False, "message": "내 PC 파일은 칼리와 같이 쓰는 목록에 담을 수 없어요. '이 PC에서만' 목록에 담아 주세요."}
        if op not in ("fav_add", "fav_remove", "pl_create", "pl_edit", "pl_delete", "pl_add", "pl_remove", "pick_add", "pick_remove"):
            return {"ok": False, "message": "할 수 없는 일이에요."}
        if self.lib_state != "ok":
            return {"ok": False, "message": "지금은 칼리에 연결되어 있지 않아서 고칠 수 없어요."}
        send = {k: str(v) for k, v in d.items() if k in ("pl", "title", "desc")}
        if song:
            send.update(self._for_karly(song, op))
        res = await self._ask_karly(op, **send)
        if res.get("ok"):
            self.remote.take(res)
            self._lib_changed()
            self._mood_gone(op, where, d)
        return {"ok": bool(res.get("ok")), "where": "karly", "reason": res.get("reason", ""), "message": res.get("message", ""), "created": res.get("created")}

    # ---- 플레이리스트의 분위기(moods). 이 PC에만
    def _mood_gone(self, op: str, where: str, d: dict) -> None:
        """목록을 지우면 분위기도."""
        if op == "pl_delete" and self.moods.drop(f"{where}|{d.get('pl')}"):
            self.emit("moods", self.moods.public())

    def mood_set(self, home: str = "", bg: Optional[str] = None, accent: Optional[str] = None, own: Optional[bool] = None) -> dict:
        return self._mood(lambda: self.moods.set(home, bg, accent, own))

    def mood_picture(self, home: str, data: bytes, shade: float, own: bool) -> dict:
        return self._mood(lambda: self.moods.picture(home, data, shade, own))

    def mood_drop(self, home: str = "") -> dict:
        return self._mood(lambda: self.moods.drop(home))

    def _mood(self, do) -> dict:
        try:
            ok = do()
        except OSError as e:
            log.warning("mood failed: %s", type(e).__name__)
            ok = None
        self.emit("moods", self.moods.public())
        return {"ok": True} if ok else {"ok": False, "message": "저장하지 못했어요. 디스크 공간을 확인해 주세요." if ok is None else "쓸 수 없는 값이에요."}

    # ---- 하트: 칼리에 자리가 있으면 칼리에(디스코드에서도 보임), 꽉 찼거나 칼리가 못 받는 곡이거나 끊겼으면 이 PC에. 화면에서는 한 목록
    async def _add_fav(self, song: dict) -> dict:
        if any(same(x, song) for x in self._favs):          # 대답을 기다리는 사이에 또 누름
            return {"ok": False, "busy": True, "message": ""}
        self._favs.append(song)
        try:
            if "path" in song or self.lib_state != "ok":
                return await self.lib_act("fav_add", "pc", song=song)
            res = await self.lib_act("fav_add", "karly", song=song)
            why = res.get("reason")
            if res["ok"] or why not in ("full", "bad_link", "offline"):
                if why in ("duplicate", "timeout"):         # 담겼는지 모르거나 디스코드에서 이미 담음: 목록을 새로 받아서 하트를 맞춤
                    await self.lib_refresh()
                    if any(same(x, song) for x in self.remote.data["favorites"]):
                        return {"ok": True, "where": "karly", "message": ""}
                return res
            res = await self.lib_act("fav_add", "pc", song=song)
            if res["ok"] and why == "full" and not self.settings.get("fav_full_told"):       # 처음 넘친 때 한 번만 알림
                self.settings.update({"fav_full_told": True})
                res["full"] = True
            return res
        finally:
            self._favs = [x for x in self._favs if x is not song]

    async def _move_fav(self, song: Optional[dict], to: str) -> dict:
        """하트가 든 자리를 옮김. 새 자리에 담긴 것을 보고 나서 옛 자리에서 뺌: 가운데서 끊겨도 양쪽에 남을 뿐 잃지 않음."""
        if not song or to not in ("karly", "pc"):
            return {"ok": False, "message": "할 수 없는 일이에요."}
        there = self.remote.data["favorites"] if to == "karly" else self.pc_lists.favorites
        if not any(same(x, song) for x in there):
            res = await self.lib_act("fav_add", to, song=song)
            if not res["ok"] and res.get("reason") != "duplicate":
                return {**res, "message": "칼리의 즐겨찾기가 꽉 찼어요. 먼저 한 곡을 이 PC로 옮겨 주세요."} if res.get("reason") == "full" else res
        return {**await self.lib_act("fav_remove", "pc" if to == "karly" else "karly", song=song), "where": to}

    @staticmethod
    def _for_karly(song: dict, op: str) -> dict:
        artist, title = song["artist"], song["title"]
        return {"url": song["url"], "title": (f"{artist} - {title}" if artist and artist.casefold() not in title.casefold() and op.endswith("_add") else title)[:100]}

    async def lib_undo(self, no: int = 0) -> dict:
        """목록에서 마지막에 뺀 곡을 되돌림. no: 뺄 때 받은 번호(그 뒤에 또 뺐으면 엉뚱한 곡을 되돌리지 않음). 없으면 최근 목록의 것."""
        if no and (not self._gone or self._gone[0] != no):
            return {"ok": False, "message": "그 뒤에 다른 곡을 빼서, 이제는 되돌리지 못해요."}
        if no and self._bulk:
            return {"ok": False, "message": "아직 담는 중이에요. 끝난 뒤에 다시 해 주세요."}
        back, self._gone = self._gone if no else None, None
        try:
            left, why, end = await back[1]() if back else (0 if self.recent.undo() else -1, "", False)
        except ValueError as e:                             # 그사이 플레이리스트를 지움
            left, why, end = -1, str(e), False
        except OSError:
            self.pc_lists = PCLists()
            left, why, end = -1, "저장하지 못했어요. 디스크 공간을 확인해 주세요.", False
        self._lib_changed()
        if left:
            return {"ok": False, "message": f"{left}곡은 되돌리지 못했어요. {why}".strip() if left > 0 else f"되돌리지 못했어요. {why}".strip()}
        return {"ok": True, "message": "되돌렸어요. 뺐던 곡은 목록 맨 끝에 있어요." if end else "되돌렸어요."}

    async def _take_out(self, op: str, songs: list, where: str, pl: str) -> dict:
        """여러 곡을 목록에서 뺌. 되돌릴 일을 적어 두고 그 번호(undo)를 돌려줌. n: 뺀 수, left: 못 뺀 수와 그 까닭(why)."""
        bad = "저장하지 못했어요. 디스크 공간을 확인해 주세요."
        urls, n, left, why = [s["url"] for s in songs if "url" in s], len(songs), 0, ""
        if op == "recent_remove":
            n = len(self.recent.rows)
            if not self.recent.remove(*urls):
                return {"ok": False, "message": bad}
            n -= len(self.recent.rows)

            async def back():
                return 0 if self.recent.undo() else -1, "", False
        elif op in ("top_remove", "genre_remove"):
            gone = self.plays.take_out(op, urls)
            if gone is None:
                return {"ok": False, "message": bad}
            n = len(gone)

            async def back():
                return (0, "", False) if self.plays.put_back(op, gone) else (-1, bad, False)
        else:
            here, there, rest = [], [], []
            both, data = op == "fav_remove" and not where, self.remote.data
            try:
                if both or where == "pc":
                    here = self.pc_lists.take_out(songs, pl)
            except ValueError as e:
                return {"ok": False, "message": str(e)}
            except OSError:
                self.pc_lists = PCLists()                   # 저장이 안 됐으면 저장돼 있던 모습으로
                return {"ok": False, "message": bad}
            if both or where == "karly":
                have = data["favorites"] if op == "fav_remove" else next((p.get("songs") or [] for p in data["playlists"] if str(p.get("id")) == pl), [])
                todo = [y for y in (clean_song(x) for i, x in enumerate(have) if any(same(x, s) for s in songs) and not any(same(x, z) for z in have[:i])) if y]
                for i, s in enumerate(todo):                # 칼리는 한 번에 한 곡씩만 받음
                    if i:
                        await asyncio.sleep(BULK_GAP_S)
                    res = await self._to_karly(op, s, pl)
                    if not res.get("ok"):
                        rest, left, why = todo[i:], len(todo) - i, res.get("message") or ""
                        break
                    there.append(s)
                    self.emit("bulk", {"done": len(there), "total": len(todo), "out": True})
            n = sum(any(same(x, s) for x in [g for _, g in here] + there) and not any(same(x, s) for x in rest) for s in songs)
            if not here and not there and left:
                return {"ok": False, "message": why or "칼리가 대답하지 않아요. 잠시 뒤 다시 해 주세요."}

            async def back():
                lost = self.pc_lists.put_back(here, pl) if here else 0
                if not there:
                    return lost, "자리가 없어요.", False
                self._bulk = True
                try:
                    _, _, no, reason = await self._bulk_karly(op.replace("remove", "add"), there, pl)
                finally:
                    self._bulk = False
                return lost + no, reason, True
        if not n and not left:                              # 이미 없던 곡: 앞에 뺀 것을 되돌릴 수 있게 둠
            return {"ok": True, "undo": 0, "n": 0, "left": 0, "why": ""}
        self._gone_no += 1
        self._gone = self._gone_no, back
        return {"ok": True, "undo": self._gone_no, "n": n, "left": left, "why": why}

    async def _to_karly(self, op: str, song: dict, pl: str) -> dict:
        """칼리의 목록에 한 곡을 담거나 뺌. 다른 창에서도 고치는 중이면 조금 쉬었다 한 번 더."""
        if self.lib_state != "ok":
            return {"ok": False, "reason": "offline", "message": "칼리에 연결되어 있지 않아요."}
        ask = {**self._for_karly(song, op), **({"pl": pl} if op.startswith("pl_") else {})}
        res = await self._ask_karly(op, **ask)
        if res.get("reason") == "too_fast":
            await asyncio.sleep(BULK_GAP_S * 8)
            res = await self._ask_karly(op, **ask)
        if res.get("ok"):
            self.remote.take(res)
        return res

    async def lib_bulk(self, op: str, songs: list, where: str = "", pl: str = "") -> dict:
        """고른 여러 곡을 한 번에. op: fav_add | pl_add, 빼기는 GO_OUT(lib_undo로 되돌림). 못 담은 곡이 있으면 몇 곡인지 알려 줌."""
        most = LIB_BULK if op not in GO_OUT else LIB_SONGS * 2
        over = max(0, len(songs or []) - most)
        songs = [s for s in (clean_song(x) for x in list(songs or [])[:most]) if s]
        if op not in ("fav_add", "pl_add", *GO_OUT) or not songs:
            return {"ok": False, "message": "할 수 없는 일이에요."}
        if self._bulk and op not in GO_OUT[:3]:
            return {"ok": False, "message": "아직 담는 중이에요. 끝난 뒤에 다시 해 주세요."}
        if op in GO_OUT:
            slow, self._bulk = self._bulk, True
            try:
                return await self._take_out(op, songs, where, str(pl))
            finally:
                self._bulk = slow
                self._lib_changed()
        hearts = op == "fav_add" and not where
        where = where or ("pc" if self.lib_state in ("login", "old") else "karly")
        self._bulk = True
        try:
            added, already, left, why = await self._bulk_favs(songs) if hearts else self._bulk_pc(op, songs, pl) if where == "pc" else await self._bulk_karly(op, songs, pl)
        finally:
            self._bulk = False
            self._lib_changed()
        if over:
            left, why = left + over, why or f"한 번에 {LIB_BULK}곡까지예요."
        say = [f"{added}곡을 담았어요." if added else "", (f"{already}곡은 이미 있어요." if added or left else "모두 이미 있는 곡이에요.") if already else "",
               f"{left}곡은 못 담았어요. {why}" if left else ""]
        return {"ok": bool(added or not left), "where": where, "added": added, "already": already, "left": left, "message": " ".join(x for x in say if x).strip()}

    def _bulk_pc(self, op: str, songs: list, pl: str) -> tuple[int, int, int, str]:
        try:
            added, already, left = self.pc_lists.add_many(songs, str(pl) if op == "pl_add" else "")
            return added, already, left, f"한 목록에 {PC_SONGS if op == 'pl_add' else KEEP_FAVS}곡까지예요."
        except ValueError as e:
            return 0, 0, len(songs), str(e)
        except OSError:
            self.pc_lists = PCLists()                       # 저장이 안 됐으면 저장돼 있던 모습으로
            return 0, 0, len(songs), "저장하지 못했어요. 디스크 공간을 확인해 주세요."

    async def _bulk_favs(self, songs: list) -> tuple[int, int, int, str]:
        """고른 곡에 한꺼번에 하트. 칼리에 자리가 있는 만큼은 칼리에, 나머지는 이 PC에."""
        have = self.remote.data["favorites"] + self.pc_lists.favorites
        todo = [s for i, s in enumerate(songs) if not any(same(x, s) for x in have) and not any(same(x, s) for x in songs[:i])]
        added, already, rest = 0, len(songs) - len(todo), []
        for i, s in enumerate(todo):
            if "path" in s or self.lib_state != "ok":
                rest.append(s)
                continue
            if i:
                await asyncio.sleep(BULK_GAP_S)
            res = await self._ask_karly("fav_add", **self._for_karly(s, "fav_add"))
            if res.get("reason") == "too_fast":             # 다른 창에서도 고치는 중
                await asyncio.sleep(BULK_GAP_S * 8)
                res = await self._ask_karly("fav_add", **self._for_karly(s, "fav_add"))
            why = res.get("reason")
            if res.get("ok"):
                added += 1
                self.remote.take(res)
                self.emit("bulk", {"done": added, "total": len(todo)})
            elif why == "duplicate":
                already += 1
            elif why in ("bad_link", "refused"):
                rest.append(s)
            elif why in ("full", "offline"):
                rest += todo[i:]
                break
            else:                                           # 담겼는지 모름: 두 번 담지 않게 여기서 멈춤
                more, dup, left, no = self._bulk_pc("fav_add", rest, "") if rest else (0, 0, 0, "")
                return added + more, already + dup, left + len(todo) - i, res.get("message") or no
        more, dup, left, no = self._bulk_pc("fav_add", rest, "") if rest else (0, 0, 0, "")
        return added + more, already + dup, left, no

    async def _bulk_karly(self, op: str, songs: list, pl: str) -> tuple[int, int, int, str]:
        """칼리는 한 번에 한 곡씩만 받음. 이미 있는 곡은 안 보내고, 천천히 보내고, 꽉 찼거나 끊기면 거기서 멈춤."""
        data = self.remote.data
        have = data["favorites"] if op == "fav_add" else next((p.get("songs") or [] for p in data["playlists"] if str(p.get("id")) == str(pl)), [])
        todo = [s for i, s in enumerate(songs) if "url" in s and not any(same(x, s) for x in have) and not any(same(x, s) for x in songs[:i])]
        added, bad = 0, sum("url" not in s for s in songs)
        already, why = len(songs) - len(todo) - bad, "내 PC 파일은 '이 PC에서만' 목록에 담을 수 있어요." if bad else ""
        for i, s in enumerate(todo):
            if i:
                await asyncio.sleep(BULK_GAP_S)
            if self.lib_state != "ok":
                return added, already, bad + len(todo) - i, "칼리에 연결되어 있지 않아요."
            ask = {**self._for_karly(s, op), **({"pl": str(pl)} if op == "pl_add" else {})}
            res = await self._ask_karly(op, **ask)
            if res.get("reason") == "too_fast":             # 다른 창에서도 고치는 중
                await asyncio.sleep(BULK_GAP_S * 8)
                res = await self._ask_karly(op, **ask)
            if res.get("ok"):
                added += 1
                self.remote.take(res)
                self.emit("bulk", {"done": added + bad, "total": len(todo)})
            elif res.get("reason") == "duplicate":
                already += 1
            elif res.get("reason") in ("bad_link", "refused"):
                bad, why = bad + 1, res.get("message", "")
            else:
                return added, already, bad + len(todo) - i, res.get("message") or ""
        return added, already, bad, why

    async def lib_play(self, songs: list, mode: str = "play", home: str = "") -> dict:
        """목록의 곡을 대기열에. mode: play(첫 곡부터 바로) | next(지금 곡 바로 다음에) | queue(뒤에 넣기만)."""
        tracks, missing = [], 0
        for s in (clean_song(x) for x in list(songs or [])[:LIB_SONGS]):
            if s and "path" in s:
                if os.path.isfile(s["path"]):
                    tracks.append(await asyncio.to_thread(media.probe_file, s["path"]))
                else:
                    missing += 1
            elif s:
                tracks.append(track_of(s))
        if not tracks:
            return {"ok": False, "message": "파일이 없어졌어요. 옮겼으면 다시 담아 주세요." if missing else "틀 곡이 없어요."}
        for t in tracks:
            t.home = home_ok(home)
        asyncio.ensure_future(self._add(tracks, mode == "play", mode == "next"))       # 음원을 여는 동안 화면을 붙잡지 않음
        return {"ok": True, "added": len(tracks), "missing": missing}

    async def lib_genre(self, name: str) -> dict:
        """장르 버튼: 칼리가 모아 둔 곡에서 골라 대기열에. 듣는 중이 아니면 바로 틂."""
        self._busy("칼리가 곡을 고르는 중…")
        try:
            res = await self._ask_karly("genre", GENRE_WAIT_S, name=str(name))
        finally:
            self._busy("")
        if not res.get("ok"):
            return {"ok": False, "message": res.get("message") or "곡을 고르지 못했어요."}
        idle = not self.player.playing and not self.together and not self.preparing
        return await self.lib_play(res.get("songs") or [], "play" if idle else "queue")

    # ---------------------------------------------------------------- MP3로 저장 (mp3.py가 없으면 안 됨)
    async def save_mp3(self) -> dict:
        """지금 곡을 MP3 파일로. 설정에서 켜야 됨. 한 번에 하나씩, 듣는 것은 그대로."""
        t = self.now_track
        if mp3 is None or not self.settings.get("mp3"):
            return {"ok": False, "message": "설정에서 'MP3로 저장'을 먼저 켜 주세요."}
        if not t:
            return {"ok": False, "message": "지금 듣는 곡이 없어요."}
        if self._mp3_stop:
            return {"ok": False, "message": "다른 곡을 저장하는 중이에요."}
        self._mp3_stop = stop = threading.Event()
        self.emit("mp3", {"busy": True, "text": "MP3로 저장하는 중…"})
        try:
            if not await asyncio.to_thread(mp3.can_encode):
                return {"ok": False, "message": "이 앱에 든 ffmpeg는 MP3를 만들지 못해요."}
            path = await asyncio.to_thread(mp3.save, t, mp3.folder(self.settings.get("music_dir")), self.images.path_of(t.cover) if t.cover else None,
                                           stop, lambda s: self.emit("mp3", {"busy": True, "text": s}))
            return {"ok": True, "message": f"저장했어요: {path.name} ({path.parent.name} 폴더)", "path": str(path)}
        except mp3.Stopped:
            return {"ok": False, "message": "저장을 그만뒀어요."}
        except ValueError as e:
            return {"ok": False, "message": str(e)}
        except Exception as e:
            log.warning("mp3 failed: %s: %s", type(e).__name__, media.clean_error(e))
            return {"ok": False, "message": "저장하지 못했어요." if not stop.is_set() else "저장을 그만뒀어요."}
        finally:
            self._mp3_stop = None
            self.emit("mp3", {"busy": False, "text": ""})

    def stop_mp3(self) -> dict:
        if self._mp3_stop:
            self._mp3_stop.set()
        return {"ok": True}

    # ---------------------------------------------------------------- 음악 도구 (tools.py가 없으면 안 됨)
    async def tools_do(self, what: str = "", **args) -> dict:
        """화면의 음악 도구에서 온 일. 이 PC의 파일만 다루고, 다른 사람이 보낸 것이 이 길로 들어오는 일은 없음."""
        t = self.tools
        if t is None or what not in TOOL_JOBS:
            return {"ok": False}
        if what == "dropped":                               # 놓은 파일의 자리는 창이 따로 알려 줌: 다 올 때까지 잠깐 기다림
            want, got = max(1, min(int(args.get("n") or 1), 2000)), []
            for _ in range(30):
                got += tools.dropped()
                if len(got) >= want:
                    break
                await asyncio.sleep(0.05)
            return {"ok": bool(got), "paths": got, "message": "" if got else "놓은 파일을 받지 못했어요. 파일 고르기를 눌러 주세요."}
        res = getattr(t, what)(**args)
        return await res if asyncio.iscoroutine(res) else res

    # ---------------------------------------------------------------- 공유: 링크 복사
    def share_link(self, song: Optional[dict] = None) -> dict:
        """복사할 글. song이 없으면 지금 듣는 곡, 있으면 그 곡(목록의 줄, 채팅의 카드)."""
        s = clean_song(song) if song else None
        t = (track_of(s) if "url" in s else Track(s["title"], s["artist"])) if s else None if song else self.now_track
        if not t:
            return {"ok": False, "message": "복사할 수 없는 곡이에요." if song else "지금 듣는 곡이 없어요."}
        text = media.link_for(t, self.settings.get("share_link_template"))
        return {"ok": True, "text": text, "has_link": bool(t.page_url),
                "note": "" if t.page_url else "내 PC에만 있는 곡이라 링크가 없어서 곡 이름만 복사해요."}

    # ---------------------------------------------------------------- 공유: 칼리로 다 같이 듣기
    async def check_share(self, guild_id: str) -> dict:
        guild_id = str(guild_id or "").strip()
        if not guild_id.isdigit():
            return {"ok": False, "reason": "no_guild", "message": "서버를 골라 주세요."}
        if "share_check" not in self.features:
            return {"ok": None, "message": "칼리 쪽 접속구가 미리 확인을 지원하지 않아요. 누르면 바로 확인해요."}
        fut = self.loop.create_future()
        self.share_checks[guild_id] = {"future": fut}
        if not await self.gate.send({"type": "share_check", "guild_id": guild_id}):
            return {"ok": False, "reason": "offline", "message": "칼리에 연결되어 있지 않아요."}
        try:
            res = await asyncio.wait_for(fut, 8)
        except asyncio.TimeoutError:
            return {"ok": None, "message": "칼리가 대답하지 않아요."}
        res["message"] = "" if res.get("ok") else SHARE_REASONS.get(res.get("reason"), "지금은 칼리로 재생할 수 없어요.")
        return res

    async def start_together(self, guild_id: str) -> dict:
        guild_id = str(guild_id or "").strip()
        if self.party.role:
            return {"ok": False, "message": "고른 사람과 같이 듣는 중이에요. 먼저 같이 듣기를 끝내 주세요."}
        if self.video.on:
            return {"ok": False, "message": "영상을 보는 중이에요. 통화방에는 음악만 나가요. 먼저 음악으로 돌아가 주세요."}
        if not self.current:
            return {"ok": False, "message": "먼저 곡을 골라 주세요."}
        if not guild_id.isdigit():
            return {"ok": False, "message": "서버를 골라 주세요."}
        if not self.vault.get():
            return {"ok": False, "message": "먼저 로그인해 주세요."}
        if self.together and self.together.get("run"):
            await self._stop_run(self.together["run"], handoff=False)
        self.sing.leave()                           # 마이크부터 닫음: 목소리는 통화방에 절대 안 나감
        self.settings.update({"guild_id": guild_id})
        name = next((g["name"] for g in self.guilds if g["id"] == guild_id), guild_id)
        self.together = {"guild_id": guild_id, "guild_name": name, "message": ""}
        await self.party.unask_all()
        self._prep_gen = getattr(self, "_prep_gen", 0) + 1      # 혼자 듣기를 준비 중이었으면 그만둠
        self.preparing = ""
        start = self.player.position_ms if self.player.track is self.current else 0
        self.player.stop()                          # 두 번 들리지 않게. 내 PC에서도 듣기를 켰으면 통화방에서 소리가 날 때 같이 시작함(along.py)
        if not self.rooms.on:                       # 서버별 채팅방이 있으면 이미 들어가 있음
            await self.join_chat(guild_id)
        await self._share_current(start)
        self.carry.tell()
        return {"ok": True}

    async def rest_take(self) -> dict:
        return await self.carry.take()

    async def rest_end(self) -> dict:
        return await self.carry.end()

    async def rest_keep(self) -> dict:
        return self.carry.keep()

    async def _fallback_for(self, t: Track) -> tuple[Optional[str], str]:
        """칼리가 이어받을 때 쓸 대체 링크. 링크 곡은 원래 링크, 내 PC 곡은 올리기나 같은 곡 찾기."""
        if t.kind == "web":
            if (page := link_in(t.page_url, FALLBACK_SITES)):
                return page, ""
            return None, "끊기면 칼리가 이 곡을 이어서 틀 수 없어요(칼리는 유튜브와 사운드클라우드 같은 음악 사이트만 직접 열어요)."
        if self.settings.get("upload_local") and os.path.isfile(t.src) and os.path.getsize(t.src) <= MAX_UPLOAD:
            self._busy("칼리에 파일을 미리 올리는 중… (끊겨도 칼리가 이어서 틀 수 있게)")
            try:
                fb, err = await self.gate.upload(t.src, self.vault.get() or "")
            finally:
                self._busy("")
            if fb:
                return fb, ""
            note = err
        else:
            note = "파일이 100MB보다 커서 칼리에 올리지 않았어요." if self.settings.get("upload_local") else ""
        if self.settings.get("fallback_search"):
            url = await asyncio.to_thread(media.find_fallback, t)
            if url:
                return url, ""
        return None, (note + " " if note else "") + "끊기면 칼리가 이 곡을 이어서 틀 수 없어요(다음 곡으로 넘어가요)."

    async def _share_current(self, start_ms: int = 0, follows: bool = False) -> None:
        t = self.current
        if not t or not self.together or self.access.shut:
            return
        self.order.heard(t)
        self._started = time.monotonic()
        old = self.together.get("run")
        if old and old.phase in ("starting", "queued", "live", "paused"):
            await self._stop_run(old, handoff=False)
        elif old and old.phase == "karly":                  # 칼리가 틀고 있는 것은 두고 연결만 정리
            old.replaced = True
            await old.leave()
        if not follows:
            self.along.stop()                               # 저절로 끝난 곡은 마지막 소리까지. 넘긴 곡은 통화방처럼 바로 끊음
        self._prep_gen = gen = getattr(self, "_prep_gen", 0) + 1
        if t.kind == "web" and not t.found_at:              # 목록에서 온 곡: 열리는지부터 봄(칼리에게 못 여는 곡을 알리지 않게)
            self._busy("음원을 준비하는 중…")
            try:
                await self._make_ready(t, self._say_wait)
            except Exception as e:
                log.info("share: song not opened: %s %s", type(e).__name__, media.clean_error(e))
                text = media.WHY_TEXT[media.why(e)]
                if gen == self._prep_gen and self.together and self.current is t and not self._skip_unopened(t, text):
                    await self._end_together(f"{text} 서버 재생을 끝냈어요.")
                return
            finally:
                if gen == self._prep_gen:
                    self._busy("")
            if gen != self._prep_gen or not self.together or self.current is not t:
                return
        self._song_started(t, start_ms)
        fallback, note = await self._fallback_for(t)
        if not self.together:
            return
        self.together["message"] = note

        async def prepare(track: Track) -> Track:
            if track.kind != "web":
                return track
            if not media.is_fresh(track):
                self._busy("음원을 준비하는 중…")
            try:
                await self._make_ready(track, self._say_wait)
                return track
            finally:
                self._busy("")
        run = ShareRun(self.settings.get("gate_url"), self.settings.get("pin"), self.vault.get() or "", t,
                       self.together["guild_id"], start_ms, fallback, self._on_share, prepare=prepare,
                       fade_ms=media.fade_ms(self.settings.get("fade_s"), t, speed=self.player.speed), fade_in=follows,
                       speed=self.player.speed, keep_pitch=self.player.keep_pitch)
        self.together["run"] = run
        run.on_load = lambda pos: self.along.load(run, pos)
        run.on_begin = lambda pos, when: self.along.begin(run, pos, when)
        run.on_tell = lambda pos, when: self.along.tell(run, pos, when)
        run.start()
        asyncio.create_task(self._after_run(run))
        self.emit("together", self._together_public())

    async def _stop_run(self, run: ShareRun, handoff: bool) -> None:
        run.replaced = True                          # 앱이 직접 멈춘 곡: 뒤처리는 멈춘 쪽이 함(_after_run이 또 끝내지 않게)
        await (run.handoff() if handoff else run.stop())
        try:
            await asyncio.wait_for(run.wait(), 3)
        except asyncio.TimeoutError:
            if run.task:
                run.task.cancel()

    def _on_share(self, kind: str, data: dict) -> None:
        was, self.share_state = self.share_state.get("phase"), data
        run = self.together.get("run") if self.together else None
        if data.get("phase") == "karly" and run and run.phase == "karly" and not run.replaced and "take_back" in self.features:
            self.together.update(can_resend=True, message=BACK_TEXT)
        self.along.look()
        self.emit("together", self._together_public())
        if data.get("phase") == "karly" and data.get("now", {}).get("by") == "karly":
            self.emit("toast", {"text": "칼리가 이 곡을 이어서 직접 틀어요."})
            if data["now"].get("reason") == "timeout" and self.together and self.together.get("can_resend") and time.monotonic() - self._back_at > BACK_REST_S:
                self._back_at = time.monotonic()
                asyncio.ensure_future(self._come_back(run))
        if data.get("phase") != was:
            self._tell_next()

    async def _come_back(self, run: ShareRun) -> None:
        """소식이 잠깐 늦어서 칼리가 이어받았을 뿐 아직 이어져 있음: 사람이 누르지 않아도 그 자리부터 되가져옴."""
        await asyncio.sleep(BACK_WAIT_S)
        if self.together and self.together.get("run") is run and run.phase == "karly" and not run.cut_off and not run.replaced:
            await self.resend()

    async def _after_run(self, run: ShareRun) -> None:
        """한 곡이 끝났을 때: 끝까지 들었거나 스킵이면 다음 곡을 다시 내 PC에서 송출."""
        await run.wait()
        if run.replaced or not self.together or self.together.get("run") is not run:
            return
        if run.phase == "finished" and run.unopened:        # 새 주소로도 못 연 곡: 까닭을 말하고 다음 곡으로
            media.forget_address(run.track)
            if not self._skip_unopened(run.track, run.unopened):
                await self._end_together(f"{run.unopened} 서버 재생을 끝냈어요.")
        elif run.phase == "finished" and run.end_reason in ("finished", "skipped"):
            self._open_fails = 0
            self.together["played"] = True
            await self._breathe()
            if run.replaced or not self.together or self.together.get("run") is not run:
                return                                      # 쉬는 사이 다른 걸 눌렀음
            i = self.order.after(auto=run.end_reason == "finished", was=run.track)
            if i is None:
                more = await self._more_related()
                if run.replaced or not self.together or self.together.get("run") is not run:
                    return                                  # 찾는 사이 다른 걸 눌렀음: 못 찾았어도 새 송출을 끝내지 않음
                i = self.order.after(auto=run.end_reason == "finished", was=run.track) if more else None
            if i is not None:
                await self._go(i, follows=run.end_reason == "finished")
            else:
                await self._end_together("대기열의 곡을 다 틀었어요.", rewind=True)
        elif run.phase == "finished" and run.end_reason in ("stopped", "stopped_by_app"):
            await self._end_together("서버 재생을 끝냈어요." if run.end_reason == "stopped_by_app"
                                     else stop_text(run.ended, str(self.me.get("user_id") or "")), resume_local=False)
        elif run.phase == "denied":
            left = run.code == "not_in_voice" and self.together.get("played")      # 앞 곡까지는 나왔음
            await self._end_together("내가 통화방에 없어서 서버 재생이 끝났어요." if left else run.reason, keep_message=True)
        elif run.phase == "karly":
            self.together["message"] = BACK_TEXT if "take_back" in self.features else "칼리가 지금 곡을 이어서 틀고 있어요. 다음 곡을 다시 내 PC에서 송출할 수 있어요."
            self.together["can_resend"] = True
            self.emit("together", self._together_public())
            self._tell_next()
        elif run.phase == "error":
            run.track.found_at = 0.0                        # 다시 송출하면 주소를 새로 찾음
            self.together["message"] = run.reason
            self.together["can_resend"] = True
            self.emit("together", self._together_public())
            self._tell_next()

    async def resend(self) -> dict:
        """끊긴 뒤 '다시 송출하기'. 칼리가 아직 그 곡을 틀고 있으면 지금 나오는 자리부터 되가져오고(옛 접속구면 그 뒤에 줄을 섬),
        다 틀었을 시간이면 다음 곡부터."""
        if not self.together:
            return {"ok": False}
        self.together.pop("can_resend", None)
        run = self.together.get("run")
        if run and run.cut_off and (it := self.carry.item(self.together["guild_id"])) and it.get("started"):      # 칼리가 벌써 다음 곡으로 넘어감: 틀던 곡부터 이어받음
            return await self.carry.take(self.together["guild_id"])
        same = run and run.track is self.current and not run.over
        if same and (run.phase == "error" and run.end_reason == "" or run.phase == "karly" and "take_back" in self.features):
            await self._share_current(run.played_ms)         # 연결만 끊겼던 곡이면 그 자리부터
        elif (i := self.order.after(auto=False, was=run.track if run else None)) is not None:
            await self._go(i)
        else:
            await self._end_together("다음 곡이 없어요.")
        return {"ok": True}

    async def _hand(self, run: ShareRun, rest: bool = True) -> dict:
        """칼리에게 넘김. rest: 남은 대기열까지. 칼리가 아직 모르는 다음 곡이 있으면 먼저 알림."""
        c = (self.carry.count() if rest else None) or {"songs": 0}
        if c["songs"]:
            new = self._next_songs()
            if new != self._told_next and await self.gate.send({"type": "queue_next", **new}):
                self._told_next = new
                await asyncio.sleep(0.15)                    # 다른 연결로 가는 말이라, 넘기기보다 먼저 닿게
        await run.handoff(bool(c["songs"]))
        return c

    async def handoff(self, rest: bool = True) -> dict:
        """칼리에게 넘기기: 칼리가 지금 자리부터 직접 틀고, 내 PC는 송출을 멈춤. rest: 남은 곡까지."""
        run = self.together.get("run") if self.together else None
        if run and run.phase in ("live", "paused"):
            if not run.fallback and not (rest and (self.carry.count() or {}).get("songs")):
                return {"ok": False, "message": "이 곡은 대체 링크가 없어서 칼리가 이어서 틀 수 없어요."}
            n = (await self._hand(run, rest is not False))["songs"]
            await self._end_together(f"칼리에게 넘겼어요. 칼리가 {'이 곡과 ' if run.fallback else ''}남은 {n}곡을 이어서 틀어요." if n
                                     else "칼리에게 넘겼어요. 칼리가 이 곡을 마저 틀어요.", resume_local=False)
            return {"ok": True}
        return {"ok": False}

    async def stop_together(self, resume_local: bool = True) -> dict:
        """서버 재생 끝내기: 통화방은 멈추고, 듣던 자리부터 내 PC에서 이어서 들음.
        일시정지였거나 설정에서 이어 듣기를 껐으면 그 자리에 멈춘 채로(재생을 누르면 그 자리부터)."""
        run = self.together.get("run") if self.together else None
        playing = bool(run) and run.phase in ("starting", "queued", "live")
        text = "서버 재생을 끝냈어요."
        if run and run.phase == "queued" and "take_back" in self.features:
            text = "내 차례만 뺐어요. 통화방에서 나오던 음악은 그대로 나와요."
        if run and (run.phase in ("starting", "queued", "live", "paused") or run.phase == "karly" and not run.cut_off):
            await self._stop_run(run, handoff=False)
        elif run and (self.carry.item(self.together["guild_id"]) or run.fallback and run.phase in ("karly", "error") and not run.over):      # 앱은 끊겼고 칼리가 이어서 트는 중
            if not ("take_back" in self.features and await self.gate.send({"type": "share_stop", "guild_id": self.together["guild_id"]})):
                text = "내 PC에서는 끝냈어요. 칼리가 이어서 트는 곡은 디스코드에서 정지를 누르면 멈춰요."
        keep = resume_local and playing and self.settings.get("resume_after_share")
        if resume_local and not keep:
            self.player.stop()                       # 멈춰 있기: 공유 중에 내 PC에서도 듣고 있었어도 같이 멈춤
        await self._end_together(text, resume_local=keep)
        return {"ok": True}

    async def _end_together(self, message: str, resume_local: bool = False, keep_message: bool = False,
                            rewind: bool = False) -> None:
        if not self.together:                        # 이미 끝남: 다시 하면 듣던 자리가 처음으로 돌아가 버림
            return
        pos = self.together["run"].played_ms if self.together.get("run") and not rewind else 0
        self.together = None
        self.along.stop()
        self._tell_next()
        self.emit("together", None)
        self.carry.tell()
        self.emit("toast", {"text": message})
        if resume_local and self.current:
            await self._play_local(self.current, pos)
        elif self.current:
            self.player.park(self.current, pos)             # 다시 재생 누르면 그 자리부터
            self.emit("player", self._player_state())

    # ---------------------------------------------------------------- 칼리 연결 이벤트
    def _on_gate_event(self, kind: str, data: dict) -> None:
        if kind == "conn":
            self.conn = data
            if data.get("state") in ("update_required",):
                self.update["required"] = True
                self.updater.told(data.get("latest"), data.get("download"))
            self.emit("conn", data)
            self.access.saw(data)
            if data.get("state") == "denied" and data.get("why") == "not_member":
                self._left()
            if data.get("state") != "online":
                self.party.offline()
                self.carry.offline()
                for fut in self._asks.values():             # 끊겼으면 기다리지 않게
                    if not fut.done():
                        fut.set_result({"ok": False, "reason": "offline", "message": "칼리와 연결이 끊겼어요."})
                want = "login" if not self.vault.get() else "old" if self.lib_state == "old" else "offline"
                if want != self.lib_state:
                    self._lib_changed(want)
        elif kind == "hello":
            self.me = {"user_id": data.get("user_id"), "name": data.get("name"), "avatar": data.get("avatar"),
                       "days_left": data.get("days_left"),
                       "img": self.images.local_name(data.get("avatar") or "")}
            self.features = list(data.get("features") or [])
            self._told_next = {"songs": []}           # 새 연결: 칼리는 아무것도 모름
            self._tell_next()
            self.guilds = list(data.get("guilds") or [])
            self.access.confirmed()
            if updater.newer(data.get("latest_app")):
                self.updater.told(data.get("latest_app"), data.get("download"))
            self.emit("me", {"me": self.me, "guilds": self.guilds, "features": self.features})
            self.rooms.online()                       # 'here'가 먼저 가야 같이 듣기를 이어서 할 수 있음
            asyncio.ensure_future(self._party_online())
            if "library" in self.features:
                self._lib_changed("ok" if self.lib_state == "ok" else "loading")
                asyncio.ensure_future(self.lib_refresh())
            else:
                self._lib_changed("old")
            asyncio.ensure_future(self._cache_people([self.me] + [{"avatar": g.get("icon")} for g in self.guilds]))
        elif kind == "login_expired":
            self.vault.delete()                       # 저장한 토큰을 지우고 로그인 화면으로
            self.me = {}
            self.party._finish("")
            self.rooms.forget()
            self._lib_changed("login")
            self.emit("me", {"me": {}, "guilds": [], "features": []})
        elif kind == "gate":
            self._on_gate_msg(data)

    def _on_gate_msg(self, d: dict) -> None:
        kind = d.get("type")
        if self.party.on_msg(d) or self.rooms.on_msg(d) or self.carry.on_msg(d):
            return
        if kind == "lib":
            fut = self._asks.get(d.get("id"))
            if fut and not fut.done():
                fut.set_result(d)
        elif kind == "share_check":
            pending = self.share_checks.pop(str(d.get("guild_id")), None)
            if pending and not pending["future"].done():
                pending["future"].set_result(dict(d))
        elif kind == "chat_joined":
            self.chat.update(guild_id=d.get("guild_id"), joined=True, muted_until=d.get("muted_until"),
                             listeners=list(d.get("listeners") or []), emojis=list(d.get("emojis") or []), notice="")
            self.emit("chat", self._chat_public())
            asyncio.ensure_future(self._cache_people(self.chat["listeners"]))
            asyncio.ensure_future(self._cache_emojis(self.chat["emojis"]))
        elif kind == "chat_join_denied":
            self.chat.update(joined=False, notice=SHARE_REASONS.get(d.get("reason"), "채팅방에 들어가지 못했어요.")
                             if d.get("reason") != "not_in_voice" else "통화방에 들어가면 같이 듣는 사람과 채팅할 수 있어요.")
            self.emit("chat", self._chat_public())
        elif kind == "chat":
            m = {"id": d.get("id"), "user_id": d.get("user_id"), "name": d.get("name") or f"멤버 {str(d.get('user_id'))[-4:]}",
                 "avatar": d.get("avatar"), "text": d.get("text", ""), "at": d.get("at") or int(time.time()),
                 "mine": str(d.get("user_id")) == str(self.me.get("user_id"))}
            self._decorate_msg(m)
            self.chat["messages"].append(m)
            self.emit("chat_msg", m)
            self.chimer.got(m)
            asyncio.ensure_future(self._cache_people([m]))
            self._cache_msg_emojis(m)
            link = first_link(m["text"])
            if link and self.settings.get("link_previews"):
                asyncio.ensure_future(self._preview(m, link))
        elif kind == "chat_denied":
            text = "너무 빨라요. 잠깐 뒤에 보내 주세요." if d.get("reason") == "too_fast" else "채팅이 잠시 막혀 있어요."
            if d.get("reason") == "muted":
                self.chat["muted_until"] = d.get("until")
            self.emit("toast", {"text": text})
            self.emit("chat", self._chat_public())
        elif kind == "chat_muted":
            self.chat["muted_until"] = d.get("until")
            self.emit("chat", self._chat_public())
        elif kind == "chat_report_ok":
            self.emit("toast", {"text": "신고했어요. 관리자에게 그 메시지만 전달돼요."})
        elif kind == "chat_report_failed":
            self.emit("toast", {"text": "10분이 지난 메시지는 신고할 수 없어요."})
        elif kind == "listeners":
            if str(d.get("guild_id")) == str(self.chat.get("guild_id")):
                self.chat["listeners"] = list(d.get("people") or [])
                self.emit("chat", self._chat_public())
                asyncio.ensure_future(self._cache_people(self.chat["listeners"]))

    # ---------------------------------------------------------------- 쓸 수 있는 사람인지 (access.py)
    def close_up(self) -> None:
        """더는 쓸 수 없게 됨(막힘, 로그인 풀림, 너무 오래 확인 못 함): 소리와 공유를 끝내고 칼리에게 받은 것을 치움. 대기열은 그대로."""
        self._prep_gen = getattr(self, "_prep_gen", 0) + 1
        self.preparing = ""
        self._busy("")
        self.stop_mp3()
        if self.tools:
            self.tools.stop()
            self.tools.hush()
        self.party._finish("")
        self.video.leave()
        self.sing.leave()
        cur, p = self.current, self.player
        pos = p.position_ms if p.track is cur and not p.at_end else 0
        p.stop()
        if cur:
            p.park(cur, pos)
        if self.together:
            asyncio.ensure_future(self.stop_together(resume_local=False))
        if self.access.state != "offline":                  # 확인만 못 한 것이면 다시 이어질 때 그대로 씀
            self.me, self.guilds, self.features = {}, [], []
            self.remote.forget()
            self.rooms.forget()
            self.chat.update(guild_id=None, joined=False, listeners=[], emojis=[])
            self.chat["messages"].clear()
            self.emit("me", {"me": {}, "guilds": [], "features": []})
            self.emit("chat", self._chat_public())
        self._player_changed()

    async def recheck(self) -> dict:
        """'다시 확인' 버튼."""
        self.gate.reconnect()
        self.gate.start()
        for i in range(100):
            await asyncio.sleep(0.1)
            if i > 3 and self.conn.get("state") != "connecting":
                break
        why = ""
        if self.conn.get("state") in ("offline", "connecting"):      # 주소가 바뀌었을 수 있음
            was, why = self.settings.get("gate_url"), await self.find_karly()
            if was != self.settings.get("gate_url"):
                for i in range(100):
                    await asyncio.sleep(0.1)
                    if self.access.open and self.conn.get("state") == "online":
                        break
        on = self.conn.get("state") == "online"
        return {"ok": self.access.open, "online": on, "message": "" if self.access.open and on else why or "아직 그대로예요. 잠시 뒤 다시 해 주세요."}

    def watch_again(self) -> None:
        """쓸 수 있게 되거나 막히면 디스코드 감시도 맞춤."""
        if self.autostart and self.window_up:
            self.loop.run_in_executor(None, self.apply_discord_start)

    async def _party_online(self) -> None:
        await self.rooms.here()
        self.showing.online()
        self.party.online()

    def _cache_msg_emojis(self, m: dict) -> None:
        """다른 서버 이모지도 받는 내 앱이 직접 받아 둠."""
        found = [{"id": mm.group(2), "animated": mm.group(0).startswith("<a:")} for mm in EMOJI_RE.finditer(m["text"])]
        if found:
            asyncio.ensure_future(self._cache_emojis(found[:20]))

    async def _preview(self, m: dict, link: str) -> None:
        p = await self.previewer.preview(link)
        if p and not m.get("deleted") and link in m["text"]:      # 받는 사이에 지웠거나 링크를 고쳤으면 버림
            m["preview"] = p
            self.emit("chat_preview", {"id": m["id"], "preview": p})

    async def _cache_people(self, people: list[dict]) -> None:
        changed = False
        for p in people:
            url = p.get("avatar")
            if url and await self.images.fetch(url):
                changed = True
        if changed:
            self.emit("images", {})

    async def _cache_emojis(self, emojis: list[dict]) -> None:
        urls = []
        for e in emojis[:EMOJIS]:
            try:
                urls += [emoji_url(e["id"], a) for a in ((False, True) if e.get("animated") else (False,))]
            except (KeyError, ValueError):
                continue
        urls = [u for u in urls if not self.images.path_of(self.images.local_name(u) or "")]
        if not urls:
            return
        async with aiohttp.ClientSession() as session:
            for i in range(0, len(urls), 60):                # 네 개씩 받고, 예순 개마다 화면에 알림
                left = iter(urls[i:i + 60])

                async def some() -> None:
                    for u in left:
                        await self.images.fetch(u, session)
                await asyncio.gather(*(some() for _ in range(4)))
                self.emit("images", {})

    def image_name(self, url: str) -> Optional[str]:
        return self.images.local_name(url)

    def _decorate_person(self, p: dict) -> dict:
        p = dict(p)
        p["img"] = self.images.local_name(p.get("avatar") or "")
        return p

    def _decorate_msg(self, m: dict) -> dict:
        m["img"] = self.images.local_name(m.get("avatar") or "")
        m["emoji_imgs"] = {mm.group(2): self.images.local_name(emoji_url(mm.group(2), mm.group(0).startswith("<a:")))
                           for mm in EMOJI_RE.finditer(m["text"])}
        return m

    # ---------------------------------------------------------------- 서버별 채팅방, 고른 사람과 같이 듣기
    async def room_open(self, room: str) -> dict:
        return await self.rooms.open(str(room))

    async def room_send(self, room: str, text: str, reply_to: Optional[int] = None) -> dict:
        return await self.rooms.send(str(room), text, reply_to)

    async def room_react(self, room: str, msg_id: int, emoji: str, on: bool = True) -> dict:
        return await self.rooms.react(str(room), msg_id, emoji, on)

    async def room_edit(self, room: str, msg_id: int, text: str) -> dict:
        return await self.rooms.edit(str(room), msg_id, text)

    async def room_delete(self, room: str, msg_id: int) -> dict:
        return await self.rooms.delete(str(room), msg_id)

    async def party_start(self, users: list) -> dict:
        return await self.party.start(users)

    async def party_answer(self, party_id: str, ok: bool) -> dict:
        if ok:
            self.sing.leave()
        return await self.party.answer(str(party_id), bool(ok))

    async def party_kick(self, user_id: str) -> dict:
        return await self.party.kick(user_id)

    async def party_ask(self, user_id: str) -> dict:
        return await self.party.ask(str(user_id))

    async def party_unask(self, user_id: str) -> dict:
        return await self.party.unask(str(user_id))

    async def party_let(self, user_id: str, ok: bool) -> dict:
        return await self.party.let(str(user_id), bool(ok))

    async def wish(self, song: Optional[dict] = None) -> dict:
        return await self.wishes.ask(song)

    async def wish_answer(self, ids: Optional[list] = None, ok: bool = True) -> dict:
        return await self.wishes.answer(list(ids or []), bool(ok))

    def paste_text(self) -> dict:
        """글 칸의 우클릭 메뉴에서 '붙여넣기'를 골랐을 때만 부름. 읽은 글은 그 칸에만 들어가고 어디에도 남기지 않음. Mac은 창이 바로 붙여넣음(done)."""
        if native.MAC:
            return {"ok": True, "text": "", "done": bool(native.mac_paste())}
        return {"ok": True, "text": native.clip_text()}

    async def party_leave(self) -> dict:
        return await self.party.leave()

    # ---- 노래방 (sing.py)
    async def sing_open(self) -> dict:
        return await self.sing.open()

    async def sing_choose(self, what: str, value=None) -> dict:
        return await self.sing.choose(str(what), value)

    async def sing_start(self) -> dict:
        return await self.sing.start()

    async def sing_end(self) -> dict:
        return await self.sing.end()

    def sing_key(self, n: int) -> dict:
        return self.sing.set_key(n)

    def sing_tune(self, changes: dict) -> dict:
        return self.sing.tune(changes)

    def sing_align(self, ms: int) -> dict:
        return self.sing.align(ms)

    def sing_unalign(self) -> dict:
        return self.sing.unalign()

    def sing_go(self) -> dict:
        return self.sing.go()

    async def sing_more(self, users: list) -> dict:
        return await self.sing.call_more([str(u) for u in users or []][:8])

    async def sing_measure(self) -> dict:
        return await self.sing.measure()

    def sing_settings(self) -> dict:
        return self.sing.open_settings()

    # ---- 유튜브 영상 보기 (video.py)
    async def video_open(self, video: dict) -> dict:
        self.sing.leave()
        return await self.video.open(video)

    async def video_watch(self, song: dict, ok: bool = False) -> dict:
        self.sing.leave()
        return await self.video.watch(song, ok is True)

    async def video_alts(self) -> dict:
        return await self.video.alts()

    async def video_pick(self, id: str) -> dict:
        return await self.video.pick(str(id))

    async def video_full(self, on: bool) -> dict:
        """창을 모니터에 꽉 채움. real이 아니면 화면이 앱 창 안만 채움."""
        return {"ok": True, "real": self.full is not None and await asyncio.to_thread(self.full.set, on is True)}

    async def video_close(self) -> dict:
        return await self.video.close()

    async def video_said(self, load: int, what: str, ms: float = 0, jump: int = -1, dur: float = 0, code: int = 0) -> dict:
        return await self.video.said(int(load), str(what), ms, int(jump), float(dur or 0), code)

    async def video_skip(self) -> dict:
        return await self.video.skip()

    async def video_hold(self) -> dict:
        return await self.video.hold()

    async def video_free(self, on: bool) -> dict:
        return await self.video.set_free(on is True)

    async def video_look(self, q: str) -> dict:
        return await self.video.look(q)

    async def video_add(self, video: dict) -> dict:
        return await self.video.add(video)

    async def video_drop(self, n: int) -> dict:
        return await self.video.drop(int(n))

    async def video_move(self, n: int, to: int) -> dict:
        return await self.video.move(int(n), int(to))

    async def video_react(self, e: int, n: int = 1) -> dict:
        return await self.party.react(e, n)

    def video_shown(self, on: bool) -> dict:
        self.video.show(on is True)
        return {"ok": True}

    # ---------------------------------------------------------------- 채팅
    async def join_chat(self, guild_id: str) -> None:
        if self.chat.get("guild_id") != guild_id:
            self.chat.update(guild_id=guild_id, joined=False, listeners=[], emojis=[])
            self.chat["messages"].clear()
        await self.gate.join_chat(str(guild_id))

    async def send_chat(self, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            return {"ok": False}
        if not self.chat.get("joined"):
            return {"ok": False, "message": self.chat.get("notice") or "채팅방에 들어가 있지 않아요."}
        if len(text) > 500:
            return {"ok": False, "message": "500자까지 보낼 수 있어요."}
        ok = await self.gate.send({"type": "chat", "text": text})
        return {"ok": ok, "message": "" if ok else "칼리에 연결되어 있지 않아요."}

    async def report(self, msg_id: int, reason: str = "", room: str = "") -> dict:
        if room:
            return await self.rooms.report(room, msg_id, reason)
        self.hidden.add(int(msg_id))                 # 신고한 메시지는 내 화면에서 바로 가림
        self.emit("chat", self._chat_public())
        ok = await self.gate.send({"type": "chat_report", "id": int(msg_id), "reason": reason[:100]})
        return {"ok": ok}

    # ---------------------------------------------------------------- 로그인
    async def login(self) -> dict:
        if not self.settings.get("gate_url") and not front.ready(*self.gate.get_front()):
            return {"ok": False, "message": front.TEXT["none"]}
        try:
            res = await self.gate.login(device_name(self.settings.get("device_name")), browser=self.browser)
        except front.FrontError as e:
            return {"ok": False, "reason": e.why, "message": e.text}
        except OSError as e:
            logging.getLogger("karly").warning("login failed: %s", type(e).__name__)            # 칼리의 주소는 안 남김
            if getattr(e, "errno", None) in (48, 98, 10048):     # 로그인용 포트가 사용 중(Mac, Linux, Windows)
                return {"ok": False, "message": "다른 프로그램이 로그인용 포트(53682)를 쓰고 있어요. 잠시 뒤 다시 눌러 주세요."}
            return {"ok": False, "message": f"칼리에 연결할 수 없어요 ({type(e).__name__})"}
        except Exception as e:
            return {"ok": False, "message": f"칼리에 연결할 수 없어요 ({type(e).__name__})"}
        return self._paired(res)

    async def pair(self, code: str) -> dict:
        try:
            res = await self.gate.pair(code, device_name(self.settings.get("device_name")))
        except Exception as e:
            return {"ok": False, "message": f"칼리에 연결할 수 없어요 ({type(e).__name__})"}
        return self._paired(res)

    def _paired(self, res: dict) -> dict:
        if res.get("type") == "paired" and res.get("token") and ("gate" not in res or front.place_of(res["gate"])[0]):
            self._settle(res.get("gate"))
            self.vault.set(res["token"])
            self.gate.reconnect()
            self.emit("settings", self.public_settings())
            return {"ok": True}
        if res.get("why") == "not_member" and self.settings.get("gate_url"):
            self._left()
        reason = res.get("why") if res.get("why") in WHY else res.get("reason") or res.get("type")
        return {"ok": False, "reason": reason, "message": {
            **WHY,
            "cant_check": "칼리가 지금은 확인해 줄 수 없대요. 잠시 뒤 다시 해 주세요.",
            "oauth_off": "칼리 쪽에 디스코드 로그인 창이 아직 설정되지 않았어요. 관리자에게 받은 연결 코드를 넣어 주세요.",
            "blocked": MANY_FAILS,
            "no_karly_server": "칼리가 있는 서버의 멤버만 로그인할 수 있어요.",
            "discord": "디스코드 확인에 실패했어요. 다시 해 주세요.",
            "use_login": "연결 코드 대신 디스코드로 로그인해 주세요.",
            "pair_failed": "코드가 틀렸거나 5분이 지났어요.",
            "timeout": "로그인 창에서 승인하지 않아 취소됐어요.",
            "cancelled": "로그인이 취소됐어요.",
            "replaced": "새로 연 로그인 창에서 승인해 주세요.",
            "update_required": fit("{앱}가 옛 버전이에요. 새 버전을 받아 주세요."),
            "gate_outdated": "칼리 쪽 접속구가 옛 버전이에요.",
            "gate_login_old": "칼리 쪽 접속구를 먼저 새로 넣어야 로그인할 수 있어요. 칼리 관리자에게 알려 주세요.",
            "moved": "로그인하는 사이에 칼리와의 연결이 바뀌었어요. 다시 로그인해 주세요.",
            "no_place": "칼리가 아직 새 친구를 받을 준비가 안 됐어요. 칼리 관리자에게 알려 주세요.",
        }.get(reason, "연결하지 못했어요.")}

    async def logout(self) -> dict:
        """이 기기만 로그아웃: 칼리 쪽 토큰과 이 PC의 키체인 항목을 지움."""
        if self.together:
            await self.stop_together(resume_local=False)
        await self.party.leave()
        await self.gate.logout()
        self.vault.delete()
        self.access.forget()
        self.me, self.guilds = {}, []
        self.remote.forget()
        self.rooms.forget()
        self._lib_changed("login")
        self.chat.update(guild_id=None, joined=False, listeners=[], emojis=[])
        self.chat["messages"].clear()
        self.gate.reconnect()
        self.emit("me", {"me": {}, "guilds": [], "features": []})
        return {"ok": True}

    # ---------------------------------------------------------------- 칼리 주소: 로그인할 때 저절로 들어오고, 떠나면 지움
    def _settle(self, line) -> bool:
        """칼리가 (안내소를 거쳐) 알려 준 자기 주소를 적음. 신분을 확인한 칼리의 말이라 로그인은 그대로 둠. 바뀐 것이 있으면 True."""
        url, pin = front.place_of(line)
        if not url or (url, pin) == (self.settings.get("gate_url"), self.settings.get("pin")):
            return False
        self.settings.update({"gate_url": url, "pin": pin, "gate_before": {}})
        return True

    def _left(self) -> None:
        """허가된 서버를 모두 떠난 사람: 칼리의 주소와 지문, 로그인을 이 PC에서 지움. 다시 들어오면 로그인만 하면 됨.
        칼리가 꺼져 있거나 확인할 수 없을 때, 서버의 허가만 빠졌을 때는 부르지 않음."""
        logging.getLogger("karly").info("허가된 서버를 떠나서 칼리 주소와 로그인을 지움")
        self.settings.update({"gate_url": "", "pin": "", "gate_before": {}})
        if self.vault.get():
            self._on_gate_event("login_expired", {})
        self.emit("settings", self.public_settings())
        self.gate.reconnect()

    def _look_again(self) -> None:
        """1초마다: 로그인은 돼 있는데 한참 안 닿으면 주소가 바뀌었는지 안내소에 물어봄. 1분, 10분, 30분, 그 뒤로 한 시간마다."""
        now = time.monotonic()
        if self.conn.get("state") not in ("offline", "connecting"):
            self._look_at, self._looks = 0.0, 0
        elif not self._look_at:
            self._look_at = now + 60
        elif now >= self._look_at:
            self._looks += 1
            self._look_at = now + (600, 1800, 3600)[min(self._looks, 3) - 1]
            self._look_job = asyncio.ensure_future(self.find_karly())

    async def find_karly(self) -> str:
        """안내소를 거쳐 칼리의 지금 주소를 알아봄. 안 되면 까닭 한 줄. 주소는 어디에도 안 보임."""
        token = self.vault.get()
        if not token or not front.ready(*self.gate.get_front()):
            return ""
        try:
            res = await self.gate.where(token)
        except front.FrontError as e:
            return e.text
        if token != self.vault.get() or self.conn.get("state") == "online":      # 그 사이에 이어졌거나 로그인이 바뀜
            return ""
        if res.get("type") == "where" and self._settle(res.get("gate")):
            self.gate.reconnect()
        elif res.get("type") == "login_expired":
            if res.get("why"):
                self._on_gate_event("conn", {"state": "denied", "why": res["why"]})
            else:
                self._on_gate_event("login_expired", {})
                self.gate.reconnect()
        return ""

    async def connect_undo(self) -> dict:
        """바로 전에 쓰던 접속 주소로 되돌림."""
        old = self.settings.get("gate_before") or {}
        if not old.get("url"):
            return {"ok": False, "message": "되돌릴 주소가 없어요."}
        res = await self.save_settings({"gate_url": str(old["url"]), "pin": str(old.get("pin") or "")})
        if res.get("ok"):                                    # 방금 버린 주소로 다시 돌아가는 단추는 안 남김
            self.settings.update({"gate_before": {}})
            self.emit("settings", self.public_settings())
        return res

    # ---------------------------------------------------------------- 설정과 새 버전
    def _set_presence(self) -> None:
        get = self.settings.get
        self.presence.configure(get("discord_client_id"), get("presence"), not get("presence_asked"))

    async def save_settings(self, changes: dict) -> dict:
        before = (self.settings.get("gate_url"), self.settings.get("pin"))
        changes.pop("gate_before", None)
        joined = str(changes.get("gate_url") or "").strip()
        if "#" in joined:                       # 한 줄 접속 주소: wss://주소:포트/karly#지문 (친구들이 한 번만 붙여넣게)
            changes["gate_url"], _, changes["pin"] = joined.partition("#")
        pin = str(changes.get("pin", self.settings.get("pin")) or "").replace(":", "").strip()
        if pin and not re.fullmatch(r"[0-9a-fA-F]{64}", pin):
            return {"ok": False, "message": "인증서 지문은 SHA-256(16진수 64자리)이에요."}
        url = str(changes.get("gate_url", self.settings.get("gate_url")) or "").strip()
        if url and not re.match(r"^wss?://", url):
            return {"ok": False, "message": "접속 주소는 wss:// 로 시작해요(같은 PC 시험은 ws://)."}
        if url.startswith("ws://") and url != before[0] and not re.match(r"^ws://(127\.0\.0\.1|localhost|\[::1\])[:/]", url):
            return {"ok": False, "message": "ws:// 는 암호화가 없어서 같은 PC에서만 쓸 수 있어요. 칼리 주소는 wss:// 로 시작해요."}
        if "pin" in changes:
            changes["pin"] = pin.lower()
        if "now_shown" in changes:
            changes["now_asked"] = True                      # 본인이 고름
        if "presence" in changes:
            changes["presence_asked"] = True
        if changes.get("close_to") not in (None, "", "tray", "quit") or changes.get("mini_size") not in (None, "small", "big") \
                or changes.get("yt_route") not in (None, *media.ROUTES) or changes.get("chat_sound") not in (None, "off", "mine", "all") \
                or len(str(changes.get("emoji_used") or "")) > 6000 \
                or not re.fullmatch(r"[0-9a-z,]{0,4000}", str(changes.get("chat_sound_off") or "")):
            return {"ok": False, "message": "고를 수 없는 값이에요."}
        if "hear_delay_ms" in changes and (type(changes["hear_delay_ms"]) is not int or not 0 <= changes["hear_delay_ms"] <= DELAY_MAX):
            return {"ok": False, "message": "고를 수 없는 값이에요."}
        late = round(self.along.delay * 1000)
        self.settings.update(changes)
        if "hear_delay_ms" in changes:
            self.along.delay_changed(late)
        self.player.set_volume(self.settings.get("volume"))
        self._set_presence()
        if "related" in changes:
            if not self.settings.get("related"):
                self._drop_related()
            self._rel_tried = (None, None)
            self._queue_changed()
        if "keep_pitch" in changes:
            self._apply_speed(self.player.speed)
        if "even" in changes:
            self.loudness.on = bool(self.settings.get("even"))
            for p in {self.player, self.now_player}:
                p.level_changed()
            self._look_loudness()
        if {"show_me", "party_asks", "now_shown"} & changes.keys():
            await self.rooms.here()
            self.showing.tick()
        if "lyrics" in changes:
            self._want_lyrics()
        if "update_url" in changes:
            asyncio.create_task(self.updater.check())
        if "auto_update" in changes:
            await self.updater.auto_changed()
        if "yt_route" in changes:
            self._route_changed()
        if "hear_while_sharing" in changes:
            self.along.look()
            asyncio.ensure_future(self.along.join())
        if "skip_sponsors" in changes:
            await self._skips_changed()
        if "discord_start" in changes:
            await asyncio.to_thread(self.apply_discord_start)
        if before != (self.settings.get("gate_url"), self.settings.get("pin")):
            if before[0]:
                self.settings.update({"gate_before": {"url": before[0], "pin": before[1] or ""}})
            if before[0] and self.vault.get() and not same_gate(*before, self.settings.get("gate_url"), self.settings.get("pin")):
                self._on_gate_event("login_expired", {})         # 다른 서버: 칼리에게 받은 로그인 열쇠를 그쪽에 보여 주지 않음
                self.emit("toast", {"text": "접속 주소가 다른 곳으로 바뀌어서 로그인을 풀었어요. 다시 로그인해 주세요."})
            self.gate.reconnect()
            self.gate.start()
        self.emit("settings", self.public_settings())
        return {"ok": True}

    def _route_changed(self) -> None:
        """유튜브 루트를 바꿈: 나오는 곡과 이미 준비가 끝난 다음 곡은 그대로 두고, 그 뒤의 곡은 틀 때 새 루트로 찾게 주소를 버림."""
        log.info("유튜브 루트 %s 고름", media.set_route(self.settings.get("yt_route")))
        nxt = self.order.peek()
        for t in self.queue:
            busy = t.__dict__.get("_finding")
            if t is self.current or t is self._readying or (t is nxt and media.is_sure(t)) or (busy and busy.locked()):
                continue
            if media.video_id(t.page_url):
                media.forget_address(t)

    def _autostart_public(self) -> Optional[dict]:
        """디스코드가 켜지면 열기: 쓸 수 없는 앱(소스로 켬)이면 None, 자리 때문에 못 넣으면 까닭."""
        root, why = self.autostart.place() if self.autostart else (None, "")
        return {"why": why, "mac": sys.platform == "darwin"} if root or why else None

    def apply_discord_start(self) -> str:
        """설정대로 디스코드 감시를 넣거나 뺌."""
        if not self._autostart_public():
            return "없음"
        try:
            if not self.settings.get("discord_start") or not self.access.may_watch:
                self.autostart.remove()
                return "끔" if not self.settings.get("discord_start") else "쉼(아직 확인되지 않은 사람)"
            return "켬" if self.autostart.put() else self.autostart.place()[1] or "넣지 못함"
        except Exception as e:
            logging.getLogger("karly").warning("디스코드 감시: %s %s", type(e).__name__, e)
            return "넣지 못함"

    def set_look(self, changes: dict) -> dict:
        """화면 모양(배경, 창 접기, 소식 줄)만 저장. 칼리 연결과 소리는 건드리지 않음."""
        ch = {k: v for k, v in dict(changes).items() if k in LOOK_KEYS}
        if "bg_mode" in ch and ch["bg_mode"] not in ("default", "color", "sky", "image"):
            return {"ok": False, "message": "배경은 기본, 색, 하늘, 사진 가운데 하나예요."}
        if "room_order" in ch and not re.fullmatch(r"[0-9,]{0,6000}", str(ch["room_order"])):
            return {"ok": False, "message": "서버 순서를 읽지 못했어요."}
        if "friends_star" in ch and not re.fullmatch(r"[0-9,]{0,9000}", str(ch["friends_star"])):
            return {"ok": False, "message": "별 붙인 친구를 읽지 못했어요."}
        if "bg_color" in ch and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(ch["bg_color"])):
            return {"ok": False, "message": "색을 읽지 못했어요."}
        if "accent" in ch and ch["accent"] not in ("", "cover") and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(ch["accent"])):
            return {"ok": False, "message": "색을 읽지 못했어요."}
        for k, names in MENUS.items():
            if k in ch:                                     # 아는 이름만, 한 번씩. 새 버전에서 생긴 이름은 버림(화면이 빠진 이름을 제자리에 넣음)
                rows = str(ch[k])[:400].split(",")
                ch[k] = ",".join(x for i, x in enumerate(rows) if x.lstrip("-") in names and x.count("-") <= (k in ("menu", "tabs")) and x.lstrip("-") not in [y.lstrip("-") for y in rows[:i]])
        if "fine" in ch:
            ch["fine"] = fine_ok(ch["fine"])
        if "motion_off" in ch:                              # 끈 움직임의 이름만. 새 버전에서 생기는 움직임은 켜진 채로 나옴
            ch["motion_off"] = ",".join(dict.fromkeys(re.findall(r"[a-z]{2,10}", str(ch["motion_off"])[:600])))
        if any(k in ch and ch[k] not in ok for k, ok in LOOK_CHOICES.items()):
            return {"ok": False, "message": "고를 수 없는 값이에요."}
        if ch.get("bg_mode") == "image" and not self.background_path():
            return {"ok": False, "message": "먼저 사진을 골라 주세요."}
        new_icon = "app_icon" in ch and ch["app_icon"] != self.settings.get("app_icon")
        self.settings.update(ch)
        if "own_bar" in ch and "bar" in self.window_ops:
            self.window_ops["bar"]()
        if new_icon and "icon" in self.window_ops:
            self.window_ops["icon"]()
        self.emit("settings", self.public_settings())
        return {"ok": True}

    def window_bar(self, bg: str = "", fg: str = "") -> dict:
        """화면이 지금 쓰는 색을 맨 위 줄에도. 다음에 켤 때 처음부터 그 색이게 적어 둠."""
        look = f"{bg} {fg}".lower()
        if not re.fullmatch(r"#[0-9a-f]{6} #[0-9a-f]{6}", look):
            return {"ok": False}
        if look != self.settings.get("bar_look"):
            self.settings.update({"bar_look": look})
        if "bar_look" in self.window_ops:
            self.window_ops["bar_look"](*look.split())
        return {"ok": True}

    def mini(self, what: str = "", w: int = 0, h: int = 0) -> dict:
        """작업표시줄의 작은 플레이어(tray.py)가 창에 알림: size, hide, open."""
        if what not in ("size", "hide", "open") or "mini" not in self.window_ops:
            return {"ok": False}
        self.window_ops["mini"](what=what, w=int(w), h=int(h))
        return {"ok": True}

    async def beside(self, on: bool = True) -> dict:
        """디스코드 옆에 좁은 창으로 붙거나, 원래 크기로 돌아감."""
        get = self.window_ops.get("beside")
        if not get:
            return {"ok": False, "message": "이 컴퓨터에서는 아직 안 돼요."}
        one = await asyncio.to_thread(get)
        if on:
            return await asyncio.to_thread(one.start, self.settings.get("beside_w"))
        await asyncio.to_thread(one.stop)
        return {"ok": True}

    def beside_is(self, state: dict) -> None:
        self.beside_on = state
        self.emit("beside", state)

    def beside_wide(self, w: int) -> None:
        self.settings.update({"beside_w": int(w)})

    def bar_is(self, on: Optional[bool]) -> None:
        self.bar = on
        self.emit("bar", {"on": on})

    # ---- 내 테마. 쓸 때는 사진을 먼저 옮기고 값을 나중에: 도중에 안 되면 화면이 반만 바뀌지 않게 그대로 둠
    def theme_save(self, name: str = "") -> dict:
        look = themes.look_of(self.settings)
        if look["bg"] == "image" and not self.background_path():
            look = {**look, "bg": "default"}
        return self._theme(lambda: self.themes.add(name, look, self.background_path()))

    def _theme(self, do) -> dict:
        """테마를 고치는 일 하나. 안 되면 까닭을 말로."""
        try:
            row = do()
        except themes.Bad as e:
            return {"ok": False, "message": str(e)}
        except OSError as e:
            log.warning("theme failed: %s", type(e).__name__)
            return {"ok": False, "message": "PC에 자리가 없거나 적을 수 없어서 못 했어요. 화면은 그대로예요."}
        self.emit("themes", self.themes.public())
        self.emit("settings", self.public_settings())
        return {"ok": True, **({"id": row["id"], "name": row["name"]} if row else {})}

    def _wear(self, look: dict, pic: Optional[Path] = None) -> None:
        """모습을 입힘. 전 모습은 한 번 되돌릴 수 있게 둠."""
        bg, back = paths.data_dir() / BG_FILE, paths.data_dir() / themes.BACK
        was = {k: self.settings.get(k) for k in ("bg_mode", "bg_color", "bg_image", "bg_shade", "bg_blur", "sky", "sky_clock", "accent", "now_shape", "app_icon", "fine")}
        moved = False
        if look["bg"] == "image" and look["pic"] != self.settings.get("bg_image"):
            if self.background_path():
                themes.copy_file(bg, back)
                moved = True
            themes.copy_file(pic, bg)
            self.settings.update({"bg_image": look["pic"], "bg_shade": look["shade"]})
        elif look["bg"] == "image":
            self.settings.update({"bg_shade": look["shade"]})
        self._worn = (was, moved)
        self.set_look(themes.settings_of(look, self.settings.get("fine")))

    def theme_use(self, id: str = "") -> dict:
        """테마 쓰기. id가 start면 처음 모양."""
        row = {"name": "처음 모양", "look": themes.START} if id == "start" else self.themes.get(id)
        if not row:
            return {"ok": False, "message": "이 테마는 이제 없어요."}
        got = self._theme(lambda: self._wear(row["look"], self.themes.pic(id)))
        return {**got, "name": row["name"]} if got["ok"] else got

    def theme_undo(self) -> dict:
        if not self._worn:
            return {"ok": False, "message": "되돌릴 것이 없어요."}
        (was, moved), self._worn = self._worn, None

        def back() -> None:
            if moved:
                themes.copy_file(paths.data_dir() / themes.BACK, paths.data_dir() / BG_FILE)
            self.settings.update({k: was[k] for k in ("bg_image", "bg_shade")})
            self.set_look({k: v for k, v in was.items() if k not in ("bg_image", "bg_shade") and not (k in ("sky", "bg_color") and not v)})
        return self._theme(back)

    def theme_edit(self, id: str = "", name: str = "") -> dict:
        return self._theme(lambda: self.themes.rename(id, name)) if self.themes.get(id) else {"ok": False, "message": "이 테마는 이제 없어요."}

    def theme_drop(self, id: str = "") -> dict:
        return self._theme(lambda: self.themes.drop(id)) if self.themes.get(id) else {"ok": False, "message": "이 테마는 이제 없어요."}

    def theme_undrop(self) -> dict:
        return self._theme(lambda: None) if self.themes.undrop() else {"ok": False, "message": "되돌리지 못했어요."}

    def theme_code(self, id: str = "", name: str = "", color: str = "") -> dict:
        """코드로. id가 없으면 지금 모습. 사진 배경이면 화면이 셈한 비슷한 색(color)을 대신 넣음."""
        row = self.themes.get(id)
        look = row["look"] if row else themes.look_of(self.settings)
        return {"ok": True, "code": themes.make(row["name"] if row else name or "내 테마", look, color), "photo": look["bg"] == "image"}

    def theme_read(self, code: str = "") -> dict:
        try:
            name, look = themes.read(code)
        except themes.Bad as e:
            return {"ok": False, "message": str(e)}
        return {"ok": True, "name": name, "look": look}

    def theme_add(self, code: str = "", use: bool = False) -> dict:
        got = self.theme_read(code)
        if not got["ok"]:
            return got
        got = self._theme(lambda: self.themes.add(got["name"], got["look"], None, True))
        if got["ok"] and use:
            self.theme_use(got["id"])
        return got

    # 테마 파일. 저장할 자리를 묻고 적는 일은 server.py, 여기는 내용만
    def theme_pack(self, id: str = "", name: str = "") -> tuple[str, bytes]:
        """테마(id가 없으면 지금 모습) → (파일 이름, 내용)."""
        row = self.themes.get(id)
        if id and not row:
            raise themes.Bad("이 테마는 이제 없어요.")
        name, look = (row["name"], row["look"]) if row else (themes.name_ok(name, "내 테마"), themes.look_of(self.settings))
        src = self.themes.pic(id) if row else self.background_path()
        if look["bg"] != "image" or not src:
            raise themes.Bad("사진 배경이 아닌 테마는 코드로 나눠 주세요.")
        return themes.file_name(name), themes.make_file(name, look, Path(src).read_bytes())

    def theme_open(self, data: bytes) -> dict:
        """받은 파일을 읽어 미리 보일 것만 줌. 저장하기 전까지는 메모리에만, 마지막 하나만."""
        self._opened = None
        if self.tools:
            tools.dropped(clear=True)                       # Mac의 창은 놓은 파일의 자리를 늘 받아 둠: 다음에 도구에 놓은 음악과 섞이지 않게
        try:
            name, look, pic = themes.open_file(data)
        except themes.Bad as e:
            return {"ok": False, "message": str(e)}
        t = secrets.token_hex(8)
        self._opened = (t, name, look)
        return {"ok": True, "t": t, "name": name, "look": look, "pic": "data:image/jpeg;base64," + base64.b64encode(pic).decode()}

    def theme_take(self, t: str, pic: bytes, shade: float, use: bool) -> dict:
        """미리 본 파일을 저장. pic은 화면이 다시 그린 사진(파일 속의 것을 그대로 쓰지 않음)."""
        if not self._opened or self._opened[0] != t:
            return {"ok": False, "message": "파일을 다시 열어 주세요."}
        _, name, look = self._opened
        try:
            pic = themes.clean_jpg(pic)
        except ValueError:
            return {"ok": False, "message": "이 사진은 배경으로 쓸 수 없어요."}
        look = {**look, "shade": round(max(0.35, min(0.8, shade)), 2), "pic": str(time.time_ns())}
        got = self._theme(lambda: self.themes.add(name, look, pic, True))
        if got["ok"]:
            self._opened = None
            if use:
                worn = self.theme_use(got["id"])
                if not worn["ok"]:                          # 저장은 됐고 쓰지만 못함(자리가 모자람)
                    return {**worn, "saved": True}
        return got

    def background_path(self) -> Optional[str]:
        p = paths.data_dir() / BG_FILE
        return str(p) if self.settings.get("bg_image") and p.exists() else None

    def set_background(self, data: bytes, shade: float) -> dict:
        """배경 사진: 화면이 줄여서 보낸 JPG 한 장만 설정 폴더에 둠(원본은 안 건드림, 앱을 지울 때 같이 지워짐)."""
        if data[:3] != b"\xff\xd8\xff" or data[-2:] != b"\xff\xd9":
            return {"ok": False, "message": "이 사진은 배경으로 쓸 수 없어요."}
        p = paths.data_dir() / BG_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        tmp.write_bytes(data)
        os.replace(tmp, p)
        self.settings.update({"bg_mode": "image", "bg_image": str(time.time_ns()), "bg_shade": shade})
        self.emit("settings", self.public_settings())
        return {"ok": True}

    def clear_background(self) -> dict:
        (paths.data_dir() / BG_FILE).unlink(missing_ok=True)
        self.settings.update({"bg_mode": "default", "bg_image": ""})
        self.emit("settings", self.public_settings())
        return {"ok": True}

    def _sharing_now(self) -> bool:
        """지금 통화방으로 소리를 보내는 중(닫기 전에 칼리에게 넘길지 물어봄)."""
        run = self.together.get("run") if self.together else None
        return bool(run and run.phase in ("live", "paused"))

    def _sharing(self) -> bool:
        run = self.together.get("run") if self.together else None
        return bool(run and run.phase in ("starting", "queued", "live", "paused")) or self.party.hosting

    def _close_for_update(self) -> bool:
        """새 버전으로 바꾸려고 앱을 닫음. 송출 중이면 닫을 때 칼리에게 넘김(shutdown)."""
        if "close" not in self.window_ops:
            return False
        self.window_ops["close"]()
        return True

    async def update_now(self, confirmed: bool = False) -> dict:
        """업데이트 버튼: 다시 확인하기, 받아서 바꾸기, 또는 받는 곳 열기."""
        r = await self.updater.press(bool(confirmed))
        return self.open_download() if r.get("open") else r

    async def close_app(self, mode: str = "handoff", keep: bool = False) -> dict:
        """다 같이 듣는 중에 창을 닫을 때: handoff(남은 곡까지 칼리에게 넘기고 닫기) / this(이 곡까지만) / hide(창만 숨기기) / cancel.
        창의 X를 눌러 물어봤을 때(leave.py): asked(묻는 창이 떴음) / tray(창만 닫기) / quit(완전히 종료) / stay(취소). keep이면 고른 것을 기억함."""
        if mode in ("asked", "tray", "quit", "stay"):
            if keep and mode in ("tray", "quit"):
                self.settings.update({"close_to": mode})
                self.emit("settings", self.public_settings())
            if "leave" in self.window_ops:
                self.window_ops["leave"](mode)
            return {"ok": True}
        if mode == "tools":                                  # 도구가 일하는 중에 끄려 해서 물어봄: 그만두고 끔
            if self.tools:
                await self.tools.close()
            if "quit" in self.window_ops:
                self.window_ops["quit"]()
            return {"ok": True}
        if mode == "hide" and "hide" in self.window_ops:
            self.window_ops["hide"]()
            return {"ok": True}
        if mode in ("handoff", "this"):
            run = self.together.get("run") if self.together else None
            if run and run.phase in ("live", "paused"):
                await self._hand(run, mode == "handoff")
                await asyncio.sleep(0.3)
            if "close" in self.window_ops:
                self.window_ops["close"]()
        return {"ok": True}

    # ---------------------------------------------------------------- 처음 켤 때 (agree.py)
    async def agree(self) -> dict:
        if self.first and self.first.on:
            await self.window_ops["agreed"]()
            self.emit("snapshot", self.snapshot())
        return {"ok": True}

    async def refuse(self) -> dict:
        """동의 안 함. 아직 아무것도 안 지움: 창을 닫을 때 치움(main.leave)."""
        if self.first and self.first.on:
            self.first.no = True
            await asyncio.to_thread(self.browser, RICK)
        return {"ok": True}

    def agree_back(self) -> dict:
        if self.first:
            self.first.no = False
        return {"ok": True}

    def first_close(self) -> dict:
        if self.first and self.first.on and "quit" in self.window_ops:
            self.loop.call_later(0.1, self.window_ops["quit"])
        return {"ok": True}

    def open_download(self) -> dict:
        url = self.update.get("download") or self.settings.get("download_url")
        if url and str(url).startswith("https://"):
            self.browser(url)
            return {"ok": True}
        return {"ok": False, "message": "받는 곳이 아직 정해지지 않았어요. 칼리 관리자에게 물어봐 주세요."}
