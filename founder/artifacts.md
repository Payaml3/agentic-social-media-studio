# Live views

Views are generated from the repo and never edited as the source. `publish-views` republishes only rows whose sources changed since the last published commit, on the Monday scheduled task. Comments on a view become proposed edits in the repo.

| View | Artifact type | Slug | Sources | Last published commit |
| --- | --- | --- | --- | --- |
| Brand dashboard (backup of pm.<domain>) | Page | | founder/, specs/, tools/build_dashboard.py | |
| Brand progress | Data (dashboard) | | founder/roadmap.json, founder/traceability.json | |
| Brand AI team | Team view page | | founder/team.json | |
| Business docs | Docs | | founder/business-context.md, founder/brand.md, founder/status.md | |
| Design system | Design System | | design/tokens.json | |
