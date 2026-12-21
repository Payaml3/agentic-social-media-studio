# Brief for the 3D film agent (explainer-3d on the Mac)

The `explainer3d` workflow runs this brief with Claude Code on the Mac render box (self-hosted macOS ARM64 runner).
It is our own text. The explainer-3d skill itself lives only on that Mac, in `~/.claude/skills/explainer-3d/`,
under its buyer licence: never copy any part of it into this repository, a ticket, a log or an artifact.

## The job

Make the 3D version of one Short, `videos/$BRAND/$VIDEO`, with the explainer-3d skill, following its `SKILL.md`
step by step with no step skipped, and its `references/look.md`, `pitfalls.md` and `recreate.md`.

- Project folder: `$E3D_WORK/$VIDEO` (outside the repository: frames and the skill's scripts never enter git).
- Narration: the video's `narration.mp3`, already made in the founder's cloned voice by the workflow's voice step. Never generate another voice.
- Script: the beat texts in the video's `script.json`. Word timings: `python -m channelkit words $VIDEO`
  (forced alignment of that exact take), written to the project as the skill asks. The voice step runs first, so the
  timings come from the cloned narration itself. Build `captions.json` and every cut from these timings only. If the
  output says `"aligned": false`, the captions would drift from the voice: stop and fail the run instead of guessing.
- Reference for the look: `$E3D_REF` when it is set (the sample film), read as `recreate.md` says.

## No person in the loop

The founder has asked that the pipeline run on its own. Every point where the skill says to ask the person or wait
for their yes, you decide yourself, and write the decision and the reason into `$E3D_WORK/$VIDEO/DECISIONS.md`:

| The skill asks the person about | What you do instead |
|---|---|
| A reference photo or clip | Use `$E3D_REF` if set; otherwise go on without one |
| Approving the script and the voice | Already approved: use `script.json` and `narration.mp3` as they are |
| Free CC0 assets (Poly Haven) | Download what the scene needs (`assets.mjs get … --yes`) and list them with their licence in DECISIONS.md |
| The look (stills and `compare.mjs` sheet) | Check every still against the 7-line still checklist; fix and re-render until all seven are yes for every shot |
| The motion preview | Look at frames from every stretch: no stop, no lurch, each thing on its word, lens free; fix every `E3D_WARN` from `camera_path` |
| Render time | The Mac makes 3 Shorts a day, so each film has about 7 hours in all. Use `sharp` when `--estimate` says the render takes 5 hours or less, otherwise `standard`; say which and why |
| A render stopped by a time limit | `render.mjs --shots` resumes without redoing frames. If a background job is stopped at its time limit, start `render.mjs --shots` again, and keep doing so until every frame is rendered; then go on with the plate and the rest. Never stop the film there (ears film, 2026-12-16: stopped at 518 of 980 frames) |
| Paid voices or sounds | Never. Only Earshot's offline sound effects and our computed music bed |
| Listening to the mix | You cannot hear it: say so in DECISIONS.md; the QA step checks loudness |

## Our channel rules on top of the skill

- English narration, so English text in the scene and English captions (`lang: en`).
- Captions (founder 2026-12-16): simple, small and white, word by word, low in the frame: no coloured key
  word, no `*word*` marking, no box behind them. They must never cover the picture's subject. Since
  2026-12-17 they are semibold, at least 50 px tall capitals on the 1080x1920 frame, with a dark outline and a
  soft shadow, so they read on a bright picture too (see "Text a phone can read").
- Time labels (founder 2026-12-16): when a beat in script.json has `time_label` ("5 MINUTES LATER", "DAY 7"),
  show it big and centred on that shot's first second, then gone. Body and process topics carry them.
- No title card and no end card (founder 2026-12-16): the film opens on the moment itself and ends on its last
  shot, which loops into the first. No `SUBSCRIBE`/`FOLLOW` card, no logo, no card before the moment. The one
  text allowed over the opening is the headline (next item).
- Headline at the top of the frame (founder 2026-12-17, from the 1M-view sample reel): `headline` from
  script.json, 2 to 6 words in bold capitals, on screen from frame 0 to the end, in the top 20% of the frame
  inside the platform safe zone. The word marked `*like this*` is in colour (warm red or amber), the rest white;
  drop the asterisks. When a beat has its own `headline` ("SOMEONE *ANSWERED*"), swap to it on that beat's first
  word. Lay it on with the captions in the composite, never in the 3D scene, and never over the subject. If
  an older script has no `headline`, write one yourself from the hook, naming the stakes, and say so in
  DECISIONS.md.
- Headline as a question, changing with the story (founder 2026-12-18, the eye-crust Short against the 1M-view
  sample): the headline opens a loop the narration has not closed yet, never the fact or the title said again.
  "HE CAME FOR *A BODY*" makes you ask what happened; "YOUR EYES MAKE *CRUST*" only tells you. Shapes that work:
  a stake ("SHE COULDN'T *OPEN HER EYES*"), a contradiction ("IT'S NOT *DIRT*"), a number with no context yet
  ("*8 HOURS* WITHOUT BLINKING"). Then change it 3 to 4 times in the film, on the beats where the story turns
  (the twist, the answer, the last line), each a new 2 to 6 word line with one coloured word: the sample's ran
  "SOMEONE *ANSWERED*", "*STARVED*", "1 *BUBBLE*". Write the beats' `headline` yourself when the script has none,
  and list all of them in DECISIONS.md.
  With no card the three platform files are the same film: render it once and copy it to the three names.
- Sound effects from Earshot only (see Sound effects below); whooshes quiet.
- `qc.mjs` must end `E3D_QC_CLEAN` on the plate and on each final video, and loudness through `loudness.mjs`.
  The workflow then masters each final file to -11 LUFS (`channelkit master`); do not do that yourself.

## Text a phone can read (founder 2026-12-17)

The founder found the text in the films hard to read. Frames of the ears, farts and belly-button films at phone size
showed why: labels blurred by the depth of field ("FIGHTS GERMS", "JAW", "NOT YOUR CHOICE"), grey labels on a
grey see-through body ("OUTWARD"), labels too small ("1 GENE" at 36 px), a label cut by the frame edge ("WET"),
a label hidden behind the caption, thin captions on a bright picture, and honesty notes 22 px tall. Every word
on screen follows these rules; sizes are the height of a capital letter on the 1080x1920 frame (a long film's
1920x1080 frame scales them by its height):

- **Big enough.** A label, counter or checklist line in the scene: at least 86 px (4.5% of the frame height),
  the one key number or word of a shot 120 px or more. Captions: at least 50 px. Honesty notes ("MAGNIFIED",
  "SIMPLIFIED"): at least 26 px. Headline: as in its rule above. Bold or black weight for labels, never light.
- **Sharp.** A label sits on the camera's focus plane (put it at the focus distance, or move the focus to it):
  never in the blurred foreground or background. No label pops in during a fast sweep with motion blur; it
  appears once the framing settles. Glow on text stays tight: the letters' edges stay crisp, no halo wider
  than a letter's stroke.
- **Contrast.** Bright text (white, or amber for a second label) with a dark outline, and a dark backing plate
  (rounded, about 70% opaque) whenever the picture behind it is bright, busy or see-through. Text the same tone
  as its background (grey on grey, amber on amber) fails.
- **Whole and clear.** The whole word is inside the safe zone (60 px from the sides, out of the top 20% kept
  for the headline and out of the caption band), faces the camera (turned 20 degrees at most), and nothing
  covers it: no object, no caption, no other label. At most two labels in the scene at once.
- **Long enough.** A label is fully readable for at least 1.2 s, plus 0.3 s for each word after the second.
  A counter holds its final value for 1 s.
- **Honesty notes** go in the composite, centred under the headline, white with a dark outline, never as small
  text inside the 3D scene.

Check it on the stills and the motion preview at phone size: scale each shot's still to 360x640 and read every
word on it; a word you cannot read at once fails. Watch each label for its whole hold in the preview. Put the
phone-size stills in `<project>/qc/text-check.jpg` and set `"text_legible"` in `qc/prerender.json`.

## Pre-render gate: everything right before the full render (founder 2026-12-14)

The full render is the expensive step; re-renders must be rare. Before `render.mjs` runs the final quality,
check every item below on the cheap stills and the motion preview, fix what fails there, and write the
result to `<project>/qc/prerender.json` (it goes back with `render/3d-film/`). Start the final render only
when every item is true and `hook.score` is 9 or more. QA fails a film without this file or with a false item.

```json
{"hook": {"score": 9, "items": {"payoff_image_first_frame": true, "concrete_claim_by_1_5s": true,
          "text_on_first_frame": true, "no_title_card": true, "fast_cut_hook": true,
          "open_loop_by_3s": true, "no_filler_first_word": true, "you_or_stakes": true}},
 "headline_on_first_frame": true, "first_frame_readable": true, "strangest_claim_first": true, "sig_after_6s": true,
 "you_opener": true, "person_first_frame": true, "shot_pace": true,
 "headline_open_loop": true, "headline_changes": true, "person_by_3s": true,
 "experience_first_line": true, "no_inside_body_before_3s": true, "fits_every_viewer": true,
 "plain_words": true, "loop_lands": true,
 "voice_locked": true, "words_aligned": true, "captions_checked": true,
 "sig_in_shots": true, "sig_talks": true,
 "camera_pace": true, "music_ready": true, "stills_checklist": true, "preview_checked": true,
 "sharp_stills": true, "text_legible": true, "people_mpfb": true, "places_readable": true, "profile": "sharp"}
```

- **Hook (10 points, need 9):** the most surprising image of the film is on screen in the first frame (2: the
  moment itself, already happening, with a visible reaction: the hiccup jolt, the class turning to look, the
  stink cloud and the wrinkled nose; never a calm establishing shot),
  the concrete claim of the hook is spoken by 1.5 s (2; the claim is the hook's subject and its verb, e.g.
  "Asparagus makes pee stink": count the time of the verb, not of a later detail), the hook's caption on the
  first frame (1), no title card or logo before the moment (1), the hook cuts 4 to 6 times in its first 3 s, moving on frame 1 (1; see Fast-cut hook), a question left open by 3 s (1), the first
  word is the subject, no filler (1), it speaks to "you" or names what is at stake (1). Score it on the
  preview's first 3 seconds, not on the script.
- **headline_on_first_frame:** the headline with its coloured key word is readable on frame 0 of the preview.
  **first_frame_readable:** a stranger shown frame 0 for half a second could say what it is (an ear, a belly
  button, a man in a cave): the subject is big, lit and recognisable, not an abstract blob, texture or close-up
  that only makes sense later. **strangest_claim_first:** the first spoken line is the strangest true claim
  of the film (the number or the contradiction a viewer would repeat to a friend: "99% of your fart never
  smells", "hiccups can last 68 years"), not the title said again and not a mild fact ("up to 1 in 3 people",
  "1 gene"). Write three first lines, keep the one a 16-year-old would least expect. Both items apply to
  every film from now on (founder 2026-12-17: the target is 80% "Stayed to watch"; the ear-wax Short opened on a
  yellow blob with "1 gene" and 85% swiped away). **sig_after_6s:** the mascot appears in no shot before 6 s, and one of his shots is
  the last one.
- **you_opener (founder 2026-12-18):** the first line puts the viewer in the moment in the second person, and a
  twist lands by 4 s: "When you break your arm, you think the bone just grows back. It doesn't." It is a shape,
  not one phrase: rotate "If you...", "When you...", "Your [body part]...", "You've probably..." and "You think...",
  and never open the same way as the last Short published (read its script). Keep the first beat to 6 words or
  fewer ("When you break your arm,"): the situation spoken by 1.5 s counts as the concrete claim, and the twist
  ("It doesn't.") is the open loop. It works with "Story, not a list": "you" steps into that person's moment.
  Evidence: the 4 competitor Shorts at 1.2M to 6.4M views measured on 2026-12-18 all open this way
  (`data/<brand>/browser-watch/2026-12-18.json`); our "Bone heals with no scar" kept 14.8%.
  **person_first_frame (founder 2026-12-18):** frame 0 shows a person, or a hand, arm or face, already doing the
  thing the first line says (falling, touching, swallowing), big and lit. Use the library's realistic generic
  people and the anatomy model's hands and faces; a paid AI shot still needs the founder's spend approval. A
  close-up of the body part alone passes only when there is no action to show (the belly-button Short, 60.6%).
  **shot_pace (founder 2026-12-18, faster 2026-12-20):** after the fast-cut hook, a new shot every 0.5 to 1.0 s
  (35 to 60 shots in a 35 s film; see Camera pace), as the winners cut (0.5 to 0.9 s, browser-watch 18-20 Dec). Fast cuts alone do not hold viewers (the ear-wax Short cut every 1.25 s and kept
  11.9%), so this never replaces the hook rules.
- **headline_open_loop, headline_changes and person_by_3s (founder 2026-12-18):** the first headline asks or
  withholds something the first 3 s do not answer (see "Headline as a question"); the headline changes 3 to 4
  times, on the story's turns; the story's person is on screen and named (or given a role: "a nurse", "this
  diver") by 3 s, not first named at 21 s as in the eye-crust Short. QA requires all three from 20 December.
- **experience_first_line, no_inside_body_before_3s and fits_every_viewer (the founder 2026-12-20, retention is the
  channel's main goal: 60%+ stayed to watch now, then 70%):** the first line names something the viewer has seen
  or felt ("Your belly button collects lint.", "Your eyes make crust overnight."), never the answer or the
  mechanism ("Burps are mostly swallowed air." kept 26%, "1 gene sets your earwax type." 10%); the answer waits
  for the answer beat. No shot inside the body (see-through organs, cells, DNA, blobs in a canal) before 3 s: the
  first 3 s show the outside, a person or the body part as the viewer sees it. The first line fits nearly every
  viewer: "If you snore," (40%) loses everyone who doesn't, so open on what all of them do and bring in the
  person who snores as the story. QA requires all three from 22 December.
- **plain_words and loop_lands (the founder 2026-12-20, average % viewed 70%+ and rewatches over 100%):** no line
  names a technical term to explain it ("It's called the photic sneeze reflex." lost 8 points; "slides down to
  your gut bacteria" 5): say what happens and show it, and keep the term, if any, to an on-screen label. The last
  line runs straight into the first line, so the cut back to frame 0 sounds like one sentence (read the last line
  then the first aloud); it never ends on a question to the viewer or an instruction ("What's the worst thing
  you've ever broken?", "Skip your next snack...": both the hardest falls of their Shorts, at 94%). QA requires
  both from 22 December.
- **voice_locked:** `python -m channelkit voice-check $VIDEO` prints PASS. **words_aligned:** `words` says
  `"aligned": true`. **captions_checked:** the `hf.mjs` snapshots read right at every caption.
- **sig_*:** as in "the mascot, the narrator". **camera_pace:** every beat meets "Camera pace" and no
  `E3D_WARN` is left. **music_ready:** `assets/music.wav` exists. **stills_checklist** and
  **preview_checked:** the skill's own checks, all yes. **preview_checked** covers the camera as it will
  render: if any camera path, aim or timing changes after the preview, make the preview again and look again.
- **sharp_stills:** the checked stills of every shot rendered once more in the sharp profile and checked
  again (frames from `--estimate` alone do not count). **profile:** `sharp` or `standard`, as chosen under
  Render time; QA accepts a soft-picture flag from the render check only when it says `standard`.
- **text_legible:** every label, counter, checklist line, caption, note and the headline meets "Text a phone
  can read" on the 360x640 stills and in the preview. QA fails a film from 2026-12-19 on without this item.

## Skill rules the earlier films skipped (audit 2026-12-16)

- **Ready models and real surfaces.** Before modelling an everyday object (a cast, a phone, a microwave, a
  chair), search the skill's free library for it. Any floor, wall, ground or sky light comes from the library's
  real textures and sky maps, not flat colours. Build in code only the shapes that explain the idea and what
  the library does not have. List every download and its licence in DECISIONS.md.
- **Lint clean.** `hf.mjs lint` may end with only the warning the skill names as harmless (timeline density).
  Fix every other warning before the final renders.
- **Honest pictures.** A magnified, cut-open, slowed or simplified shot carries a note that says so (size and
  place in "Text a phone can read"). Every
  number on screen is in `sources.json` or is marked as illustrative. Brands, logos, products and real people
  appear only as generic versions. If the skill's anatomy model is used, the film carries its credit line.
- **One check report per final video.** The render check overwrites `qc/report-final.json` each time. After
  checking each final video, copy it to `qc/report-final-youtube.json`, `-tiktok.json` or `-instagram.json`. QA
  reads the plate report and all three and fails on any flag left.

## The look of the founder's sample film (2026-12-16)

The founder's sample reel was made with this skill alone, and it is the bar for the picture. Our hiccups film (the
same day) looked like a toy set by comparison. Measured frame by frame, the sample does five things ours did not:

- **A dark, calm picture lit by the explanation.** The sample's average brightness is about 47 of 255; the
  hiccups film's was 89, a flat grey-blue fill with pastel colours. Build a dim world (night, a dim room, a dark
  stage around a cut-away) where the darkest side still shows its shape, and let the light come from a few
  glowing things that carry the idea: the lamp, the signal, the nerve, the air path. Wet or glossy surfaces
  reflect them; 10 to 30 bokeh points behind. One accent colour for the thing explained, one for its opposite,
  nothing else saturated (the skill's look rules, followed to the letter).
- **Real things at real scale, never toys.** The sample shows real-looking objects in a real place: library
  models, real textures and a sky map, bevelled glass and metal, macro shots at f/1.4 to f/2.8. Our clay-like
  figure with big eyes, balloon organs in a bottle and pastel props read as a kids' show. People in the story are
  realistic and generic (a library model, or seen through what they touch: a hand, a plate, a bed at night),
  with real proportions. The mascot is the only cartoon in the film.
  Scripts written before this rule still say "cartoon" in their shot notes ("Zoe (a cartoon teen)", "a
  cartoon toilet"): build the realistic version of what they describe; the words and the timing stay.
- **Real anatomy for body topics.** For organs, muscles, nerves and bones use the skill's anatomy helpers (the
  real anatomy model with its glass, reveal and glow materials) instead of hand-built shapes. If the model is
  not on the Mac yet, fetch it once with the skill's setup (`--anatomy`; free, CC BY-SA) and note it in
  DECISIONS.md. A film that shows it writes the model's credit line, exactly as the skill gives it, to
  `credits.txt` in the video folder; publishing adds that file to every platform's description.
- **The camera flies one path through each place.** Inside a scene, write the framings as poses and let the
  skill's glide path carry the camera through all of them (its `E3D_CAM` lines even, no `E3D_WARN` left), with
  fast sweeps and heavy motion blur (`shutter` 0.9 to 1.0) between framings. Each framing the path settles
  toward counts as a shot for the shot count; hard cuts go between places. Chained single moves stop at every
  joint; the sample never stops.
- **Text and numbers in the world.** The sample puts its numbers and labels in the scene as real glowing text
  (`text()`, a `counter` for a number that runs), not on top of the picture, sized, lit and focused as in "Text a phone can read".

Before the long render, put the 7-line still checklist next to these five, and add to `qc/prerender.json`:
`"low_key_look"` (average brightness of the stills below 70 of 255, glowing elements carry the idea),
`"real_models"` (no cartoon people or toy organs; library models, textures and sky map listed in DECISIONS.md),
`"anatomy_model"` (body topic: the anatomy model is used and `credits.txt` is written; other topics: true) and
`"glide_paths"` (every scene's camera is one glide path). QA fails a film with any of them false.

## People and places a viewer reads at once (founder 2026-12-20)

The founder compared our films with a 3D explainer reel at 5.4K likes (simple models, one idea per shot) and with
realistic CG people: our people looked like toys (hair a solid lump, dead eyes, plastic skin), and some of our
places left the viewer unsure where they were. Keep the dark look above; make what matters easy to find.

- **People are MPFB people.** Build every person with `renderers/blender/people.py` (MPFB, MakeHuman for
  Blender, installed on the Mac by the workflow, CC0): real proportions, subsurface skin, real eyes, lashes,
  hair and clothes. Pick age, sex, skin and build from the story's person ("a nurse in her 50s"), dress them
  for the moment, and pose the rig on the key word (`people.pose_bone`). If `people.available()` is false,
  use the library people as before and say so in DECISIONS.md.
- **Hide what CG people do worst.** Show the person mid-action, at a three-quarter angle, from behind, in
  silhouette against a light, or through their hands. No face close-up held longer than 1 s, no slow push into
  eyes or hair, and hair is backlit (a rim light), where its edge reads as hair. When the script asks for a
  face, mouth or eye shot (a yawn, tears, open eyes), keep it: hold it 1 s at most, frame the part rather than
  the whole face (a macro of the eye or the mouth reads better than a full face), and a push "through the eyes"
  is a fast sweep with motion blur, not a slow dolly.
- **Real people from the scripts stay generic.** A named person (Randy Gardner, Colin Cherry) is an MPFB
  person of the right age, sex and era (clothes, hair, the room), never a likeness of the real face: the honest
  pictures rule above.
- **Say where we are, after the hook.** The first frame stays the moment itself (Hook rule). After that, each
  new place opens on one framing wide enough to show it (the bedroom, the street, the body with the organ in
  it) for 0.5 to 1 s before the macro framings. Never two macro framings in a row in a place not yet shown.
- **The subject is the brightest thing in the frame.** Most light, most colour and a rim light that separates
  it from the background; the background stays darker and duller. A viewer finds it in under half a second at
  phone size (check it on the 360x640 stills with the text check).
- **Show the scale.** Anything small or huge sits next to a thing everyone knows: a fingertip, a phone, a coin,
  a person, a bus.
- **One idea per framing.** One subject and at most two labels; props that do not help the idea go.

Add `"people_mpfb"` (every person is an MPFB person, or DECISIONS.md says why not) and `"places_readable"`
(the wide framing per place, subject brightest, a scale cue where size matters) to `qc/prerender.json`.

## Information on screen, every 1.5 to 2 seconds (the founder's second sample, 2026-12-16)

The founder's second sample, a 2D true-story reel at 1.3 million views from an account with six posts, changes
the whole picture only about six times a minute, yet something new arrives on screen every 1.5 to 2 seconds.
The skill's first sample did the same with its camera. The new thing is information, built into the scene with
`text()`, `show`/`pop`, `pages` and `counter`, never laid on top in the composite:

- **Labels with a thin leader line** on the part being explained ("DIAPHRAGM", "VOCAL CORDS", "AIR POCKET"),
  popping in on the word that names it.
- **A running counter** for any time, count or distance in the story: a day calendar that turns from 3 to 15,
  a clock, a depth or size marker ("100+ M", "3 MINUTES").
- **A short checklist** when the story turns on what is missing or present ("NO FOOD ✗", "WATER ✓"), one line
  per word.
- **A path or arrow that draws itself** along the route of air, food, a signal or a nerve, while the sentence
  about it is spoken.
- **A cut-away map** of the place (a cross-section of the body or the object, with the person or part shown
  small inside it) that the film returns to, so the viewer always knows where they are.

Plan at least one of these for every beat (`on_screen` in script.json), keep each to one to three words, and
count them in DECISIONS.md. Add `"info_every_2s"` to `qc/prerender.json`: true when no stretch of the preview
longer than 2 seconds passes without a new label, counter step, checklist line, path or framing.

## Where we differ from the skill on purpose

So a later audit does not count these as gaps: no person approves anything (see the table above); English
narration and captions; scripts about 2.75 words a second instead of the skill's calmer pace; faster camera
moves (Camera pace); and the final level of -11 LUFS set by `channelkit master` after the skill's own -14 LUFS
step. Finished films publish after QA without a listen, so the emailed copy to the founder is the first listen.

## A film made again (only the voice changed)

If `$E3D_WORK/$VIDEO` already has a finished film from an earlier run (its `blender/` scenes and
`DECISIONS.md`), the founder approved its pictures: keep every scene, camera path, pose and look as it is.
Only redo what the new narration changes: the word timings, each shot's start and length on the new words,
The mascot's `talk` keys, the captions, the sound, and then the renders. Say in DECISIONS.md that you kept them.

## Retention rules (founder 2026-12-15)

The farts Short kept only 42% of viewers past the swipe and the average view was 0:19 of 0:40. Every script from
16 December on follows these, and QA (`check_script_shape`) fails one that doesn't:
- **About 35 s:** 80 to 105 spoken words (30 to 40 s; no end card).
- **The answer late (the founder 2026-12-20, replaces "the answer early"):** `answer_beat` in script.json is the index
  of the beat where the payoff (the one-line answer to the title) starts, between 50% and 75% of the words. Before
  it, the story builds the mystery: what happens to the person, what makes it stranger, and clues that each open a
  new question, never the answer itself. The answer within 12 s let curiosity end a third of the way in, and the
  retention graph fell to 35-67% by the middle. Unpublished scripts from 18 December follow this.
- **Loop:** `loop: true`, and the last line or picture leads straight back into the first line, so a replay
  feels like the same thought (e.g. last line "...and that's why" over the opening shot's object).
- **Hook:** the first frame is the moment itself, the film's most interesting moving picture, with only the
  headline and the caption of the first words on it: no title card, no logo, nothing else burned on top. The spoken hook starts at
  0:00: no intro, no pause.
- **Title (founder 2026-12-16):** a short statement with one emoji, e.g. "Why Your Stomach Growls 🤔" or
  "What Happens When You Break a Bone 🦴": title case, 60 characters or fewer, no question mark.
- **Story, not a list (founder 2026-12-16, sharper 2026-12-17):** one specific person and one event, the cause,
  the result. Scripts from 18 December carry `person` (a name or a role and what happened: "Charles Osborne,
  who hiccupped for 68 years", "a diver who found an air pocket") and QA fails one without it, or with only
  "you". The first frame shows that person or their moment; the facts arrive as what happened to them.
- **Open on a contradiction or a shock (founder 2026-12-19, from the million-view Shorts: "IT'S NOT GARLIC"):**
  the first line, spoken in the first second, either denies what the viewer expects ("Your foot never actually
  falls asleep.", "You think that's bone? It's gas.") or hits them with a gross or alarming true fact ("Your
  hiccups can last 68 years.", "Your pillow is full of mites."). Write one of each and keep the one a 16-year-old
  would least expect. QA (`check_script_shape`) fails a first line with no denial word, no "You think" opening, no
  number and no shock word (stink, blood, mites, bacteria, toxic and the like).
- **No stock lines (founder 2026-12-19, the burp Short kept 27%):** never "Before you blame X, stop. Why?" or any
  line reused from the last Shorts. Where the open loop goes, put a twist from this story ("And Mara isn't even
  bored."). QA (`check_script_shape`) fails a script with the stock line, and hookscore no longer counts it.
- **Hook survives the fact check (founder 2026-12-19):** if the fact checker cuts or softens the hook's surprising
  number or claim (burp lost "vents it in 1 second" and shipped "Burps are mostly swallowed air"), the
  scriptwriter writes three new first lines from the sourced facts, keeps the strangest, and re-scores it before
  the film. A mild leftover fact never ships as the hook.
- **One check before the Mac (the founder 2026-12-21):** `python -m channelkit script-check <id>` runs every rule above plus the pre-render gate items a script decides (twist by 4 s, person by 3 s, nothing inside the body before 3 s, the mascot in 1 to 3 beats and never before 6 s, no term line, a last line that loops and tells the viewer nothing), timed at the locked voice's 2.8 words a second, with a year counted as three words. The scriptwriter runs it before the fact check and the fact checker before `fact_checked`; the Mac's queue (`next-film`) skips any script that fails it, so the Mac only stops on what pictures decide. In `sources.json`, an entry the script no longer says is `"kind": "cut"` and a made-up story detail ("20 onions, 3 PM") is `"kind": "illustrative"`: neither needs a source; every other entry needs a checked source that opens. The Mac also films a Short that opens a different way from the last one scheduled first ("Your...", "When you...", "You think...", "You've...", "If you...").
- **Topic:** fun first, from the four pillars (body, phone, brain, fact-check a viral claim) and tagged with its series (voice.md, Four pillars and Series).

## Voice v6: calm, same voice (founder 2026-12-14, calmer 2026-12-16)

- Scripts run at about 165 words a minute: short sentences (12 words or fewer), one idea each, no throat-clearing.
  A Short is 80 to 105 words (see Retention rules).
- The narration is the locked clone (`channelkit/voiceclone.py`, v6): 7% faster with the pitch kept, 0.12 s
  between calls, calm and deadpan with no put-on energy, the hook included (founder 2026-12-16), and a light American accent (a CC0
  donor's accent with the founder's timbre, `brands/<brand>/voice/ACCENT.md`). Write the hook as one
  punchy line.
- QA fails a narration whose finished, sped-up audio is less like the founder than 0.85, as well as any chunk
  below 0.85 or a mean below 0.92.

## Camera pace (founder 2026-12-13: "a bit faster")

Our films move faster than the skill's calm default, inside its rules (no stop, no lurch, smooth path):
- While something is explained, use the top of the skill's range: a push changes the distance by 25 to 40
  percent and an arc turns 25 to 40 degrees per beat, never less than 20.
- **Fast-cut hook (the founder 2026-12-20, replaces the one-shot hook of 2026-12-16):** the first 3 seconds are 4 to 6
  shots of 0.5 to 0.9 s each, like the winners' openings: frame 0 is the person in the moment, then close-ups and
  reactions that each add one new thing, with the claim word spoken by 1.5 s. Use the library's real models and
  textures; the first frame is already the moment, never a title. After the hook, the normal shot pace below.
- 35 to 60 shots per film (the founder 2026-12-20, faster again; was 24 to 34): a new Blender shot every 0.5 to 1.0 seconds after the hook, each
  its own camera set-up or angle; between places the camera sweeps fast. Plan for the extra render time inside
  the 7 hours (Render time): most new shots are a new angle or lens on a scene already built, a close-up, or a
  reaction, not a new scene. If the render would pass 7 hours, keep 1.0 s and say so in DECISIONS.md.
- Keep `shutter` at 0.9 to 1.0 for the faster moves, and still fix every `E3D_WARN`.

## The mascot, the narrator (founder 2026-12-13, changed 2026-12-16)

The mascot, the channel's retro-TV robot, is the narrator: the film is about the moment, and he appears in only 2 or 3
of its shots, never in the first 6 seconds, and one of them is the last shot (founder 2026-12-17: in the
earwax and belly-lint films he stopped the flow at 5 to 6 s). A film without him fails QA, and so does one with him in more than 3 shots.
Build him with our own module, never as a flat picture on top:

```python
import sys; sys.path.insert(0, "<repository>/renderers/blender")   # the workflow's working directory
import mascot3d
mascot = mascot3d.build(location=(x, y, 0), scale=s, facing=deg)   # about 1.1 units tall at scale 1
mascot3d.talk(mascot, words, fps=FPS, offset_s=-shot_start)       # words from `channelkit words`
mascot3d.blink(mascot, fps=FPS, seconds=shot_length); mascot3d.bob(mascot, fps=FPS, seconds=shot_length)
mascot3d.pose(mascot, frame, "point_right")                        # idle wave point_left point_right shrug think cheer present
mascot3d.expression(mascot, frame, "wow")                          # smile wow happy squint
```

- He appears only in the beats whose `scene.mascot` in script.json is not `none`, one shot each, and in no other shot, cut-away or reaction (the knuckles film put him in 5 and then 6 scenes for a script that gave him 2, and QA failed it both times).
- He appears 2 or 3 times, for the beats where a guide helps most (the twist, the myth, the last line that
  loops back), never before 6 s and with no end card. He talks whenever he is on screen and the narration plays.
- He changes pose on the beat's key word (point at the thing, `wow` at the surprise, `shrug` at the myth)
  and stands to the side so he never covers the subject of the shot. Scale him to the world: a guide next
  to the object, not a giant.
- Light him with the shot's own lights; his screen face and bulb glow by themselves.
- Check him in the 7-line still checklist like any other part of the picture: face readable, not cut by
  the frame edge, not hidden behind the captions.

## Music bed

Make the bed with `python -m channelkit music $VIDEO --out <project>/assets/music.wav` (licence-free,
synthesised; trim it to the narration's length, as there is no end card) and give it to `compose.mjs` as
`"music": "assets/music.wav", "musicVolume": 0.25`, with `"sfxVolume": 0.35`. The narration already has no
gaps over 0.15 s; the bed carries the pauses.

## Sound effects (founder 2026-12-16)

Every shot gets one small real-world sound that fits what it shows (a spoon on a bowl, a door, a fizz), made
with Earshot, offline and free. Write the plan to `<project>/assets/sfx-plan.json` as
`[{"beat": 0, "sound": "a spoon tapping a ceramic bowl", "offset": 0.2}]` (`beat` is the index in
script.json; `offset` is seconds after the beat starts; describe the sound in plain words), then run
`python -m channelkit sfx $VIDEO --out <project>/assets/sfx --plan <project>/assets/sfx-plan.json`.
It writes one WAV per entry plus `cut-whoosh.wav`, and records them in the video's `sfx.json`. Where an entry
has `"guess": true`, Earshot did not know some words: if its pick (`design`) does not fit the shot, reword the
sound (`earshot sounds` lists what it can make) and run again, or drop it. Place each file at its beat's start plus its offset in the film's sound, the cut
whoosh on each hard cut, all under `"sfxVolume": 0.35`, and use none of the skill's own effects. Say in
DECISIONS.md which sound each shot got.

## Hand back

Copy the three finished files into the video folder as `render/short-youtube.mp4`, `render/short-tiktok.mp4`,
`render/short-instagram.mp4` (and `render/short.mp4` = the YouTube one), plus `DECISIONS.md` and the `qc/` sheets
and reports (`prerender.json`, `report-plate.json` and the three `report-final-<platform>.json`) as `render/3d-film/`. Then stop: the workflow runs our own QA (AI label, captions, budget) and nothing is
published from here.
