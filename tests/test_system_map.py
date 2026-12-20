import io
import json

from channelkit import config, dashboard, live, system_map


def _roles():
    return {b: json.loads((config.BRANDS / b / "roles.json").read_text(encoding="utf-8"))["roles"]
            for b in config.brands()}


def test_nothing_in_the_repo_is_off_the_map():
    # A new role, workflow, channelkit module or renderer must go on a step in channelkit/system_map.py
    # (or in INFRA), so the dashboard's graph and pipeline never fall behind the repo.
    assert system_map.drift(roles_by_brand=_roles()) == []


def test_drift_finds_a_new_workflow_and_module(tmp_path):
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "new-thing.yml").write_text("name: x\non: push\n")
    (tmp_path / "channelkit").mkdir()
    (tmp_path / "channelkit" / "shiny.py").write_text("")
    (tmp_path / "renderers" / "newr").mkdir(parents=True)
    out = system_map.drift(tmp_path, {"b": [{"id": "new-role"}]})
    assert out == ["workflow .github/workflows/new-thing.yml", "module channelkit/shiny.py", "renderer renderers/newr",
                   "role new-role (b)"]


def test_stage_owner_matches_the_old_hand_written_table():
    assert system_map.stage_owner() == {
        "idea": "hook-scorer", "hooked": "scriptwriter", "scripted": "fact-checker", "fact_checked": "voice",
        "voiced": "visuals", "visualised": "editor", "rendered": "packager", "packaged": "qa-policy",
        "qa_passed": "publisher-analyst", "awaiting_approval": "owner", "approved": "publisher-analyst",
        "scheduled": "publisher-analyst"}


def test_workflows_read_triggers_crons_and_runner():
    by = {w["file"]: w for w in system_map.workflows()}
    assert by["publish.yml"]["runner"] == "depends" and by["publish.yml"]["crons"]
    assert "workflow_dispatch" in by["render3d.yml"]["triggers"]
    assert system_map.runner_kind("${{ vars.S2S_AGENT_RUNNER || 'ubuntu-latest' }}") == "depends"


def test_brand_map_chain_follows_roles_and_publishing_mode():
    roles = [{"id": r} for r in ["trend-scout", "scriptwriter", "publisher-analyst", "extra"]]
    cfg = {"publishing": {"shorts": "auto_after_qa", "long": "founder_approval", "platforms": ["youtube", "tiktok"]}}
    m = system_map.brand_map("b", roles, cfg, system_map.workflows())
    assert m["chain"] == ["trend-scout", "scriptwriter", "owner", "publisher-analyst"]
    assert m["side"] == ["extra"] and m["shorts_skip_owner"]
    publish = next(s for s in m["steps"] if s["id"] == "publish")
    assert [p["id"] for p in publish["platforms"]] == ["youtube", "tiktok"]
    assert publish["platforms"][0]["workflow"]["file"] == "publish.yml"


def test_platform_mode_follows_the_code(monkeypatch, tmp_path):
    (tmp_path / "channelkit").mkdir()
    f = tmp_path / "channelkit" / "tiktok.py"
    f.write_text("def post(): ...\n")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    cfg = {"publishing": {"platforms": ["tiktok"]}}
    assert "publish runner" in system_map.brand_map("b", [], cfg, [])["platforms"][0]["how"]
    f.write_text("def send_to_inbox(): ...\n")
    p = system_map.brand_map("b", [], cfg, [])["platforms"][0]
    assert "inbox" in p["how"] and p["hand_off"] == "owner"


def test_coming_steps_until_their_code_lands(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    m = system_map.brand_map("b", [], {}, [])
    assert not next(s for s in m["steps"] if s["id"] == "trends")["built"]
    assert next(s for s in m["steps"] if s["id"] == "approve")["built"]   # no code: a person does it


def test_runs_latest_per_workflow_skipping_empty_runs(monkeypatch):
    runs = {"workflow_runs": [
        {"id": 3, "path": ".github/workflows/agents.yml", "status": "completed", "conclusion": "skipped"},
        {"id": 2, "path": ".github/workflows/publish.yml", "status": "in_progress", "conclusion": None},
        {"id": 1, "path": ".github/workflows/agents.yml", "status": "completed", "conclusion": "success"},
        {"id": 0, "path": ".github/workflows/publish.yml", "status": "completed", "conclusion": "failure"}]}
    jobs = {"jobs": [{"runner_name": "DU015-publish", "labels": ["self-hosted", "publish"]}]}

    def fake(req, timeout=0):
        return io.BytesIO(json.dumps(jobs if "/jobs" in req.full_url else runs).encode())
    monkeypatch.setattr(live.urllib.request, "urlopen", fake)
    out = live.runs("o/r", "t")
    assert out["agents.yml"]["conclusion"] == "success" and out["agents.yml"]["id"] == 1
    assert out["publish.yml"]["status"] == "in_progress" and out["publish.yml"]["runner"] == "DU015-publish"


def test_answer_survives_a_token_without_actions(monkeypatch):
    def fake(req, timeout=0):
        if "/actions/" in req.full_url:
            raise live.urllib.error.HTTPError(req.full_url, 403, "no", {}, None)
        return io.BytesIO(b"[]")
    monkeypatch.setattr(live.urllib.request, "urlopen", fake)
    a = live.answer("o/r", token="t")
    assert a["ok"] and a["runs"] is None


def test_page_data_carries_the_map(monkeypatch):
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    data = dashboard.collect()
    assert data["workflows"] and data["drift"] == [] and data["runs"] is None
    assert all(b["map"]["chain"] for b in data["brands"])


def test_schedules_come_from_heartbeats_and_the_chief_of_staff_shows(monkeypatch, tmp_path):
    (tmp_path / "founder").mkdir()
    (tmp_path / "founder" / "heartbeats.json").write_text(json.dumps({
        "autopilot": {"models": {"voice": "haiku"}},
        "roles": {"voice": {"enabled": False, "cron": "0 9 * * 1"}, "chief-of-staff": {"enabled": True, "cron": "0 7 * * 1"},
                  "growth": {"enabled": True, "cron": None}}}))
    monkeypatch.setattr(config, "ROOT", tmp_path)
    out = {r["id"]: r for r in dashboard._with_heartbeats([{"id": "voice", "title": "Voice", "reports_to": "chief-of-staff"}])}
    assert out["voice"]["cron"] == "0 9 * * 1" and out["voice"]["enabled"] is False and out["voice"]["model"] == "haiku"
    assert out["chief-of-staff"]["cron"] == "0 7 * * 1" and "growth" not in out   # only who the team reports to
    assert dashboard._agents(list(out.values()), [], {})[0]["status"] == "paused"
