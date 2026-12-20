from pathlib import Path

from channelkit import publish


class FakeVideo:
    def __init__(self, root: Path, pkg: dict):
        self.dir = root
        self._pkg = pkg

    def read(self, name, default=None):
        return self._pkg if name == "package.json" else default


def test_credits_join_the_description(tmp_path):
    v = FakeVideo(tmp_path, {"description": "Why hiccups happen."})
    assert publish.description(v) == "Why hiccups happen."
    line = "Anatomy: Z-Anatomy (CC BY-SA 4.0), based on BodyParts3D (DBCLS, CC BY-SA 2.1 JP)"
    (tmp_path / "credits.txt").write_text(line + "\n")
    assert publish.description(v) == "Why hiccups happen.\n\n" + line


def test_credit_already_in_the_description_is_not_repeated(tmp_path):
    line = "Anatomy: credit line"
    v = FakeVideo(tmp_path, {"description": "Text.\n\n" + line})
    (tmp_path / "credits.txt").write_text(line)
    assert publish.description(v) == "Text.\n\n" + line


def test_credits_with_no_description(tmp_path):
    (tmp_path / "credits.txt").write_text("Credit A\n\nCredit B\n")
    assert publish.description(FakeVideo(tmp_path, {})) == "Credit A\nCredit B"
