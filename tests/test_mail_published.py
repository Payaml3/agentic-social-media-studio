import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mail_published  # noqa: E402


def test_mail_only_for_uploaded_videos(tmp_path):
    folder = tmp_path / "videos" / "b" / "v1"
    (folder / "render").mkdir(parents=True)
    (folder / "video.json").write_text(json.dumps({"title": "Zip bombs", "kind": "short"}))
    assert mail_published.build("b", "v1", tmp_path) is None
    (folder / "publish.json").write_text(json.dumps({"youtube_id": "abc", "publish_at": "2026-12-14T23:00:00+00:00"}))
    (folder / "render" / "short.mp4").write_bytes(b"0" * 10)
    msg = mail_published.build("b", "v1", tmp_path)
    assert msg["Subject"] == "Published: Zip bombs"
    assert "https://youtu.be/abc" in msg.get_body(("plain",)).get_content()
    assert [p.get_filename() for p in msg.iter_attachments()] == ["v1.mp4"]


def test_no_settings_sends_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("MAIL_USERNAME", raising=False)
    monkeypatch.delenv("MAIL_APP_PASSWORD", raising=False)
    assert mail_published.main(["x", str(tmp_path / "q.txt")]) == 0
    assert "no copy sent" in capsys.readouterr().out


def test_tiktok_draft_mail_carries_the_caption(tmp_path):
    import json as _json
    mp = mail_published

    d = tmp_path / "videos" / "b" / "v1"
    d.mkdir(parents=True)
    (d / "video.json").write_text(_json.dumps({"title": "Why You Burp", "kind": "short"}))
    assert mp.build_tiktok("b", "v1", tmp_path) is None
    (d / "tiktok.json").write_text(_json.dumps({"mode": "draft", "caption": "Why You Burp\n\n#science",
                                                "ai_label_needed": True}))
    msg = mp.build_tiktok("b", "v1", tmp_path)
    body = msg.get_content()
    assert msg["Subject"] == "TikTok draft ready: Why You Burp"
    assert "Why You Burp\n\n#science" in body and "AI-generated content" in body
    (d / "tiktok.json").write_text(_json.dumps({"mode": "manual"}))
    assert mp.build_tiktok("b", "v1", tmp_path) is None
