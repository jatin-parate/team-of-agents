# Agent instructions

This repository packages the tech-lead orchestrator skill and specialist profiles for Claude Code, Codex, Kiro, and Pi. Keep edits scoped to the plugin and preserve profile parity across `agents/*.md`, `agents/*.toml`, `pi/agents/*.md`, `.kiro/agents/*.json`, and `skills/setup-kiro-subagents/references/kiro-agents/*.json`.

## Platform and role constraints

- Keep marketplace/plugin identities consistent. Keep the Pi `package.json` skill and subagent paths aligned with the repository.
- Codex and Kiro profiles require their platform setup. Plugin installation alone does not register them. Keep model configuration platform-specific.
- Capability tags: `code-explorer` has shell access for bounded read-only discovery and Git inspection; `junior-independent-reviewer` is `HAS BASH/GIT` for bounded read-only Git and mechanical checks, never staging or commits. Dispatch only work supported by the selected profile's declared tools.
- Orchestration limits: at most one synchronous subagent invocation per turn; batch independent fan-out asynchronously. Model overrides must include the provider prefix (for example, `kiro/claude-sonnet-5.5`). Require a complete decision/blocker digest in the first 60 response lines and use offset/limit reads capped at 200 lines where supported.
- Preserve each role’s ownership, test boundaries, opt-in verification, and no-direct-task-work limit for the orchestrator. Detailed host workflows live in `skills/tech-lead-orchestrator/references/orchestration-playbook.md`; repository-specific procedures are in `docs/agent-maintenance.md`.
- Do not add machine-specific paths as portable defaults, new dependencies without need, or generated files.

## Model routing and output limits

- Reserve backend Sonnet for multi-file synthesis or complex SQL mutations. Route read-only Git status/diff, dotenv checks, `jq` exit checks, and mechanical checks to Haiku profiles.
- Keep sequential database work in a resumed session when supported; do not spawn a fresh child per check.
- Cap searches with `rg --max-count=30` or `head -n 80`. For Playwright or verbose test output, use `--reporter=line` or `grep -E '✘|Error|Timeout'`, preserving the actual exit status.
- Never run unbounded `find /` or traverse `node_modules` unless the parent explicitly requests it.
- For E2E QA, if unused `patch-upgrade` or `php-nest-migration` skills exist under `.agents/skills/`, archive them outside that active path for the session and restore them afterward. Preserve all contents.

## Validation

No application build is configured. Validate JSON and TOML with the standard library after profile or manifest changes. For documentation, confirm referenced paths and commands, links, and code fences. Use `claude plugin validate .` when available after Claude agent or manifest changes.
