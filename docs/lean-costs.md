# Lean mode: running with no income

Prices checked on 2026-12-10 from public pricing pages and guides. Check them before subscribing.

## Monthly cash cost

| Item | Lean choice | USD a month |
| --- | --- | --- |
| Higgsfield | Plus (about 1,000 credits; image models unlimited on Plus, per Higgsfield's guide) | about 49 |
| Claude (the agents) | Pro subscription via `CLAUDE_CODE_OAUTH_TOKEN` (usage limits slow the agents; Max if they throttle) | 20 |
| Narration | Piper, local and free (Google TTS free tier as an upgrade) | 0 |
| Motion footage | Pexels and Pixabay, free for commercial use | 0 |
| Dashboard | Vercel Hobby or Cloudflare Pages + Access, free tiers | 0 |
| GitHub | Free plan (Actions minutes are enough for the dashboard and checks) | 0 |
| **Total** | | **about 69** |

## Where Higgsfield credits go (lean caps in `config.yaml`)

| Per video | Before | Lean |
| --- | --- | --- |
| Long video: narration | about 27 credits (Higgsfield voice) | 0 (Piper) |
| Long video: AI clips | up to 8 x 35 = 280 | at most 1 x 35, only if no stock clip or still shows the idea |
| Long video: mascot stills | 0.75 each | unlimited on Plus |
| Short | narration plus stills | 0 to 6 credits; Shorts made from the long video cost nothing |

At the starting cadence (3 long videos and 14 Shorts a week) that is roughly 13 x 35 = 455 credits a month at most,
under the 950-credit cap, which leaves room to ramp up without a bigger plan. `channelkit spend` refuses any
generation that would pass the per-video or monthly cap, and QA fails a video that went over.

## OpenMontage review (github.com/calesthio/OpenMontage)

- **What it is:** an open-source agentic video production toolkit (Python tools plus a Remotion composer) with
  adapters for about 40 providers. Last commit 2026-12-09, so it is active.
- **Licence:** AGPL-3.0. Fine to use as a separate tool; copying its code into this repo would put this repo
  under the AGPL. Its Remotion composer also needs a Remotion licence for companies over 3 people (free for a solo founder).
- **Safety:** no install-time scripts or telemetry found in a quick review; heavy dependencies (FastAPI server,
  Node, many provider SDKs). Treat it as untrusted: don't run it with production secrets.
- **What saves money is not the tool but its free providers:** Piper (offline voice), Google TTS's free tier, and
  Pexels/Pixabay stock footage. We adopted those ideas directly, in our own code (`channelkit/tts.py`,
  `channelkit/stock.py`), so we get the saving without the AGPL code, the second pipeline, or its dependencies.
- **Saving:** narration drops from about 27 credits per long video to 0, and paid AI clips drop from up to 8 to at
  most 1. In practice, Higgsfield becomes the mascot-stills provider plus the odd hero clip.
