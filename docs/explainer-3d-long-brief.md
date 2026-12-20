# Brief for one chapter of the weekly long video (explainer-3d on the Mac)

The weekly long video (B-05, founder 2026-12-17) is one 3D film of 8 to 12 minutes in 16:9, made one chapter at a
time. The `explainer3d` workflow gives you this brief **after** `docs/explainer-3d-brief.md`: follow that brief in
full, except where this one says otherwise. Where they differ, this one wins.

## The job

Film **one chapter** of the long video `videos/$BRAND/$VIDEO`, chapter `$CHAPTER` of `$CHAPTERS`.

- Project folder: `$E3D_WORK/$VIDEO/chapters/NN/` (NN = the chapter, two digits). The workflow has already put
  the chapter's own inputs there with `python -m channelkit long prepare`:
  `script.json` (this chapter's beats only, with `chapter.title`), `words.json` (its word timings, from 0 s) and
  `narration.mp3` (its slice of the long narration). Use these, never the whole video's files, and do not run
  `channelkit words` or `channelkit voice` yourself.
- Earlier chapters of the same video are in the sibling folders. Reuse their scenes, models, materials and the mascot's
  set wherever the story returns to a place: the whole video is one world.
- Hand back `chapters/NN/chapter.mp4` (1920x1080, 30 fps, -14 LUFS from the skill's own loudness step), and
  keep the chapter's `qc/` reports and `DECISIONS.md` beside it. Do not write into `videos/` and do not run
  `channelkit master`: the workflow joins the chapters and masters the whole film.

## The same look as the Shorts

Everything in the main brief's "The look of the founder's sample film" and "Information on screen" sections holds:
the dark world lit by the idea, real things at real scale, the anatomy model for body topics, glide paths,
text and numbers in the world. A viewer who knows the Shorts must know the channel in one frame.

## What changes for a long film

| The Shorts brief says | A long chapter does instead |
|---|---|
| 9:16, 1080x1920 | 16:9, 1920x1080. Compose for a wide frame: the subject on a third, the mascot on the other |
| 18 to 22 shots in 35 s, a new shot every 1.5 to 2 s | A new framing every 4 to 6 s inside a glide path, a hard cut every 15 to 30 s between places. Something new (a label, a counter step, a path) still arrives every 3 to 4 s; `info_every_2s` becomes `info_every_4s` in `qc/prerender.json` |
| One-shot hook in the first 3 to 4 s | Chapter 0 only: the same one-shot hook, the moment itself, no title. Other chapters open on a wide establishing glide into their place. When a beat's scene has `exterior_open: true` (founder 2026-12-17), that glide starts outside, on the subject in its world (the plane in flight above the clouds), in 2 to 3 s, and flies in to the shot the beat describes, the mascot included; the same model and sky are reused from chapter to chapter, only the light changes |
| the mascot in 2 or 3 shots, never the first | the mascot is the host: he opens every chapter after the first (a short framing of him, talking, the chapter's question in his words), and comes back at most twice more in the chapter |
| No end card; the last line loops into the first | The last chapter ends on the mascot asking the one real question for the comments (voice.md). No subscribe card, no loop |
| Word-by-word captions burned in | No burned-in captions. YouTube's own captions serve a long video; the picture stays clean. Text in the world stays |
| Text sizes on a 1920-tall frame ("Text a phone can read") | The same share of the frame height on the 1080-tall frame: labels at least 49 px, notes at least 15 px. Check the stills at 640x360 |
| Time labels big and centred | The same, and also the chapter title in the world (a sign, a screen, a glowing label) in the chapter's first 3 s |
| Render time: about 7 hours per film | About 6 hours per chapter. Use `standard` when `--estimate` says `sharp` takes more than 4 hours; say which and why |
| Music bed at 0.25 | 0.18: a long film is listened to for minutes, the voice must never tire the ear. Keep the bed under every pause |
| One Earshot sound per shot | One per framing that shows a new thing; whooshes only on hard cuts |

## Hand back

The workflow checks `chapters/NN/chapter.mp4` and its `qc/prerender.json` and render reports. When this was the
last chapter, the workflow joins all chapters (`channelkit long assemble`), masters the film to -14 LUFS, makes
the 16:9 thumbnail and the chapter list for the description, and runs QA. You do not do any of that.
