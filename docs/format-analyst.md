# Format analyst: the daily competitor watch

The founder's ask (2026-12-16): an agent that checks the best faceless science Shorts channels **every day**, pulls
out concrete format and execution lessons (hook, pacing, visuals, voice, captions, titles, structure) and puts them
into our pipeline by itself, with a short daily summary on the channel dashboard. The template is the manual gap
analysis of 2026-12-16 (a comparison with a leading channel in the format).

**The goal behind every run (the founder 2026-12-20):** retention is the channel's main goal. Look for what moves
our two retention numbers, and report on them every day:

| Number | Ours (20 Dec) | Now | Next | Breakouts |
|---|---|---|---|---|
| Stayed to watch (didn't swipe away) | ~45% channel, best 61% | 60%+ on every Short | 70% | 70 to 90% |
| Average % viewed | 43 to 72%, median 56% | 60%+ | 70%+ | 70 to 100%+ (rewatches) |

Stayed to watch is decided by frame 0 and the first line, so the browser pass looks hardest at the winners' first
3 seconds. Average % viewed is the middle and the ending: holding the answer back, the pace, the loop. Every lesson
carries `moves` (`stayed_pct`, `averageViewPercentage` or `rewatch`), and a lesson that moves neither waits behind
one that does. The day's summary opens with where ours stand on both numbers and whether yesterday's change moved
them (`data/<brand>/insights.md`, Retention goal).

Role: `format-analyst`. One ticket a day, opened by the autopilot (`python tools/format_watch.py ensure`).

## Each run

1. **Sweep.** `python -m channelkit competitors` writes `data/<brand>/competitors/<today>.json`: each
   watched channel's recent Shorts (views, length, title shape, posts a day, outlier score against its own median),
   this week's breakout Shorts in the niche, and the same numbers for our channel. Watched channels:
   `brands/<brand>/competitors.json`.
2. **Look.** Open the top 3 outliers of the day (channel tops and breakouts) on YouTube with WebFetch: title,
   description, and anything the page shows about the first seconds. YouTube blocks downloads from the cloud, so
   never claim a cut count or a frame you did not see: write "estimate" next to anything not measured.
2b. **Browser pass (when the founder's computer is linked).** Claude's built-in browser on the founder's computer is
   signed in to YouTube Studio, so it can see what the API and WebFetch cannot. Work in a tab of your own, never the
   one the founder is using, and only read: never change a setting, video or schedule in Studio.
   - **Our numbers:** for each Short of the last 7 days open
     `studio.youtube.com/video/<id>/analytics/tab-overview/period-default` and read "Stayed to watch", average % viewed,
     views, Shorts-feed share and likes, and the second where the retention graph falls hardest.
   - **Their first seconds:** open each top outlier as `youtube.com/watch?v=<id>` and run
     `tools/browser/short_probe.js` with the browser's JavaScript tool. It returns the first line from the captions,
     the cut count and average shot length (frame difference every 0.5 s, first 45 s) and lays a strip of frames at
     0.1, 1, 2, 3, 5 and 8 s over the page: take one screenshot of it to see the opening.
   - **Every competitor, every day (founder 2026-12-18):** probe the top Short of each watched channel in
     `brands/<brand>/competitors.json` and the top 3 breakouts, not only the biggest outliers. When a
     breakout channel beats its median by 10x or more twice in a week, propose adding it to the watchlist in the PR.
   - **Studio Research breakouts (founder 2026-12-20):** open
     `studio.youtube.com/channel/<our channel id>/analytics/hub_research` and read "Shorts getting more views than
     usual" and "Videos getting more views than usual" (scroll so every card loads). These are the niche's breakouts
     from any channel, not only the watchlist. Probe the top 5 body or science Shorts there (by outlier score, the
     "14x" on the card) the same way, and get each one's channel handle from
     `youtube.com/oembed?url=https://www.youtube.com/shorts/<id>&format=json` (author_url). Record them in
     browser-watch as `research` (title, channel, handle, outlier, views, age, and why it broke out: hook, first
     frame, topic). Topics that break out go to the scriptwriter as candidates in voice.md's Next up list.
     A channel seen in Research twice in a week, or once at 20x or more, joins the watchlist in the same PR with its
     reason; drop a watched channel after 3 weeks with no Short above 3x its median.
   - **Engagement and subscribers:** on each probed Short note likes and comments per 1,000 views, whether the
     script or captions ask for a comment or a follow (and the exact words), the pinned comment, and the
     description's first line. In Studio, add subscribers gained per Short. Lessons about these go in the
     `ending` or `titles` area; a call to subscribe must stay inside the no-end-card rule (no extra seconds).
   - Run the probe on our own best and worst Short of the week too, so every lesson compares like with like.
   - Write everything to `data/<brand>/browser-watch/<today>.json` (`ours_studio`, `probes`, `read`).
     Numbers from the probe count as measured; say "browser" in the evidence `fact`.
   If the browser is not reachable, skip this step and say so in the summary.
3. **Lessons.** Update `data/<brand>/format-lessons.json`. For each pattern you see, add an evidence
   entry (`source` link, `channel`, `seen` date, `fact` with the number) to the matching lesson, or start a new
   lesson with an `area` from: hook, length, ending, pacing, visuals, captions, voice, titles, topics, cadence.
   A lesson is one change we could make, said as a rule ("End every title with one emoji").
4. **Guard.** `python -m channelkit competitors --lessons` says what each lesson may do today:
   - `watching`: keep collecting evidence (3 videos, 2 channels, 2 different days at least)
   - `wait`: an A/B experiment of the publisher-analyst is measuring that area, or another lesson is on trial
   - `blocked`: we tried it and undid it, it contradicts a change our own numbers kept, or it needs the founder
   - `ready`: apply it (step 5)
5. **Apply, at most one lesson a run, and only a `ready` one.** On a branch, write the rule where the role that
   follows it reads it: script and film rules in `docs/explainer-3d-brief.md`, titles and packaging in
   `brands/<brand>/voice.md`, the publish bar in `docs/quality-bar.md`, a check QA can run in
   `channelkit/policy.py` (with a test). Add the experiment `competitors.experiment_for(lesson, tomorrow)` gives you
   to `data/<brand>/experiments.json`, set the lesson's `status` to `applied` with
   `applied: {date, pr, files, experiment}`, and open the pull request with the evidence in its body. The autopilot
   merges it when its checks pass. Our own numbers then judge it: the publisher-analyst keeps or undoes it.
6. **Summary.** Replace `summary` in today's competitors file with 2 or 3 plain sentences: the strongest thing the
   winners did today, how far we are from it, and what you applied or why nothing moved. List the lessons you
   touched in `lessons_today`. The channel dashboard shows both.

## Rules

- Evidence first: every number in a lesson or summary comes from the sweep file or a page you opened, with its link.
- Our numbers beat theirs. Never contradict an experiment that is `running` or `kept`; never re-apply one that was
  `undone` (the founder can, by setting `retry_of` on the lesson).
- One change at a time, so each one can be measured. A quiet day with no change is a good day.
- Never copy a video: lessons are about format (length, hook shape, pacing, captions, title shape), never a script,
  a shot or a character. The mascot stays our narrator (YouTube limits mass-produced look-alike AI content).
- Founder gates still apply: anything that spends money (paid AI shots), raises the posting rate in
  `brands/*/config.yaml`, or changes a budget goes on a ticket for the founder instead (`needs_founder: true` on
  the lesson).

## Style presets (ticket #302)

A style preset turns one winning competitor Short into numbers the visuals and editor roles can apply to our own
Short. Files live in `data/<brand>/style-presets/<id>.json`; the first is `fast-cut-demo.json`.

Fields: `source` (url, channel, outlier and why it won, where it was measured), `numbers` (length_s, avg_shot_s,
cuts_first_3s, words_per_second, each with a tag: measured (API or browser) or unverified), `look` (palette, light,
camera_moves, caption_style, hook_shape, described in our own words), `apply_as_ours` (targets in our look, and the
default to compare against), `never`. Rules: only pick a clip that beat its channel median; an unseen field says
"unverified"; never copy footage, characters, script or captions.
