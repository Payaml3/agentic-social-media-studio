from datetime import date

from channelkit import analytics


class _Q:
    def __init__(self, kw, fail):
        self.kw, self.fail = kw, fail

    def execute(self):
        if self.kw["dimensions"] in self.fail:
            raise RuntimeError("refused")
        return {"columnHeaders": [{"name": self.kw["dimensions"]}, {"name": "views"}], "rows": [["x", 5]]}


class _YTA:
    def __init__(self, fail=()):
        self.calls, self.fail = [], fail

    def reports(self):
        return self

    def query(self, **kw):
        self.calls.append(kw)
        return _Q(kw, self.fail)


def test_audience_pulls_every_breakdown_and_survives_a_refusal():
    yta = _YTA(fail=("creatorContentType",))
    out = analytics.audience(yta, ["V1"], today=date(2026, 12, 19))
    assert out["start"] == "2026-11-21" and out["end"] == "2026-12-19"
    for k in ("daily", "countries", "ages", "gender", "devices", "traffic", "subscribed"):
        assert out[k] == [{k_: v for k_, v in zip([analytics.AUDIENCE_REPORTS[k]["dimensions"], "views"], ["x", 5])}]
    assert "content_type" in out["errors"]
    assert set(out["videos"]["V1"]) == {"countries", "ages", "traffic"}
    assert any(c.get("filters") == "video==V1" for c in yta.calls)
