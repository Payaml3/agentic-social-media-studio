import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import film_buffer as fb  # noqa: E402


def make(root: Path, vid: str, kind: str, stage: str, publish_at: datetime | None = None):
    d = root / "videos" / "my-brand" / vid
    d.mkdir(parents=True)
    (d / "video.json").write_text(json.dumps({"kind": kind, "stage": stage}))
    if publish_at:
        (d / "publish.json").write_text(json.dumps({"publish_at": publish_at.isoformat()}))


def test_a_long_ticket_opens_only_when_none_is_on_its_way(tmp_path):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    make(tmp_path, "old", "long", "rejected")
    make(tmp_path, "s", "short", "fact_checked")
    assert fb.long_on_the_way(tmp_path, now) == []
    want = fb.long_wanted({"long": []}, [])
    assert len(want) == 1 and want[0]["label"] == fb.LONG_LABEL and "chapters" in want[0]["goal"]
    assert fb.long_wanted({"long": []}, [{"labels": [{"name": fb.LONG_LABEL}]}]) == []
    make(tmp_path, "this-week", "long", "scheduled", now + timedelta(days=1))
    assert fb.long_on_the_way(tmp_path, now) == []          # uploaded for this week: write next week's
    make(tmp_path, "far", "long", "scheduled", now + timedelta(days=9))
    assert fb.long_on_the_way(tmp_path, now) == ["my-brand/far"]
    make(tmp_path, "draft", "long", "scripted")
    assert "my-brand/draft" in fb.long_on_the_way(tmp_path, now)
