# Quality bar for Shorts (AR style)

> Since 2026-12-14 every Short is a 3D film from the Mac. Its rules (about 35 s, hook gate, 15 to 20 shots, the mascot in
> 2 or 3, no title or end card, loop, captions, sound) are in `docs/explainer-3d-brief.md` and QA enforces them
> (`check_script_shape`, `film.check`); a script needs hookscore 81+ to be filmed (`min_hook_score_film`). The AR
> rules below still run as QA's "style" check (14 words a beat, a scene per beat) and stay the bar for AR Shorts.

**Target (founder 2026-12-17): 80% "Stayed to watch"** in Studio (engagedViews / views; `tools/learn.py` lists
every Short against it in `data/<brand>/insights.md`). Our first Shorts sat at 15 to 58%; the next step is 65% (founder agreed 2026-12-17). The levers are the first
frame (`first_frame_readable`) and the first line (`strangest_claim_first`) of the pre-render gate.

The standard every Short must meet before it can publish. The reference is
`videos/<brand>/20261210-why-is-there-a-hole-in-your-plane-window/` (founder rated the style "liked it",
10 Dec 2026; our own rating about 7/10). Template and scene schema: `renderers/mascot-ar/README.md`.

## Enforced by QA (`channelkit qa`, check "style (AR quality bar)")

- Chosen hook scores at least 65 with `skills/yt-script/hookscore.py` (limits in `style.quality` of the brand config).
- Every script beat has a scene; no beat runs over 14 words, so something changes on screen every 1 to 3 seconds.
- The first frame shows the real thing: a realistic photo with a tracking marker or a counter.
- At most 3 AI (realistic) stills per Short, only for details no free photo shows; every realistic asset is flagged. Any AI visual or AI voice (so every the mascot video) is labelled on every platform: YouTube "altered or synthetic content", TikTok "AI-generated", Instagram "AI info". QA fails an upload without the label (founder 2026-12-11).
- 3D shots (founder 2026-12-11): pick the Blender kit, focus and camera move from the story for each beat (renderers/blender/README.md); a busy, lit world, never a lone object on a plain background. Check `render3d --preview` stills before the full GPU render.
- Plus the existing checks: 30-45 s (`production.short_seconds`), every claim with an opened and checked source, no sensitive advice,
  originality, subtopic spacing, daily caps, credit caps.

## Checked by the QA agent by eye (watch the render once)

- The hook works with the sound off: text on screen says the surprising thing in the first 2 seconds.
- Nothing important under the Shorts buttons (right 160 px) or the caption bar (bottom 300 px).
- the mascot changes pose, talks with the voice and never covers the subject of the shot.
- The ending loops back to the opening line.
- No real person's face in any realistic still; nothing in a still contradicts the facts (e.g. the hole on the wrong pane).

## Scorecard (QA agent writes it into qa.json notes)

| Part | Reference score |
| --- | --- |
| Hook (first 2 s) | 8 |
| Script and facts | 8 |
| Visuals | 7 |
| Pacing | 7 |
| the mascot | 6 |
| Voice | 5 |
| Music and sound | 5 |

A Short scoring below the reference in any part goes back to the role that owns it. Raise the reference
when a better video ships.
