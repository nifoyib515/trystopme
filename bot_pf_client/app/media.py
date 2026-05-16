"""Поиск видео: только узкие папки + кэш на процесс (без rglob по всему репозиторию)."""

from __future__ import annotations

import os
from pathlib import Path

_VIDEO_EXT = {".mp4", ".webm", ".mov", ".mkv"}
_MAX_DEPTH = 4

# Кэш: list_videos() раньше при каждом вызове обходил весь монорепозиторий
_video_list_cache: list[Path] | None = None


def _package_dir() -> Path:
    return Path(__file__).resolve().parent


def _bot_pkg_root() -> Path:
    return _package_dir().parent


def _repo_root() -> Path:
    return _bot_pkg_root().parent


def _candidate_scan_roots() -> list[Path]:
    """Только каталоги, где реально лежат ролики — не корень репы."""
    bot_pkg = _bot_pkg_root()
    repo = _repo_root()
    roots: list[Path] = []

    extra = os.environ.get("BOT_VIDEO_DIR", "").strip()
    if extra:
        p = Path(extra).expanduser().resolve()
        if p.is_dir():
            roots.append(p)

    for r in (
        bot_pkg / "assets",
        bot_pkg,
        repo / "src" / "assets",
        repo / "bot_pf_client" / "assets",
    ):
        try:
            r = r.resolve()
        except OSError:
            continue
        if r.is_dir():
            roots.append(r)

    seen: set[Path] = set()
    out: list[Path] = []
    for r in roots:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


def _depth_under(root: Path, path: Path) -> int:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return 999
    return len(rel.parts)


def _collect_videos() -> list[Path]:
    seen: set[Path] = set()
    out: list[Path] = []

    for root in _candidate_scan_roots():
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            if p.suffix.lower() not in _VIDEO_EXT:
                continue
            if _depth_under(root, p) > _MAX_DEPTH:
                continue
            if "node_modules" in p.parts or p.name.lower().endswith(".tmp"):
                continue
            rp = p.resolve()
            if rp in seen:
                continue
            seen.add(rp)
            out.append(p)

    out.sort(key=lambda x: str(x).lower())
    return out


def list_videos() -> list[Path]:
    global _video_list_cache
    if _video_list_cache is None:
        _video_list_cache = _collect_videos()
    return _video_list_cache


def invalidate_video_cache() -> None:
    global _video_list_cache
    _video_list_cache = None


# Один ролик для /start и кнопки «Накрутка ПФ» — положи video.mp4 в корень bot_pf_client или в assets/
HERO_VIDEO = "video.mp4"

_VIDEO_DEV_NOTEBOOK = "Noutbuk-Oao sbytinkorporeytedtorg.mp4"
_VIDEO_PROBLEM = "Noutbuk-Ooo bnal.mp4"


def _find_by_filename(name: str) -> Path | None:
    target = name.lower()
    for p in list_videos():
        if p.name.lower() == target:
            return p
    return None


def video_hero() -> Path | None:
    """Единственный рекламный ролик: video.mp4 (корень пакета, assets/ или BOT_VIDEO_DIR)."""
    for root in _candidate_scan_roots():
        for candidate in (root / HERO_VIDEO, root / "assets" / HERO_VIDEO):
            try:
                if candidate.is_file():
                    return candidate.resolve()
            except OSError:
                continue
    return _find_by_filename(HERO_VIDEO)


def video_start() -> Path | None:
    return video_hero()


_CASE_STUDY_IMAGE = "2026-05-13 19.53.26.jpg"


def case_study_photo() -> Path | None:
    """Скрин кейса для второго шага /start (корень пакета bot_pf_client)."""
    p = _bot_pkg_root() / _CASE_STUDY_IMAGE
    try:
        if p.is_file():
            return p.resolve()
    except OSError:
        pass
    return None


_INTRO_HERO_IMAGE = "2026-05-13 20.00.51.jpg"


def intro_hero_photo() -> Path | None:
    """Промо-картинка самого первого сообщения /start (корень пакета bot_pf_client)."""
    p = _bot_pkg_root() / _INTRO_HERO_IMAGE
    try:
        if p.is_file():
            return p.resolve()
    except OSError:
        pass
    return None


def _first_fallback_video() -> Path | None:
    """Любой ролик кроме video.mp4 — для тем разработка/проблема."""
    hero = video_hero()
    hero_r = hero.resolve() if hero else None
    for p in list_videos():
        if hero_r and p.resolve() == hero_r:
            continue
        return p
    return hero


def video_for_topic(topic: str) -> Path | None:
    videos = list_videos()
    if not videos:
        return None

    if topic == "pf":
        return video_hero()

    if topic == "dev":
        return _find_by_filename(_VIDEO_DEV_NOTEBOOK) or _first_fallback_video()

    if topic == "problem":
        found = _find_by_filename(_VIDEO_PROBLEM)
        if found:
            return found
        for p in videos:
            nb = _find_by_filename(_VIDEO_DEV_NOTEBOOK)
            if nb and p.resolve() == nb.resolve():
                continue
            hero = video_hero()
            if hero and p.resolve() == hero.resolve():
                continue
            return p
        return _first_fallback_video()

    return video_hero() or videos[0]
