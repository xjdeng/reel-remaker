# Reel Remaker

Turn an Instagram Reel link into a new video starring your own fictional or consenting adult character, using a local AI coding agent and Higgsfield. No programming experience required.

**Status:** v0.1 preview. Local helpers are testable without credits; live provider/downloader and Mac/Windows remote workflows require smoke testing before claiming production readiness.

## Get started

1. Download and unzip this project into a folder on your Mac or Windows PC. Open that folder in **Codex** or **Claude Code** (local mode).
2. Send this message to the agent:
   > Read README.md and skills/reel-remaker/SKILL.md. Install Reel Remaker for this project, set up all missing dependencies, and guide me through adding my first character and signing into Higgsfield. Ask me only for the necessary decisions. Do not spend credits during setup.
3. Supply a picture of your character, optionally choose an existing trained Higgsfield Soul, authorize your per-job credit limit, and finish the official Higgsfield sign-in when prompted. Approve the isolated downloader only if you want it. Setup may require installation permissions. The agent handles commands and technical configuration.
4. Send an Instagram Reel URL with the instruction **Remake this**. After setup, just a URL is sufficient if the skill is loaded in the designated chat. You can also attach an MP4.

Example requests:

- `Remake https://www.instagram.com/reel/REEL_ID/`
- `Remake this with my character Alex, wearing a blue sweater. Keep the camera movement and use English dialogue.`
- `Remake this for both my characters. Use Wan 3.0. My total limit is 25 Higgsfield credits.`

## Testing alongside another installation

Use a separate project folder and fresh local agent chat. Do not import configuration, skills, virtual environments, Chrome profiles or generated files from another project. Reusing system-installed Python, FFmpeg, Chrome and the official Higgsfield CLI/authentication is fine. Do not copy credentials. Public downloader Chrome instances use automatically selected loopback ports and temporary profiles.

## From your phone

Set up the local agent on your computer first, then enable its supported remote access (not a cloud-only coding environment). For Codex, use the ChatGPT app's Remote connection to your computer if available; for Claude Code, use its Remote Control feature (for example `/remote-control` in the local session). Keep your computer awake, online and authenticated. Open the same local workspace/session on your phone and send the URL. See the official [Codex Remote guide](https://developers.openai.com/blog/mastering-codex-remote-for-engineering) and [Claude Code docs](https://code.claude.com/docs/en/remote-control). The agent handles the workflow; normal host permission prompts may still appear. No public Chrome debugging port, port forwarding, or separate web server is needed. Remote file attachment support depends on the host; the agent can also return the actual provider video URL.

## What it does

A. Retrieves a permitted public reel (direct download first; optional isolated SnapInsta browser fallback), samples the video and transcribes audio locally, and interprets timing, action, dialogue and camera.

B. Generates a starting image with your existing Soul if configured, or a Nano Banana/Seedream reference-image model if not. The agent checks the frame before spending on video.

C. Generates and checks an MP4 via the official Higgsfield CLI. Wan 3.0 and Seedance are preferred; other compatible Higgsfield video models can be selected. It quotes credits and keeps a resumable record before submitting each paid request.

No Grok browser, Google Colab, personal character packs, custom account configurations, social posting, or extra API keys. The Higgsfield CLI is used instead of requiring a second MCP connection. Public downloads are best effort: Instagram, downloader sites and their selectors may change. Optional signed-in Instagram retrieval is experimental, requires an eligible account and a compatible user-installed extension, and is not needed for normal public reels. If retrieval fails, attach a permitted MP4. Only use material and character images you have permission to use.

## For maintainers

Canonical portable skill: `skills/reel-remaker/` (includes setup, helper scripts and config example). The agent installs that directory into the appropriate project's skill discovery folder. Local settings and artifacts are ignored by Git. Read `RELEASE-CHECKLIST.md` before publishing. The preview intentionally has no license selected yet; the maintainer should choose one before public distribution.
