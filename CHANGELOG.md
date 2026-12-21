# Changelog

Each version is tagged `v<version>` with a GitHub release when `version` in `engine.json` changes on main
(the `engine-release` workflow). Brand repos take a version with `python tools/engine.py upgrade --ref v<version>`,
or the latest main with a plain `upgrade` (the Monday pull request).

Raise the version with every change worth announcing: the last number for fixes, the middle one for new features,
the first one for changes that need a brand repo to do something by hand (say what, here).

## 0.2.2 (2026-12-21)

- 3D films stay on the filming Mac: it commits each finished film to the publish inbox itself
  (`tools/film_to_inbox.sh`), with no Actions storage. The MPFB install works with the extension-site build, and
  the `mpfb-preview` workflow renders a still of the people to look at before a film.
- Script checks match the Mac's pre-render gate, so a script the Mac would stop on fails QA first: a twist by 4 s,
  the person named by 3 s, no inside-the-body shot before 3 s, a host in 1 to 3 beats (only for brands with a
  host), and no question or instruction as the last line. Each number is a `script_rules:` setting.
- The fact check accepts sources marked `"kind": "cut"` or `"illustrative"`; comment replies show why one was skipped.

## 0.2.1 (2026-12-21)

- 3D films: realistic generic people made with MPFB (MakeHuman for Blender, CC0), installed once on the filming
  Mac (`renderers/blender/people.py`, `install_mpfb.py`); readable places, and face shots when a script asks.
- Script rules follow the first brand's newest lessons: the payoff late (the answer beat at 50 to 75% of the words,
  `answer_at`), fast cuts after the hook, no "it's called..." line, and no question as the last line. Each is a
  `script_rules:` setting a brand can change; the `tutorial` preset keeps an early answer.
- Retention is the goal the analytics, goals and competitor watch report first; film-to-inbox frees Actions storage.

## 0.2.0 (2026-12-21)

- Guided setup: the assistant asks why you make videos, your topic, audience, camera, time and budget, then
  `python -m channelkit.guide recommend` suggests who is on screen, the look, the voice, where to film and the
  script shape, with reasons. Every question, choice, rule and source is in one file, `channelkit/setup_guide.yaml`.
- Plain choices in `init`: `--presenter` (faceless, 2D or 3D cartoon host, your face, your hands or screen; no AI
  avatar), `--voice` (eight free voices that allow commercial use, with samples; `clone`; `record`), `--film`
  (`mac` for your own Mac, `gpu` with `--gpu-cap` for a rented GPU) and `--script`.
- 3D films can now render on the brand's own Mac: `init --own-repo --film mac` lists the brand in `brands/MAC`.
- Script rules per brand: `script_rules:` in config.yaml, defaulting to the first brand's format. QA reads them.
- `python -m channelkit voice <id>` now makes the narration with a free voice too, downloading it on first use.
- The template's default voice is now `en_GB-cori-high` (public domain): the old default, `en_GB-alan-medium`, is
  not licensed for commercial use. **By hand:** if your brand's `tts_voice_id` is `voices/en_GB-alan-medium.onnx`,
  pick another (`python -m channelkit.guide voices`). Run `pip install -e .` once to get Piper.
- docs/new-brand.md is rewritten (the 0.1 copy was garbled).

## 0.1.1 (2026-12-20)

- numpy is now a listed dependency, and the governance check installs PyYAML, so both run on GitHub's own runner.

## 0.1.0 (2026-12-20)

- First public engine: channelkit (QA, budget caps, rendering in five modes, voice, publishing to YouTube, TikTok,
  Instagram and Facebook, analytics, dashboard), the agent team (11 channel agents and a chief of staff, with their
  skills and hooks), upgrades from this repo, and the guided install (INSTALL.md).
