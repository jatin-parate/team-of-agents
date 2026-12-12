# Agent instructions

This repository packages the `tech-lead-orchestrator` skill and companion profiles for Claude Code, Codex, Kiro, and Pi. Keep changes focused on plugin configuration, agent definitions, skills, scripts, and documentation.

## Platform consistency

- Keep plugin and marketplace identities consistent across `.agents/plugins/marketplace.json`, `.claude-plugin/`, and `plugin.json`.
- Keep agent responsibilities aligned across `agents/*.md`, `agents/*.toml`, `agents/pi/*.md`, `.kiro/agents/*.json`, and `skills/setup-kiro-subagents/references/kiro-agents/*.json`.
- Codex profiles use `gpt-6-luna`; Kiro uses Haiku except requirements analysis; Claude Code and Pi model pins are platform-specific. Do not assume installing the plugin registers Codex or Kiro profiles; follow each setup skill.
- Keep Pi skills and subagent paths in `package.json` aligned with actual directories. Do not claim package installation registers profiles on other platforms.
- Preserve role boundaries, test ownership, opt-in dev-testing, context-map ownership, and the orchestrator's no-direct-task-work boundary. Detailed workflow lives in `skills/tech-lead-orchestrator/references/orchestration-playbook.md`.
- Do not add machine-specific paths as portable defaults. Avoid dependencies or generated files without a clear need.

## Cost, output, and search limits

- Reserve Sonnet for multi-file backend synthesis, complex SQL mutations, and judgment-heavy semantic review. Route simple read-only checks (Git status/diff, dotenv inspection, JSON/`jq` exit checks) and mechanical verification to Haiku-capable profiles.
- Continue multi-step database checks in a resumed session when supported; do not spawn a fresh agent for every check.
- Cap searches with `rg --max-count=30` or `head -n 80`. Restrict Playwright output to failing summaries (`--reporter=line` or `grep -E '✘|Error|Timeout'`). Never use unbounded `find /`; do not traverse `node_modules` unless explicitly requested.
- E2E QA may temporarily archive unused `patch-upgrade` and `php-nest-migration` skills outside `.agents/skills/`, then restore them. Preserve their contents.

## Validation

This documentation/configuration repository has no application build or test suite. For manifest or agent-definition changes, validate JSON and TOML syntax with the standard library:

```sh
python3 - <<'PY'
import json, tomllib
from pathlib import Path
for path in (Path("plugin.json"), Path(".agents/plugins/marketplace.json"), Path(".claude-plugin/plugin.json"), Path(".claude-plugin/marketplace.json"), Path("package.json")):
    json.loads(path.read_text())
for path in Path("agents").glob("*.toml"):
    tomllib.loads(path.read_text())
for pattern in (".kiro/agents/*.json", "skills/setup-kiro-subagents/references/kiro-agents/*.json"):
    for path in Path(".").glob(pattern):
        json.loads(path.read_text())
print("JSON and TOML syntax OK")
PY
```

For documentation edits, verify referenced paths, commands, links, and code fences. If available, run `claude plugin validate .` after Claude Code agent or manifest changes.
