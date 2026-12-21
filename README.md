# Agentic Social Media Studio

An engine for agent-run, faceless short-video channels. AI agents find topics, write and fact-check scripts,
voice them, make the video, check it against a quality bar and publish it to YouTube, TikTok, Instagram and Facebook
within caps you set. You approve what you want to approve.

**One brand, one repo.** Every brand gets its own repo made from this one: its own agents, budget, secrets,
approval inbox and filming machine. Nothing is shared between brands, so one brand can never slow down or leak
into another. This repo holds only the engine. It has no brand of its own.

## Install

**Not technical? Follow [INSTALL.md](INSTALL.md).** You paste one prompt into Claude Code (or another AI
assistant that can run commands) and it sets everything up, asking you simple questions on the way.

## Start a brand (by hand)

1. **Use this template** on GitHub (or clone it) to make your brand's repo. Keep it private.
2. `pip install -e .[dev]` and install FFmpeg.
3. `python -m channelkit.guide recommend` turns your intention (why, topic, camera, time, budget) into a
   suggested setup; `python -m channelkit init --own-repo` takes those choices (who is on screen, look, voice,
   filming machine, script shape), writes `brands/<your-slug>/` and makes that brand the default.
4. Follow [docs/new-brand.md](docs/new-brand.md): fill in the brand guide, add secrets, choose a filming machine,
   make one sample video, then turn the workflows on.

## How videos are made

Set `production.mode` in your brand's `config.yaml` (`python -m channelkit modes` lists them):

| Mode | What | Where it renders |
| --- | --- | --- |
| `cards` | Stills with motion and text cards | GitHub's runner or any laptop (FFmpeg) |
| `motion2d` | 2D motion graphics: kinetic text, flows, screenshots | GitHub's runner or any laptop |
| `footage_edit` | Your own raw footage: cuts, captions, music | GitHub's runner or any laptop |
| `ar` | A 2D mascot over realistic shots (Remotion) | GitHub's runner with Node |
| `film3d` | A 3D film in Blender with a 3D mascot | Your own Mac (self-hosted runner) or a rented GPU (RunPod, capped monthly) |

## Getting upgrades

The engine keeps improving. In your brand repo:

```
python tools/engine.py upgrade            # the latest engine; your brand folder, founder/, videos/ and data/ are never touched
python tools/engine.py upgrade --dry-run  # see what would change first
```

The `engine-upgrade` workflow does this every Monday and opens a pull request for you to review.
See [docs/upgrade.md](docs/upgrade.md).

## The agent team

Every brand repo starts with the full team, the same one the first brand runs on, and needs no plugin:

- **Eleven channel agents** that make the videos: trend scout, format analyst, hook scorer, scriptwriter, fact
  checker, voice, visuals, editor, packager, QA and policy, publisher and analyst. Missions, budgets and schedules:
  `founder/roles.json`, `founder/heartbeats.json`, `brands/<slug>/roles.json`.
- **A chief of staff** (`.claude/agents/chief-of-staff.md`) that plans the work, runs the weekly review and takes
  every agent's escalation.
- **The skills they all follow** (`.claude/skills/`): heartbeat, claim, coordinate, handoff, gate, record-decision,
  product-cycle, weekly-review and more, plus session hooks for the context guard (`.claude/hooks/`).
- **The machinery:** autopilot, tickets, founder gates and the dashboard (`tools/`, `.github/workflows/`).

## Layout

| Path | What |
| --- | --- |
| `channelkit/` | The engine: policy and QA, budget caps, rendering, voice, stock footage, publishing, analytics, dashboard, CLI |
| `renderers/` | Remotion (`ar`), Blender (`film3d`) and AI-video renderers |
| `skills/yt-*` | Writing and analysis skills from [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) (MIT) |
| `brands/_template/` | What `channelkit init` and `new-brand` copy for a new brand |
| `tools/` | Autopilot, tickets, heartbeats, gates and dashboard; film queue, learning loop, format watch; `engine.py` (upgrades) |
| `.github/workflows/` | Publishing, analytics, comments, covers, filming and upgrades; everything is off until you set `STUDIO_LIVE` |
| `founder/`, `.claude/`, `.codex/`, `AGENTS.md` | The agent team: protocol, roles and budgets, skills, agents, hooks, gates |
| `engine.json` | Which paths are the engine (what upgrades replace) |

## Safety built in

Hard limits in code: daily caps, subtopic spacing, a similarity check, sourced numbers, no sensitive advice, never
made for kids, AI disclosure on every platform, and money caps (`channelkit/budget.py`).
`python -m channelkit kill-switch on` stops publishing at once. Secrets live only in repository secrets, never in files.

## Licence

MIT, see [LICENSE](LICENSE): anyone may use, change and share the engine, including commercially, as long as they keep
the copyright notice. The `skills/yt-*` folder keeps its own MIT licence ([skills/LICENSE-youtube-agent-skill](skills/LICENSE-youtube-agent-skill)).

## Run

```
pip install -e .[dev]
python -m pytest -q
python -m channelkit brands
python -m channelkit new "Why do phones die faster in the cold?" --kind short
python -m channelkit qa <id>
python -m channelkit publish <id>          # dry run; --live needs the platform secrets
```
