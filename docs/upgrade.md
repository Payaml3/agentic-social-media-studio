# Upgrades

`engine.json` lists what the engine is: `channelkit/`, `renderers/`, `skills/`, `tests/`, `brands/_template/`, the
engine's tools, `docs/` and its workflows. An upgrade replaces exactly those paths with the latest copy from the
`upstream` repo, and removes engine files that upstream removed. It refuses an upstream manifest that reaches into
anything a brand owns: `brands/<slug>/`, `brands/DEFAULT`, `brands/MAC`, `founder/`, `videos/`, `data/`,
`README.md`, `AGENTS.md`, `CLAUDE.md`, `HANDOFF.md` and `.claude/`.

## In a brand repo

```
python tools/engine.py version                    # what you run now
python tools/engine.py upgrade --dry-run          # what would change
python tools/engine.py upgrade                    # take main
python tools/engine.py upgrade --ref v0.2.0       # take a tag or commit
python -m pytest -q                               # then commit, or open a pull request
```

The `engine-upgrade` workflow runs every Monday (or from the Actions tab) and opens a pull request titled
"Engine upgrade to <commit>". For this to work, turn on Settings, Actions, General, "Allow GitHub Actions to create
and approve pull requests". GitHub doesn't let its Actions token change workflow files, so that pull request leaves
`.github/workflows/` out. Run `python tools/engine.py upgrade` on your own machine now and then to take those too.

If you changed an engine file yourself, the upgrade overwrites it, and the pull request shows what you'd lose.
Keep brand-specific behaviour in `brands/<slug>/config.yaml`. If the engine can't do something you need, improve
the engine upstream so every brand gets it.

## For the engine's maintainers: improvements from a brand repo

Work often starts in a real brand repo. To bring an improvement back here without the brand:

```
git clone <this repo> && cd agentic-social-media-studio
python tools/engine.py import --from ../<brand-repo> --dry-run   # what would change
python tools/engine.py import --from ../<brand-repo>
python -m pytest -q
```

`import` copies the engine paths from the brand repo. It skips the files this repo owns (`import.own` in
`engine.json`, such as this file, `tools/engine.py`, the README and the test fixtures), skips `import.exclude`, and
rewrites the brand's name, slug and people with the `import.replace` rules. Then it runs `check`, which fails on any
line that still matches `import.forbid`. Fix a miss by adding a rule, never by hand, so the next import repeats it.
Open a pull request; CI runs the tests and `check` again. After it merges, tag a release
(`v<major>.<minor>.<patch>`) so brand repos can pin it.

The agent team's skills, management agents and hooks (`.claude/skills/`, `.claude/agents/`, `.claude/hooks/`)
come from the solo-to-scale plugin. To take a newer version of them:

```
git clone https://github.com/Payaml3/solo-to-scale ../solo-to-scale
python tools/engine.py vendor --from ../solo-to-scale --dry-run
python tools/engine.py vendor --from ../solo-to-scale
```

The tests run against the example brand in `tests/fixtures/`, never against a repo's own brand. When an imported
test starts to expect a new config key, add it to `tests/fixtures/brands/my-brand/config.yaml`.
