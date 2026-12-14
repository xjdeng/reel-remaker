# Release checklist

Preview, not a verified production release. Run `python -m unittest discover -s tests -v` using a Python environment with Pillow and ffmpeg/ffprobe. No network or paid provider calls in these tests.

Before publishing:

- [ ] On fresh Windows and macOS (including Apple Silicon where applicable), ask the agent to install from README without manually issuing commands. Record the only human interactions and any OS permissions.
- [ ] Verify public URL retrieval with yt-dlp, and separately force the isolated SnapInsta fallback on a permitted reel; confirm the exact source was retrieved, no normal Chrome interaction, no ambiguous link or missing audio. Test expired URL and blocked site. Current SnapInsta selector/domain behavior is unverified.
- [ ] Test frame extraction and CPU transcription from a real reel with dialogue on both OSes. Check the agent actually views the full set of sheets, not just the opening.
- [ ] With explicit credit authorization, test one reference-image-only character (Nano Banana or Seedream), and optionally an existing Soul character; inspect actual output. Validate provider model/flag schemas and returned job IDs and media URLs. Test Wan 3.0 and Seedance at affordable settings.
- [ ] Confirm credit quote matches exact paid request and actual charge; simulate timeout/auth expiry and avoid duplicate charges. Check provider workspace explicitly. Do not accept guessed prices.
- [ ] From a phone, send only a permitted reel URL to the configured local Codex and Claude Code sessions and get the completed playable provider link. Verify local output and start/frame/video QA artifacts. Exercise remote approval prompts and resume behavior. No cloud-only substitutions.
- [ ] Optional: test signed-in dedicated-profile extension against permitted restricted content; fail closed if unsupported, or label it experimental/remove if not dependable. No bypasses.
- [ ] Verify public package contains no private character photos, credentials, usernames, paths, internal prompts or links; select a license and review third-party service terms. Publish only after maintainer approval.

Provider docs: https://github.com/higgsfield-ai/cli and https://github.com/higgsfield-ai/skills. Official model catalog and installed CLI help override examples. No bundled third-party binaries or models.
