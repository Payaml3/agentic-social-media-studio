import json
import os
import stat
import sys

from channelkit import sfx


class FakeVideo:
    def __init__(self, d, script):
        self.dir = d; self.files = {"script.json": script}

    def read(self, name, default=None):
        return self.files.get(name, default)

    def write(self, name, data):
        self.files[name] = data


def _fake_earshot(tmp_path, monkeypatch):
    """A stand-in for the earshot CLI: writes the file and answers like `earshot make --json`."""
    exe = tmp_path / "bin" / "earshot"
    exe.parent.mkdir()
    exe.write_text(f"""#!{sys.executable}
import json, sys
a = sys.argv[1:]
if a == ["--version"]:
    print("earshot 1.0.0"); sys.exit()
want, out = a[1], a[a.index("-o") + 1]
open(out, "wb").write(b"RIFF")
unknown = ["fart"] if "fart" in want else []
print(json.dumps({{"sound": "hit/test", "unknown": unknown, "takes": [{{"dur_s": 0.5}}]}}))
""")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{exe.parent}{os.pathsep}{os.environ['PATH']}")


def test_plan_from_script_reads_strings_and_old_kinds():
    script = {"beats": [{"scene": {"sfx": ["a door slams"]}}, {"scene": {}},
                        {"scene": {"sfx": [{"kind": "ding", "offset": 0.2}]}}]}
    assert sfx.plan_from_script(script) == [{"beat": 0, "sound": "a door slams", "offset": 0.0},
                                            {"beat": 2, "sound": "ding", "offset": 0.2}]


def test_make_renders_plan_and_records_guesses(tmp_path, monkeypatch):
    _fake_earshot(tmp_path, monkeypatch)
    v = FakeVideo(tmp_path, {"beats": []})
    out = tmp_path / "sfx"
    sfx.make(v, out, [{"beat": 0, "sound": "cash register", "offset": 0.1}, {"beat": 3, "sound": "a cartoon fart"}])
    rec = v.files["sfx.json"]
    assert rec["pin"] == sfx.EARSHOT_PIN and rec["tool"] == "earshot 1.0.0"
    names = [s["file"] for s in rec["sounds"]]
    assert names == ["cut-whoosh.wav", "b00-00-cash-register.wav", "b03-01-a-cartoon-fart.wav"]
    assert all((out / n).exists() for n in names)
    assert rec["sounds"][1]["guess"] is False and rec["sounds"][2]["guess"] is True


def test_missing_earshot_says_how_to_install(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    try:
        sfx.make(FakeVideo(tmp_path, {}), tmp_path / "o", [])
    except SystemExit as e:
        assert "pip install" in str(e)
    else:
        raise AssertionError("expected SystemExit")
