"""The film says the current script's words (the founder 2026-12-19: goosebumps kept a line the script had dropped)."""
import pytest

from channelkit import config, policy, spoken
from channelkit.video import Video

NOW = ["You've got a leftover fur reflex.", "Ana hits the summit at 6 AM.", "Her arms turn bumpy.",
       "The bumps start under her skin."]
OLD = ["You've got a leftover fur reflex.", "Ana hits the summit at 6 AM.", "Her arms turn bumpy.",
       "Before you blame the wind, stop.", "Why?"]
# pocketsphinx on the filmed goosebumps Short, word for word
HEARD_OLD = ("you've got all left over for flights on a fifth summit at six am her arms turn bobbing before you "
             "blame the way to stop why")
HEARD_NOW = "you've got all left over for flights on a fifth summit at six am her arms turn bobbing the bumps start under her skin"


@pytest.fixture(autouse=True)
def tmp_videos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    yield


def short(script, said=None):
    v = Video.new("goosebumps", kind="short")
    v.write("script.json", {"beats": [{"text": t} for t in script]})
    if said is not None:
        v.write("voice.json", {"spoken_text": "\n".join(said)})
    (v.dir / "render").mkdir(exist_ok=True)
    (v.dir / "render" / "short-youtube.mp4").write_bytes(b"")
    return v


def test_a_film_from_an_older_script_fails():
    r = spoken.check(short(NOW, said=OLD), listen=lambda p: HEARD_OLD)
    assert not r["ok"] and "older script" in r["detail"] and "stock line" in r["detail"]


def test_the_transcript_catches_the_stock_line_without_a_voice_record():
    r = spoken.check(short(NOW), listen=lambda p: HEARD_OLD)
    assert not r["ok"] and "before you blame the way to stop" in r["detail"]


def test_a_film_of_the_current_script_passes():
    v = short(NOW, said=NOW)
    r = spoken.check(v, listen=lambda p: HEARD_NOW)
    assert r["ok"], r["detail"]
    assert v.read("transcript.json")["text"] == HEARD_NOW


def test_a_film_of_another_script_fails_on_recall():
    r = spoken.check(short(NOW, said=NOW), listen=lambda p: "completely different words about onions and tears")
    assert not r["ok"] and "another script" in r["detail"]


def test_no_transcript_still_checks_the_voice_record():
    assert spoken.check(short(NOW, said=NOW), listen=lambda p: None)["ok"]
    assert not spoken.check(short(NOW, said=OLD), listen=lambda p: None)["ok"]


def test_publish_refuses_a_film_whose_script_changed(monkeypatch):
    v = short(NOW, said=OLD)
    v.write("qa.json", {"passed": True})
    ok, why = policy.publish_decision(v)
    assert not ok and "older script" in why
