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
3. Ask me what my channel is about, who it's for, how the videos should look and sound, which platforms to
   post on and my monthly budget. Then run `python -m channelkit init --own-repo` with my answers.
4. Write brands/<slug>/brand.md and voice.md from my answers and show them to me in plain words.
5. Walk me through connecting each platform (docs/new-brand.md, Secrets) one at a time. Secrets go only into
   GitHub's repository secrets, never into a file or this chat.
6. Make one sample video and show it to me. Change nothing about publishing until I say I like it.
7. Commit and push. Tell me the one switch left (the STUDIO_LIVE variable) and what happens when I turn it on.
```

The assistant does the rest: it installs the tools, sets up your brand, writes its guide and voice, and makes a
first sample video for you to watch.

## Step 3: switch it on

When you like the sample:

1. In your repo on GitHub, go to **Settings**, **Secrets and variables**, **Actions**, **Variables**. Add `BRAND`
   (your brand's short name; the assistant tells you what it is) and `STUDIO_LIVE` with the value `true`.
2. In Claude Code, run `/plugin marketplace add Payaml3/solo-to-scale` and install `solo-to-scale`. The agents use
   its skills.
3. Add the `CLAUDE_CODE_OAUTH_TOKEN` secret (run `claude setup-token` to get it). The agents now run on their own:
   they find topics, write, check facts, make the videos and publish within your caps.

Until `STUDIO_LIVE` is `true`, nothing runs on its own and nothing is posted.

## Every day after that

- **Nothing to do** if you set Shorts to publish after QA. Otherwise approve videos from the dashboard or GitHub.
- **Stop everything** at any time: ask your assistant to run `python -m channelkit kill-switch on`, or delete the
  `STUDIO_LIVE` variable.
- **Get improvements:** every Monday a pull request called "Engine upgrade" appears. Ask your assistant to check
  it, then merge it.

## Filming

Simple videos (motion graphics, text cards, your own footage) are made free on GitHub. 3D films need a stronger
machine: a Mac you own, or a rented GPU that costs a few dollars a video, with a monthly cap you set. Your
assistant can set up either one (docs/new-brand.md, step 3). Each brand uses its own machine, so brands never wait
for each other.
