import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from channelkit import film, longform, publish


@pytest.fixture(autouse=True)
def _no_dated_items(monkeypatch):
    """Items that become required on a date (film.PRE_REQUIRED) are tested on their own below; the other tests
    must not start failing when that date passes."""
    monkeypatch.setattr(film, "PRE_REQUIRED", {})


def script(n_beats=10, chapters=((0, 2), (2, 4), (4, 6), (6, 8), (8, 10))):
    beats = [{"text": f"beat {i} has five words."} for i in range(n_beats)]
    return {"renderer": "explainer-3d", "beats": beats,
            "chapters": [{"title": f"Part {k}", "beats": list(c)} for k, c in enumerate(chapters)]}


class V:
    def __init__(self, d: Path, kind="long", vid="20261218-test-long", files=None):
        self.dir, self.kind, self.id = d, kind, vid
        for name, data in (files or {}).items():
            (d / name).write_text(json.dumps(data))

    def read(self, name, default=None):
        p = self.dir / name
        return json.loads(p.read_text()) if p.exists() else default

    def write(self, name, data):
        (self.dir / name).write_text(json.dumps(data))


def test_chapters_must_cover_every_beat_in_order():
    assert longform.chapter_problems(script()) == []
    assert "no chapters" in longform.chapter_problems({"beats": [{"text": "a"}]})[0]
    gap = longform.chapter_problems(script(chapters=((0, 2), (3, 4), (4, 6), (6, 8), (8, 10))))
    assert any("must start at beat 2" in p for p in gap)
    short = longform.chapter_problems(script(chapters=((0, 2), (2, 4), (4, 6), (6, 8))))
    assert any("end at beat 8" in p for p in short)
    few = longform.chapter_problems(script(n_beats=4, chapters=((0, 2), (2, 4))))
    assert any("2 chapters" in p for p in few)


def test_next_chapter_follows_the_filmed_files(tmp_path):
    s = script()
    assert longform.next_chapter(s, tmp_path, "v") == 0
    for n in (0, 1):
        d = longform.chapter_dir(tmp_path, "v", n); d.mkdir(parents=True); (d / "chapter.mp4").write_bytes(b"x")
    assert longform.next_chapter(s, tmp_path, "v") == 2
    for n in (2, 3, 4):
        d = longform.chapter_dir(tmp_path, "v", n); d.mkdir(parents=True); (d / "chapter.mp4").write_bytes(b"x")
    assert longform.next_chapter(s, tmp_path, "v") is None


def words_for(s):
    out, t = [], 0.0
    for b in s["beats"]:
        for w in b["text"].split():
            out.append({"word": w, "start": t, "end": t + 0.3}); t += 0.4
    return out


def test_window_runs_from_a_chapter_first_word_to_the_next_one():
    s = script(); w = words_for(s)
    assert longform.window(s, w, 0, 30.0) == (0.0, 4.0)          # 2 beats x 5 words x 0.4 s
    assert longform.window(s, w, 1, 30.0) == (4.0, 8.0)
    assert longform.window(s, w, 4, 30.0) == (16.0, 30.0)        # the last one runs to the narration's end


@pytest.mark.skipif(subprocess.run(["which", "ffmpeg"], capture_output=True).returncode, reason="needs ffmpeg")
def test_prepare_writes_a_short_like_folder(tmp_path):
    s = script(); w = words_for(s)
    narr = tmp_path / "narration.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=21", str(narr)], check=True)
    out = tmp_path / "ch"
    info = longform.prepare(s, w, 2, narr, out, 21.0)
    assert info["start"] == 8.0 and info["end"] == 12.0 and info["title"] == "Part 2"
    sub = json.loads((out / "script.json").read_text())
    assert len(sub["beats"]) == 2 and "chapters" not in sub and sub["chapter"]["index"] == 2
    words = json.loads((out / "words.json").read_text())["words"]
    assert words[0]["start"] == 0.0 and len(words) == 10
    assert (out / "narration.mp3").stat().st_size > 0


def test_chapter_list_and_description_block():
    chs = longform.chapter_list(["Intro", "Why", "So what"], [65.2, 130.0, 70])
    assert [c["stamp"] for c in chs] == ["0:00", "1:05", "3:15"]
    assert longform.description_block(chs).splitlines()[0] == "0:00 Intro"
    assert longform.stamp(3725) == "1:02:05"


def test_description_carries_the_chapters(tmp_path):
    chs = longform.chapter_list(["Intro", "Why", "So what"], [65, 130, 70])
    v = V(tmp_path, files={"package.json": {"description": "A long look."}, "chapters.json": {"chapters": chs}})
    text = publish.description(v)
    assert text.startswith("A long look.") and "\n0:00 Intro\n1:05 Why\n3:15 So what" in text


def _publish_at(d: Path, at: datetime, kind="short"):
    d.mkdir(parents=True)
    return V(d, kind=kind, files={"publish.json": {"publish_at": at.isoformat()}})


def test_long_waits_while_shorts_are_not_far_enough_ahead(tmp_path):
    now = datetime(2026, 12, 17, 10, tzinfo=timezone.utc)
    vids = [_publish_at(tmp_path / f"s{i}", now + timedelta(hours=3 + i)) for i in range(5)]
    vids.append(_publish_at(tmp_path / "old", now - timedelta(days=1)))
    assert longform.shorts_ahead(vids, now) == 5
    assert not longform.may_film_long(vids, shorts_ready=4, now=now)
    assert longform.may_film_long(vids, shorts_ready=0, now=now)
    vids.append(_publish_at(tmp_path / "s9", now + timedelta(days=2)))
    assert longform.may_film_long(vids, shorts_ready=4, now=now)


def test_check_needs_every_chapter_its_gates_and_the_master(tmp_path):
    s = script()
    v = V(tmp_path, files={"script.json": s})
    res = longform.check(v)
    assert not res["ok"] and "chapter 0: no film was handed back" in res["detail"] and "no render/long.mp4" in res["detail"]
    for n in range(5):
        d = tmp_path / "render" / "3d-film" / f"ch{n:02d}" / "qc"; d.mkdir(parents=True)
        (d.parent / "mascot.json").write_text(json.dumps({"scenes_with_mascot": 2, "talks": True}))
        (d / "prerender.json").write_text(json.dumps({"hook": {"score": 9}, "info_every_4s": True}))
        (d / "report-plate.json").write_text(json.dumps({"flags": []}))
        (d / "report-final.json").write_text(json.dumps({"flags": []}))
    v.write("chapters.json", {"chapters": longform.chapter_list([f"P{k}" for k in range(5)], [60] * 5), "seconds": 300})
    assert longform.check(v)["detail"] == "no render/long.mp4"   # every chapter passes; only the joined film is missing


def test_film_check_sends_long_films_to_the_chapter_check(tmp_path):
    from channelkit import film
    v = V(tmp_path, files={"script.json": script()})
    assert film.check(v)["name"].startswith("3D long film")
    (tmp_path / "x").mkdir()
    assert film.check(V(tmp_path / "x", kind="short"))["detail"] == "not applicable"


def test_the_night_goes_to_the_long_video_once_tomorrow_is_covered(tmp_path):
    night = datetime(2026, 12, 19, 1, tzinfo=timezone.utc)
    vids = [_publish_at(tmp_path / f"n{i}", night + timedelta(hours=12 + i)) for i in range(2)]
    assert longform.may_film_long(vids, shorts_ready=5, now=night)
    assert not longform.may_film_long(vids, shorts_ready=5, now=night.replace(hour=14))
    assert not longform.may_film_long(vids[:1], shorts_ready=5, now=night)
