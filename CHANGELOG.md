# Changelog

Each version is tagged `v<version>` with a GitHub release when `version` in `engine.json` changes on main
(the `engine-release` workflow). Brand repos take a version with `python tools/engine.py upgrade --ref v<version>`,
or the latest main with a plain `upgrade` (the Monday pull request).

Raise the version with every change worth announcing: the last number for fixes, the middle one for new features,
the first one for changes that need a brand repo to do something by hand (say what, here).

## 0.1.1 (2026-12-20)

- numpy is now a listed dependency, and the governance check installs PyYAML, so both run on GitHub's own runner.

## 0.1.0 (2026-12-20)

- First public engine: channelkit (QA, budget caps, rendering in five modes, voice, publishing to YouTube, TikTok,
  Instagram and Facebook, analytics, dashboard), the agent team (11 channel agents and a chief of staff, with their
  skills and hooks), upgrades from this repo, and the guided install (INSTALL.md).
