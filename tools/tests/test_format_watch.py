import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import format_watch as fw  # noqa: E402


class Hub:
    def __init__(self):
        self.made = []

    def api(self, *a, payload=None):
        self.made.append(payload)
        return {"number": 9}

    def record(self, *a, **k):
        pass


def test_one_ticket_a_day_only_when_hired(tmp_path):
    hub, today = Hub(), date(2026, 12, 17)
    assert fw.ensure(hub, tmp_path, {"roles": {}}, [], today=today) == []          # not hired yet: nothing
    pol = {"roles": {"format-analyst": {"enabled": True}}}
    assert "opened #9" in fw.ensure(hub, tmp_path, pol, [], today=today)[0]
    assert hub.made[0]["labels"] == ["ticket", "role:format-analyst", "competitors"]
    assert "docs/format-analyst.md" in hub.made[0]["body"]
    open_t = [{"labels": [{"name": "role:format-analyst"}, {"name": "competitors"}]}]
    assert "already open" in fw.ensure(hub, tmp_path, pol, open_t, today=today)[0]
    (tmp_path / "data" / "my-brand" / "competitors").mkdir(parents=True)
    (tmp_path / "data" / "my-brand" / "competitors" / "2026-12-17.json").write_text("{}")
    assert "done" in fw.ensure(hub, tmp_path, pol, [], today=today)[0] and len(hub.made) == 1
