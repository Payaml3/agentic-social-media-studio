# Install: your own AI-run channel in about an hour

You don't need to code. An AI coding assistant does the technical steps for you and asks you simple questions on the
way. Claude Code works best, because the agent team is built for it. Codex, Cursor, Gemini CLI, or ChatGPT or
another assistant that can run commands on your computer also work for the setup.

## What you need

- A free **GitHub** account (github.com).
- An **AI coding assistant** that can run commands. Claude Code: install it from claude.com/claude-code.
- The accounts your channel will post to: YouTube, and TikTok, Instagram or Facebook if you want them.
- About an hour, most of it spent signing in to those accounts.

## Step 1: make your copy

On this repo's GitHub page, click **Use this template**, then **Create a new repository**. Give it your brand's name
and choose **Private**.

## Step 2: hand it to your AI assistant

Open your AI assistant and paste this prompt, with your repo's address in place of the example:

```
Set up my new AI-run video channel from my GitHub repo https://github.com/<you>/<your-repo>.
I'm not technical: do every technical step yourself, explain anything I must do in one plain sentence, and
ask me one question at a time.

1. Clone the repo, install Python 3.10+, FFmpeg and the project (pip install -e .[dev]), and run the tests.
2. Read INSTALL.md, README.md and docs/new-brand.md. Follow docs/new-brand.md from top to bottom.
3. Ask me the questions from `python -m channelkit.guide questions` (why I make videos, my topic and audience,
   whether I want to be on camera, my time and budget, a channel I like). Run `python -m channelkit.guide
   recommend` with my answers and explain the pick simply. Show me the other choices (`guide choices`), play me
   voice samples (`guide voices`), and let me change anything. If I pick 3D, ask whether I film on my own Mac or
   a rented GPU, and my monthly cap. Then run `python -m channelkit init --own-repo` with my choices.
4. Write brands/<slug>/brand.md and voice.md from my answers and show them to me in plain words.
5. Walk me through connecting each platform (docs/new-brand.md, Secrets) one at a time. Secrets go only into
   GitHub's repository secrets, never into a file or this chat.
6. Make one sample video (new, script, voice, render, qa) and show it to me. Change nothing about publishing until I say I like it.
7. Commit and push. Tell me the one switch left (the STUDIO_LIVE variable) and what happens when I turn it on.
```

The assistant does the rest: it installs the tools, sets up your brand, writes its guide and voice, and makes a
first sample video for you to watch.

## Step 3: switch it on

When you like the sample:

1. In your repo on GitHub, go to **Settings**, **Secrets and variables**, **Actions**, **Variables**. Add `BRAND`
   (your brand's short name; the assistant tells you what it is) and `STUDIO_LIVE` with the value `true`.
2. Add the `CLAUDE_CODE_OAUTH_TOKEN` secret (run `claude setup-token` to get it). The agents now run on their own:
   they find topics, write, check facts, make the videos and publish within your caps.

Until `STUDIO_LIVE` is `true`, nothing runs on its own and nothing is posted.

## Every day after that

- **Nothing to do** if you set Shorts to publish after QA. Otherwise approve videos from the dashboard or GitHub.
- **Stop everything** at any time: ask your assistant to run `python -m channelkit kill-switch on`, or delete the
  `STUDIO_LIVE` variable.
- **Get improvements:** every Monday a pull request called "Engine upgrade" appears. Ask your assistant to check
  it, then merge it.

## What you can choose

- **Who is on screen:** nobody (faceless), your own 2D or 3D cartoon host, you, or just your hands or screen.
- **The look:** 2D motion graphics, photos and clips with motion, a cartoon host over real shots, 3D explainer
  animation, or your own footage edited for you.
- **The voice:** one of eight free voices (you hear samples first), your own voice cloned, or you record it.
- **The script shape:** a proven 35-second explainer, a story, a how-to, or free.

The assistant recommends a mix from your answers, using current short-video best practice, and you decide.

## Filming

Everything but 3D is made free on GitHub. 3D films need a stronger machine: a Mac you own (free), or a rented GPU
that costs a few cents to about a dollar a video, never past the monthly cap you set (docs/new-brand.md, step 3).
Each brand uses its own machine, so brands never wait for each other.
