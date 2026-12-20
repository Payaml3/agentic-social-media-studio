# mascot-ar: the AR-style Short template

The brand's cartoon mascot over realistic shots: tracked labels on the real detail, kinetic text, word
captions, a talking face driven by the narration, synthesised music and sound effects. This is the
standard Short format (`style.format: ar` in `brands/<brand>/config.yaml`).

```
python -m channelkit ar <video-id>               # build props + mix, then render to videos/<brand>/<id>/render/short.mp4
python -m channelkit ar <video-id> --props-only  # just write public/<id>/props.json (preview with npm run studio)
```

Setup once: `cd renderers/mascot-ar && npm install` (Remotion 4, React 18). Remotion is free for individuals and
companies of up to 3 people; a larger company needs a Remotion company licence. This folder is our own code,
not OpenMontage (AGPL), which stays a separate tool.

## What it needs from the video folder

- `narration.mp3` or `narration.wav`
- `script.json` with a `scene` on every beat (below); images under `assets/`
- the brand's puppet: `brands/<brand>/mascot/puppet/pose0.png`, `pose1.png`, `pose2.png` (transparent
  background, blank screen) and `poses.json` with each pose's size and `screen` box `[x0, y0, x1, y1]`.
  pose0 = neutral, pose1 = pointing, pose2 = arms up / surprised.

Timing is automatic: the beat's scene starts on its first spoken word (silence detection, no paid API),
then a 2-second brand end card is added.

## Scene schema (one per beat)

| key | meaning |
| --- | --- |
| `kind` | `photo` (full-bleed realistic still), `slam` (big text over a photo), `diagram` (a registered diagram over a blurred photo) |
| `img` | `assets/<file>.png`, 9:16 realistic still |
| `dim` | blur and darken the photo (behind diagrams and slams) |
| `zoom` | push-in speed per frame (default 0.0008; 0.004 for a fast hook push) |
| `marker` | `{x, y, label}`: tracking box on the real detail, x and y as fractions of the image |
| `counter` | `{to, suffix}`: number counting up, e.g. 35,000 FT |
| `slam` | `{text, accent, y?, size?}`: kinetic text, `accent` is the word in the accent colour |
| `slam2` | same plus `after` (seconds): a second slam later in the same beat |
| `fog` | `on` or `clear`: white fog over the photo, static or clearing |
| `diagram` | `{name, props}`: a component in `src/diagrams/` (e.g. `panes`) |
| `mascot` | `small` (default, bottom left), `big` (centre, for slams), `none` |
| `pose`, `expr` | starting pose 0-2; face `talk`, `curious`, `shocked`, `laugh`, `skeptic` |
| `caption` | `bottom` (default), `top` (when the subject is low in the frame), `none` |
| `sfx` | `[{kind, offset}]`: `whoosh`, `pop`, `ding`, `crack`, `hiss`, `drill` (whoosh and pop are added automatically) |

Rules of thumb: open on the real thing with a marker in the first frame; change something on screen every
1 to 2 seconds (split long sentences into beats); keep text and the subject out of the right-hand 160 px
(Shorts buttons) and the bottom 300 px; never show real people's faces in realistic stills.

Example: `videos/<brand>/20261210-why-is-there-a-hole-in-your-plane-window/script.json`.
