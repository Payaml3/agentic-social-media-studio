from datetime import datetime, timedelta, timezone

import pytest

from channelkit import config, policy
from channelkit.video import Video


@pytest.fixture(autouse=True)
def tmp_videos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    yield


def beats(text, n=1):
    return {"beats": [{"text": text} for _ in range(n)]}


def test_similarity_bounds():
    assert policy.similarity("why do phones die in the cold", "why do phones die in the cold") == 1.0
    assert policy.similarity("why do phones die in the cold", "how pyramids were built by workers") < 0.2


def test_near_duplicate_fails_originality():
    a = Video.new("Why phones die in the cold", subtopic="batteries")
    a.write("script.json", beats("lithium ion batteries slow down when the chemistry gets cold and the phone panics", 3))
    a.move("live")
    b = Video.new("Why phones die in the cold again", subtopic="batteries")
    b.write("script.json", beats("lithium ion batteries slow down when the chemistry gets cold and the phone panics", 3))
    assert policy.check_originality(b)["ok"] is False


def test_subtopic_spacing():
    a = Video.new("Battery one", subtopic="batteries"); a.move("live")
    b = Video.new("Battery two", subtopic="batteries")
    assert policy.check_subtopic(b)["ok"] is False
    c = Video.new("Something else", subtopic="pyramids")
    assert policy.check_subtopic(c)["ok"] is True


def test_numbers_need_sources():
    v = Video.new("Stat video")
    v.write("script.json", beats("97% of channels quit early"))
    assert policy.check_sources(v)["ok"] is False
    v.write("sources.json", [{"claim": "97%", "url": "https://example.org", "checked": True}])
    assert policy.check_sources(v)["ok"] is True


def test_advice_is_flagged():
    v = Video.new("Money")
    v.write("script.json", beats("you should invest in this coin for guaranteed returns"))
    assert policy.check_advice(v)["ok"] is False


def test_daily_cap(tmp_path):
    day = datetime(2027, 1, 5, tzinfo=timezone.utc)
    for i in range(3):
        s = Video.new(f"short {i}", kind="short")
        s.write("publish.json", {"publish_at": (day + timedelta(hours=10 + i)).isoformat()})
        s.move("scheduled")
    nxt = Video.new("short 4", kind="short")
    assert policy.check_caps(nxt, day)["ok"] is False


def test_publish_modes(tmp_path, monkeypatch):
    monkeypatch.setattr(policy, "kill_switch_on", lambda: False)
    short = Video.new("a short", kind="short"); short.write("qa.json", {"passed": True})
    long = Video.new("a long"); long.write("qa.json", {"passed": True})
    assert policy.publish_decision(short)[0] is True
    assert policy.publish_decision(long)[0] is True   # B-05 (2026-12-17): the weekly long video publishes after QA too
    long.write("qa.json", {"passed": False})
    assert policy.publish_decision(long) == (False, "QA has not passed")
    monkeypatch.setattr(policy, "kill_switch_on", lambda: True)
    assert policy.publish_decision(short) == (False, "kill switch is on")


# AI label on every platform (founder 2026-12-11)

def test_ai_voice_alone_needs_the_label():
    v = Video.new("Why is the sky blue", kind="short")
    v.write("assets.json", [{"file": "assets/s1.jpg", "kind": "stock_photo", "source": "pixabay", "realistic": False}])
    assert policy.ai_media(v) == {"visuals": False, "voice": True}
    assert policy.disclosure_needed(v)


def test_ai_still_is_ai_visuals_even_if_not_realistic():
    v = Video.new("Why is the sky blue", kind="short")
    v.write("assets.json", [{"file": "assets/a0.png", "source": "higgsfield gpt_image_2_6", "realistic": False}])
    assert policy.ai_media(v)["visuals"]


def test_every_platform_carries_the_ai_flag():
    from channelkit import publish
    v = Video.new("Why is the sky blue", kind="short")
    v.write("assets.json", [{"file": "assets/a0.png", "source": "higgsfield gpt_image_2_6", "realistic": True}])
    flags = publish.ai_flags(v, True)
    assert set(flags) >= {"youtube", "tiktok", "instagram"} and all(flags.values())
    chk = policy.check_disclosure(v)
    assert chk["ok"], chk


def test_qa_fails_when_a_platform_drops_the_flag(monkeypatch):
    from channelkit import publish
    v = Video.new("Why is the sky blue", kind="short")
    monkeypatch.setattr(publish, "instagram_container", lambda v, ai, video_url="": {"is_ai_generated": False})
    chk = policy.check_disclosure(v)
    assert not chk["ok"] and "instagram" in chk["detail"]


def test_the_weekly_long_video_goes_out_on_friday_at_15_utc(monkeypatch):
    from datetime import datetime, timezone

    from channelkit import publish
    monkeypatch.setattr(policy, "count_on_day", lambda kind, day: 0)
    long = Video.new("a long")
    slot = publish.next_slot(long, after=datetime(2026, 12, 17, 10, tzinfo=timezone.utc))   # a Thursday
    assert slot == datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc) and slot.strftime("%a") == "Fri"
    short = Video.new("a short", kind="short")
    assert publish.next_slot(short, after=datetime(2026, 12, 17, 10, tzinfo=timezone.utc)).hour == 16   # 4:30 PM London first (slot-uk-afterschool)
