# Agent instructions

## Project purpose

This repository packages the `tech-lead-orchestrator` skill as an installable plugin for Claude Code, Codex, Kiro, and Pi, with platform-specific companion agent definitions. Claude Code loads plugin agents from `agents/*.md`; Codex agents are TOML; Kiro agents are JSON in `.kiro/agents/`; Pi agents are Markdown in `pi/agents/` (outside `agents/` so Claude Code does not discover them) and are exposed through `package.json`. See `README.md` for each platform's install flow.

## Working in this repository

- Keep changes focused on the plugin, its orchestration skill, companion agent definitions, or their documentation.
- Keep `plugin.json` and `.agents/plugins/marketplace.json` consistent when changing plugin identity or metadata.
- Keep `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` identities consistent. Keep Claude agent Markdown files in `agents/` aligned with the role instructions in the Codex TOML definitions, including the role boundaries and test ownership.
- Keep the Pi `package.json` `pi.skills` entry aligned with the repository's skill directories. Do not claim Pi package installation registers the other platforms' agent profiles.
- Keep `pi/agents/*.md` aligned with the role instructions in Codex TOML and Claude Markdown files. `package.json` exposes these profiles through the `pi-subagents` extension; `/skill:setup-pi-agents` installs that extension for the user.
- Do not claim Codex agents are available after Codex plugin installation alone: the TOML definitions must be copied to the user's Codex agent directory, then Codex restarted. Claude Code plugin installation registers the Markdown agents in `agents/`. Kiro profiles in `.kiro/agents/` load when this repo is open as a workspace; importing the Power alone does not register them. The `setup-kiro-subagents` skill copies bundled profiles into another project's `.kiro/agents/` directory on request.
- Keep platform model settings separate: Codex agent TOMLs use `gpt-6-luna`; Kiro agent profiles use `claude-haiku-5.5` except `requirements-analyst`, which uses `claude-sonnet-5.5`; Claude Code agents inherit the active session model, except the read-heavy `code-explorer` and `qa-tester`, and `frontend-dev-tester`, which pin `haiku` for cost (Haiku 5.5 has vision; re-dispatch on Sonnet when subtle visual judgment is needed), and `backend-dev-tester`, which pins Haiku for targeted API checks. The planning-only agents are pinned too: `requirements-analyst` pins Sonnet for ambiguity judgment; `design-analyst` (vision) and `test-strategist` pin Haiku and report low confidence so the planner can re-dispatch on Sonnet. Change that pin in `agents/*.md` frontmatter if quality needs it.
- Maintain junior counterparts across Claude Code, Codex, Kiro (both copies), and Pi for every role routed to a larger or inherited model. Juniors pin the platform’s small model and preserve the standard role’s boundaries; keep the shared routing table, planning workflow, and setup skills in sync. The three roles that are only routed to small models remain single-profile roles.
- Keep the Kiro profiles in `.kiro/agents/` aligned with their bundled copies in `skills/setup-kiro-subagents/references/kiro-agents/` and with the approved roster in `skills/tech-lead-orchestrator/SKILL.md`.
- Keep agent definitions and skill instructions aligned. In particular, preserve role boundaries, test ownership, and the orchestrator's no-direct-implementation boundary. The opt-in `frontend-dev-tester` renders components in isolation with Playwright MCP (existing Storybook or sandbox, else a harness in `/tmp`) and compares them to a JIRA design reference supplied by the orchestrator, including step-by-step workflows with one screenshot per step against orchestrator-supplied steps and frames; the codebase's existing style rules (fonts, tokens, spacing) take precedence over mocks, and mock deviations from them are reported separately, not as mismatches; it also checks UX (focus and keyboard, states and feedback, accessibility basics, responsive and content behavior) against existing codebase patterns and reports gaps as findings even when the ticket is silent; for multi-brand projects it verifies every brand, covering the primary brand at all viewports and other brands at one viewport against their brand tokens, with extra viewports only where a brand's content or elements differ; it never edits production code and requires Playwright MCP to be configured by the user; the Pi profile selects it with `mcp:playwright` (and `mcp:figma` when a Figma server exists), so those servers must be named `playwright` and `figma`. The opt-in `backend-dev-tester` owns its assigned API automation, while `test-writer` owns other integration tests; do not assign overlapping files concurrently. All missing dev-testing discovery goes through `code-explorer`. Both dev-testers keep evidence in `/tmp/dev-test-<task>/` with a `report.md`, save service logs there, stop every service they started, use only project test data against local services, return a structured verdict with owner-tagged findings, and support a Haiku re-check mode for verifying listed findings after fixes. The planning-only `requirements-analyst`, `design-analyst`, and `test-strategist` are used by `tech-lead-planner`, not during implementation; each reads the map and assigned notes, writes only its assigned note, and routes missing discovery through `code-explorer`; `design-analyst` analyzes local design files retrieved by `planning-researcher` and treats codebase style rules as authoritative over mocks. The `documentation-writer` may explore code and edit Markdown documentation only; for documentation work, the orchestrator should use `code-explorer` to identify touchpoints and repository documentation guidance before assigning bounded slices.
- Do not add machine-specific paths as if they were portable defaults. Clearly identify paths users must configure locally.
- Do not add dependencies or generated files for this documentation/configuration-only project without a clear need.

## Subagent Orchestration and Token Rules

- **Synchronous by default:** When dispatching a single subagent, use synchronous execution if the platform supports it. Do not launch one child asynchronously only to wait for it.
- **Avoid status polling:** For parallel asynchronous work, yield after dispatch when the platform provides automatic completion notifications. Do not call status actions to poll a healthy run; check status only when the user asks for an update or a timeout or other problem occurs. Follow platform-specific behavior when automatic completion is unavailable.
- **Bounded discovery escape hatch:** When read-only discovery is scoped to a subdirectory, the explorer may trace upstream writers outside that scope only as needed to verify data or schema provenance. Keep the exception read-only and narrowly tied to the task.

## Validation

There is no application build or test suite in this repository. For changes to manifests or agent definitions, validate JSON and TOML syntax with the standard library:

```sh
python3 - <<'PY'
import json
import tomllib
from pathlib import Path

for path in (
    Path("plugin.json"),
    Path(".agents/plugins/marketplace.json"),
    Path(".claude-plugin/plugin.json"),
    Path(".claude-plugin/marketplace.json"),
    Path("package.json"),
):
    json.loads(path.read_text())
for path in Path("agents").glob("*.toml"):
    tomllib.loads(path.read_text())
for path in Path(".kiro/agents").glob("*.json"):
    json.loads(path.read_text())
for path in Path("skills/setup-kiro-subagents/references/kiro-agents").glob("*.json"):
    json.loads(path.read_text())
pi_manifest = json.loads(Path("package.json").read_text())
for agent_dir in pi_manifest["pi"]["subagents"]["agents"]:
    assert Path(agent_dir).is_dir(), f"Missing Pi agent directory: {agent_dir}"
    assert list(Path(agent_dir).glob("*.md")), f"No Pi agent definitions in: {agent_dir}"
print("JSON and TOML syntax OK")
PY
```

For documentation changes, check that referenced paths and commands match the repository layout and that Markdown links and code blocks are valid.
For Claude Code plugin or agent changes, run `claude plugin validate .` when the Claude Code CLI is available; it validates manifest and agent frontmatter.
