# Animation pipeline: how every video is made, checked and costed

The agents run this end to end with no human review, so every stage has a rule a machine can check and
fails closed: a shot or video that fails is retried, replaced by a safe fallback, or held. Never published.

## 1. Pre-production (writer and director agents)

1. **Story** (60 s Short, or long-form chapters): hook in the first 2 s, one question, one payoff, a
   "next time you see it" ending.
2. **World bible** per video, written once and reused in every prompt: place, era, time of day, weather,
   palette (night blue + warm orange is the house look), lens style, and the recurring objects.
3. **Shot list**: each beat gets a shot type (establishing, medium, close-up, insert, reveal), a camera move
   (dolly in, orbit, crane down, tracking, whip pan), who is in it (`people`: false, or who) and what moves,
   with its direction (`moving`). Shot types vary: never two of the same type in a row.
4. **Tool per beat**:
   - `gen`: cinematic story shots, AI still then image-to-video.
   - `3d`: precise mechanical shots in Blender, when geometry must be exact.
   - diagram: explainer shots (Three.js inside Remotion), free and exact.
   - Exact words, numbers and QR codes are always an overlay, never generated.

## 2. Look development (per video, before any video is generated)

1. **Key frame first**: generate the establishing still and use it as the reference for every other
   still in the video (image editing for new angles of the same place), so the world stays the same.
2. **Characters**: a reference sheet per recurring character (the mascot, any person), reused via image
   editing. A trained character LoRA for the mascot once he moves to 3D.
3. **Still check**: the inspector scores every still (on prompt, style, no text, no extra people) before
   any GPU minutes go to motion.

## 3. Motion

1. Image-to-video with Wan 2.2 on our rented GPU. The 5B model is the default; the 14B model (with a 4-step
   speed-up) is tested next for better physics and camera moves.
2. Where the camera must land exactly, use first-and-last-frame mode: both stills fixed, motion in
   between.
3. Every clip is judged by the inspector: unwanted people, wrong or backwards motion, garbled text,
   deformation, flicker, on-prompt, cinematic. A failed clip is retried with the problem added to the
   avoid list, 3 times at most, then replaced by a slow push-in over the approved still.

## 4. Finishing

1. Upscale to 1080×1920 (a video upscaler, not just resize, once tested), and frame interpolation to 30 fps.
2. One colour grade (LUT) on every shot, so AI, Blender and diagram shots match.
3. Sound: narration (TTS), music bed, and per-shot sound effects. Foley can be generated from the clip
   itself, e.g. rain, traffic and neon hum.
4. Edit: cuts on the narration beats, captions colour-keyed to the key words, overlays for exact text.

## 5. Final check before upload

The existing QA (captions, audio levels, length, AI label on every platform) plus the inspector on frames
of the finished video. Any failure holds the video and logs why.

## 6. Cost and limits

- One GPU per batch (a day's shots), deleted after every run; leftover pods are deleted automatically.
- Models cached on a RunPod storage volume, so setup takes about 1 minute instead of 9.
- Hard caps: per video and per month (`production.render3d.monthly_usd_cap`), checked before renting.
- Measured on 11 Dec 2026 (L40S, $1.11/hr): about $0.14 per 5-second AI shot; Blender about $0.19.

## 7. Learning loop

A weekly report lists what was published, what was held and why, and the spend. Repeated inspector
failures become new prompt rules here. Retention per shot type tells the writer which shots work.
