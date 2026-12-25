# Security Policy

Cohors: Age of the Rift is a single-player tech demo with a static documentation site, so its attack
surface is small. Security reports are still welcome: for example a vulnerable dependency, a
workflow that leaks secrets, an unsafe script in `art-production/` or `godot/tools/`, or a supply-chain
problem in CI.

## Reporting a vulnerability

**Please do not open a public issue for security problems.** Report privately with GitHub's
[private vulnerability reporting](https://github.com/rluders/cohors-game-demo/security/advisories/new)
(Security tab → "Report a vulnerability").

Include what you found, how to reproduce it, the affected files or versions, and the impact you expect.
You will get an acknowledgement within 7 days. Once a fix is ready, we coordinate disclosure with you
and credit you in the advisory, unless you prefer to stay anonymous.

## Scope

- In scope: this repository, its CI workflows and the published documentation site.
- Framework issues: report them to the [Cohors Framework](https://github.com/rluders/cohors) repository.
- Out of scope: third-party services and tools (Godot, ComfyUI, model hosts), unless the problem is
  in how this project uses them.

## For contributors

Never commit tokens, keys, passwords or personal data. Local configuration such as
`art-production/chatgpt-web/config.toml` and `chats.json` is git-ignored for this reason. If you commit a
secret by accident, tell a maintainer privately and rotate it at once: removing it from history is not enough.
