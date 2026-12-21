# Set up your brand

One repo is one brand, with its own agents, budget, approval inbox and filming machine. Nothing is shared with any
other brand. The engine (`channelkit/`, the tools, the workflows) knows nothing about your brand: everything
brand-specific lives in `brands/<slug>/`, and upgrades never touch it.

| File | What |
| --- | --- |
| `config.yaml` | Name, owner, niche, audience, goal, publishing, look, voice, filming machine, script rules, budget caps |
| `brand.md`, `voice.md` | The brand guide and the voice every writing agent uses |
| `roles.json` | The agent roles, their budgets, rules and first tasks |
| `mascot/` | Your host's character sheets, if you have a host |

Outputs go to `videos/<slug>/` and `data/<slug>/`.

## 1. Choose with the guide

Your AI assistant asks about your intention first, one question at a time (`python -m channelkit.guide questions`):
why you make videos, the topic, the audience, whether you want to be on camera, your time and your budget, and a
channel you like. Then it runs `python -m channelkit.guide recommend --why ... --on-camera ... --time ... --money ...`,
explains the pick in plain words, and lets you change anything. Every option, rule and source is in one file,
`channelkit/setup_guide.yaml`; `python -m channelkit.guide choices` prints them all.

**Who is on screen** (`--presenter`)

| Choice | What you get | Look it goes with |
| --- | --- | --- |
| `faceless` | Nobody: visuals, text and a voice | motion2d, cards, film3d |
| `cartoon_2d` | Your own 2D cartoon host | ar, motion2d |
| `cartoon_3d` | Your own 3D cartoon host | film3d |
| `own_face` | You, filmed on your phone; the agents edit | footage_edit |
| `hands_screen` | Your hands or screen, no face | footage_edit, motion2d |

There is no realistic AI avatar: it needs a synthetic-media label on YouTube, and viewers trust a real presenter
or an obvious cartoon more.

**How videos look** (`--mode`): `motion2d` (moving text, icons, diagrams), `cards` (photos and stock clips with
motion), `ar` (your 2D host over real shots), `film3d` (3D explainer animation), `footage_edit` (your own footage).
Everything but `film3d` renders free on GitHub.

**Voice** (`--voice`): eight free voices that allow commercial use; listen with `python -m channelkit.guide voices`.
Or `clone` (your voice, from a 30 to 60 second recording; made on a Mac), `record` (you record each script), or
`google` (free tier, needs a Google key). A free voice downloads by itself the first time it speaks, or now with
`python -m channelkit.guide get-voice <voice>`.

**Script shape** (`--script`): `explainer` (the first brand's proven format: about 35 s, the claim in the first
1.5 s, the payoff at 50 to 75% of the way in, fast cuts, a loop back to the start, a headline, one person's story), `story`, `tutorial`,
or `free` (no rules). It becomes `script_rules:` in `config.yaml`, where you can change any number later.

## 2. Create the brand

```
python -m channelkit init --own-repo --yes --slug <slug> --name "<Name>" --owner "<you>" --niche "<niche>" \
  --audience "<who>" <the flags from guide recommend> --platforms youtube,tiktok --accent "#FF7A1A"
```

It writes `brands/<slug>/`, makes it the default brand, and checks the result. Bad answers create nothing.

## 3. Filming

2D looks need nothing: GitHub's free machines make them. 3D films (`--mode film3d`) need one of these:

- **Your own Mac** (`--film mac`): Apple silicon, free, and on when films are made. `init` lists your brand in
  `brands/MAC`. Then connect the Mac to GitHub as a self-hosted runner (your repo, Settings, Actions, Runners,
  New self-hosted runner, macOS, ARM64; your assistant runs the commands) and add the repository variable
  `FILM_MACHINE` = `mac`. The `explainer3d` workflow then films on it.
- **A rented GPU** (`--film gpu --gpu-cap 30`): RunPod, a few cents to about a dollar a video. Add the
  `RUNPOD_API_KEY` secret. A run is refused before it starts if the month's spend would pass your cap
  (`production.render3d.runpod.monthly_usd_cap`), and the pod is always deleted afterwards.

## 4. Your host (only with a cartoon host)

- 2D: three poses as PNGs and `poses.json` in `brands/<slug>/mascot/puppet/`.
- 3D: a `brands/<slug>/mascot/mascot3d.py` that builds your character in Blender; without one, films use the
  engine's plain default host.

## 5. Fill in the brand

Write `brand.md` and `voice.md` (tone, topics, words to avoid), and edit the agents' missions in `roles.json`.
Edit `founder/project.json` (name, one line) and `founder/goals.json` (the goal). The agent team, its skills and
hooks are already in `.claude/`; nothing else needs installing.

## Secrets (repository secrets, never in files or chats)

| Secret | For | Cost |
| --- | --- | --- |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | Uploads and analytics (`python -m channelkit youtube-auth`) | free |
| `CLAUDE_CODE_OAUTH_TOKEN` | The agents (`claude setup-token`) | your Claude plan |
| `PEXELS_API_KEY`, `PIXABAY_API_KEY` | Free stock footage | free |
| `RUNPOD_API_KEY` | Only with 3D films on a rented GPU | within your cap |
| `GOOGLE_TTS_API_KEY` | Only with Google voices | free tier |
| TikTok and Instagram tokens | Posting there (`docs/instagram-setup.md`, `docs/facebook-setup.md`) | free |

## Variables (Settings, Secrets and variables, Actions, Variables)

| Variable | Value | What it does |
| --- | --- | --- |
| `BRAND` | your slug | which brand the workflows run |
| `STUDIO_LIVE` | `true` | switches the scheduled agents and publishing on; until then nothing runs or posts |
| `FILM_MACHINE` | `mac` | only with 3D films on your own Mac |

## Before the first upload

- `python -m channelkit voice <id>`, `render <id>` and `qa <id>` pass on a real sample video.
- `publishing.shorts` and `publishing.long` are what you want (everything starts waiting for your approval).
- The `budget:` caps match your plan.
- The kill switch works: `python -m channelkit kill-switch on`, then `publish <id>` refuses.
