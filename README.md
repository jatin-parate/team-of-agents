# Team of Agents

A portable Agent Plugin that packages the `tech-lead-orchestrator` and `tech-lead-planner` skills for Claude Code, Codex, Kiro, and Pi. It also includes platform-specific companion agent definitions.

The backend and frontend senior engineers implement their respective production-code scopes and unit tests. The test writer owns integration tests for implementation work. When explicitly requested, the backend dev-tester runs targeted API automation against the locally running service, reusing existing suites or adding tests as needed. If startup fails, it can ask you to run the service and provide its port.

For a planning-only session, invoke `tech-lead-planner` with a ticket and target repository. It delegates discovery and produces a plan directory containing requirements, clarifications, design, independent critique, incremental tasks, and verification and rollout guidance. A requirements analyst drafts testable requirements and one batched clarification pack with recommended answers; a design analyst turns supplied mocks into a state inventory and design gaps when a frontend is in scope; an architecture specialist proposes a design; a test strategist maps requirements to test levels, seams, owners, and commands; and a separate critic seeks evidence-based failure modes and documents their disposition. By default it uses `plans/<ticket-id-or-short-slug>/`; provide another path if preferred. When ticket systems, external documentation, or scoped operational evidence are relevant, the `planning-researcher` is instructed to gather them read-only using available authorized tools and configured access. Shell-capable profiles rely on host permissions and the active identity to enforce access; the profile itself does not prevent write commands, install integrations, or grant access. The analyst, architecture, strategist, and critic profiles also rely on instructions and host permissions for their read-only boundaries; Kiro gives them shell access for bounded searches. It assesses frontend and backend scope by default, tracks missing UI design evidence, and plans cross-stack work when required. When the user answers questions or requests revisions, it reconciles affected deliverables, removes resolved items from the open-question list, and provides a concise guide to what changed and what to review. It stops before implementation. In a later session, give the directory and either a selected task or a whole-ticket request to `tech-lead-orchestrator`, which revalidates relevant context before proceeding. The lead receives a complete, paginated briefing of requirements, decisions, authorized tasks and progress from specialists; detailed evidence stays in shared files. Incomplete pages or conflicts block affected work rather than silently dropping scope. The same specialist profiles and platform setup described below are required.

The planning lead checks whether a connected research tool is available to the researcher, not just to the parent session. The plugin does not install or authorize MCP integrations; configure and authenticate the server in the host where the researcher runs. Access and permissions vary by host:

- **Pi:** MCP-dependent research runs in the background. For built-in MCP, select the server in the researcher's local `agentOverrides` tools. For example, if your configured server is named `figma`, merge the following into `~/.pi/agent/settings.json` (or the target project's `.pi/settings.json`), preserving existing settings. Replace the server name with your own and, where supported, restrict selection to the specific read tools. Restart or reload Pi after changing the configuration.

  ```json
  {
    "subagents": {
      "agentOverrides": {
        "planning-researcher": {
          "tools": ["read", "grep", "find", "ls", "bash", "write", "mcp:figma"]
        }
      }
    }
  }
  ```

  This example exposes all selectable tools from that server, which may include write operations. For adapter-provided tools, follow the adapter and `pi-subagents` documentation instead; do not assume a built-in MCP selection works for every adapter.
- **Kiro:** The bundled `planning-researcher` profile includes configured MCP servers and selects their tools. Reinstall the bundled profiles in the target workspace after updating the Power; importing the Power alone does not update workspace agents. MCP tool calls remain subject to Kiro's permissions.
- **Claude Code:** The researcher has no explicit tool allowlist, so it can inherit available tools, subject to host permissions and restrictions. The MCP server still needs to be configured and authenticated in Claude Code.
- **Codex:** Install the companion TOML agent as described below and configure the MCP server for the Codex environment. Tool availability depends on the active Codex host and permissions; a server in Pi is not automatically configured in Codex.
- **GitHub Copilot:** This repository does not install Copilot agent profiles. Register a compatible `planning-researcher` profile and its MCP access in the Copilot surface you use; IDE, CLI and cloud configuration differ.

In every host, verify access from the child itself. The researcher's read-only boundary is instructional; tool availability alone does not enforce it. If a source remains unavailable, the plan records the gap instead of claiming it was reviewed.


Both lead skills default to the smallest suitable model for each assignment. They route clearly scoped, low-risk work to a junior or another small-model specialist and reserve larger models for specific reasoning, risk, or capability needs. The [routing table](skills/tech-lead-orchestrator/references/orchestration-playbook.md#junior-routing-shared-with-the-planning-lead) covers all four harnesses. Junior assignments retain the same ownership, handoff, and independent review requirements. Refresh installed Codex or Kiro companion profiles to pick up the new names.

## Continue work in a fresh session

Use the bundled **save-progress** prompt before leaving a task. It delegates a compact checkpoint to `.team-of-agents/progress/<task-slug>.md` in the target workspace, or to another shared durable Markdown path you provide. In a fresh session, use **resume-progress**, optionally supplying that path or task name. The lead loads the appropriate skill, delegates revalidation, and gives new specialists a fresh context map. If several unfinished tasks match, it asks you to choose. A planning checkpoint resumes planning; request implementation separately.

The commands are invoked explicitly; progress is not saved automatically at each milestone. Save again whenever you need an updated snapshot. If saving fails or work is still running, the lead reports the limitation. The checkpoint is local workspace content that could be committed or shared, so review it for sensitive information. For another machine or provider, make the checkpoint, referenced plans, and relevant workspace changes available there first.

Available entry points:

- **Claude Code:** Plugin installation registers `/team-of-agents:save-progress` and `/team-of-agents:resume-progress` from `commands/`.
- **Pi:** The package registers `/save-progress` and `/resume-progress` as prompt templates. Reload Pi after updating the package.
- **Kiro CLI:** Copy `prompts/save-progress.md` and `prompts/resume-progress.md` from a clone into the target workspace's `.kiro/prompts/`. In CLI V3 invoke `/save-progress` or `/resume-progress`; other CLI harnesses support `@save-progress` and `@resume-progress`. Kiro Power installation alone does not install these prompt files.
- **GitHub Copilot:** In a supported IDE, copy the two files to the target workspace's `.github/prompts/`, renaming them `save-progress.prompt.md` and `resume-progress.prompt.md`, then select the desired prompt in chat. Prompt file support varies by client; for Copilot CLI, include the relevant file as context instead.
- **Codex:** Refer to the appropriate prompt file from an accessible clone in your message and ask Codex to follow it, for example: “Follow `@/path/to/team-of-agents/prompts/save-progress.md`.” Replace the path with your clone's actual path. The plugin does not register these prompt files as Codex slash commands.

These are prompt-driven snapshots, not host startup hooks or guarantees that child processes can be restored. Earlier facts and check results can become stale, so the team verifies relevant state. Loading the skill, checkpoint and necessary files still uses tokens; cost and cache behavior depend on the host, model and billing plan. Avoiding the full old transcript may reduce context, but does not guarantee savings. The Claude command copies and the Pi prompt templates contain the same instructions; keep both pairs in sync when editing.

## Install in Claude Code

From a Claude Code terminal session, add the repository marketplace and install the plugin:

```sh
claude plugin marketplace add jatin-parate/team-of-agents
claude plugin install team-of-agents@team-of-agents
```

Start a new session and invoke `/team-of-agents:tech-lead-orchestrator`. The plugin also registers the specialist agents under the `team-of-agents:` namespace; the skill delegates to names such as `team-of-agents:backend-senior-engineer`.

To check the installation, run `claude plugin list`. The installed plugin includes the skills and fifteen Claude Code subagents.

When enabled, the plugin's `SubagentStart` hook reinforces the five-turn and `node_modules` limits for `code-explorer`; the agent's `maxTurns` setting enforces the turn cap.

## Install in Kiro

You can import the Power from GitHub or from a local clone:

- **GitHub:** In Kiro, open **Powers** → **Add Custom Power** → **Import power from GitHub**, then enter `https://github.com/jatin-parate/team-of-agents`.
- **Local clone:** Open the repository root in Kiro, then choose **Powers** → **Add Custom Power** → **Import power from a folder** and select the repository root.

After installation, start a new chat and ask: “Use the tech-lead-orchestrator skill to plan this engineering task.”

The Power installs skills, not custom-agent profiles. If you installed the Power into another project and the specialist agents are missing, open that project in Kiro and run `/setup-kiro-subagents`. The skill copies this Power's fifteen specialist profiles into the workspace's `.kiro/agents/` folder. Trust the workspace and start a new chat before delegating. When you open this repository itself as the workspace, Kiro loads the profiles directly from `.kiro/agents/`.

The Kiro backend-dev-tester and requirements-analyst profiles use Claude Sonnet 5.5; the other Kiro profiles use Claude Haiku 5.5. Kiro currently marks Haiku 5.5 experimental and limits availability by plan and region. If it is unavailable, choose an available model in Kiro or change the `model` field in `.kiro/agents/`. See [Kiro model availability](https://kiro.dev/docs/models/available-models/).

## Install in Pi

Install this repository as a Pi package:

```sh
pi install git:github.com/jatin-parate/team-of-agents
```

Start a new Pi session and run `/skill:setup-pi-agents`. The setup skill installs the `pi-subagents` package that provides Pi's subagent tool. This repository package then supplies Pi-specific standard and junior specialist profiles. Restart Pi or run `/reload`, then ask Pi to use an agent such as `code-explorer`, `backend-senior-engineer`, or `frontend-senior-engineer`. You can also invoke `/skill:tech-lead-orchestrator` directly.

This setup requires Pi 1.2.0 or newer and a configured Pi provider named `claude-bridge` that exposes `claude-bridge/claude-haiku-5.5` and `claude-bridge/claude-sonnet-5.5`. Check both in Pi’s `/model` picker. Model availability and capabilities depend on your provider and account. This package does not install or authenticate the provider. To run the parent Pi session on claude-bridge as well, use `pi --model claude-bridge/claude-sonnet-5.5` or select a claude-bridge model in `/model`.

Pi agent profiles are in `pi/agents/`; the Codex TOML, Claude Code Markdown, and Kiro JSON profiles are not loaded by Pi. Review package sources before installing them because Pi packages can include executable extensions.

### Pi lead compaction and delegation guard

When Team of Agents is already installed as a Pi package, run `pi update --extensions` after the changes land, then restart Pi or run `/reload`. The package manifest registers the bundled hook; no separate TokenEconomizer install or global compaction setting is required. If you pinned a revision or filtered package extensions, update the pin or include `extensions/orchestrator-guard.mjs`.

The guard activates when Pi expands either installed lead skill via `/skill:…`, or when the lead reads that installed skill. It follows that session across resume; ordinary sessions and fresh specialist children are unchanged. Use `/team-orchestrator-guard status` to check it, or `on`/`off` to change the current session. While active, the lead can delegate, load bundled skills, and read the installed orchestration playbook, but its direct tools (including Bash and direct data-inspection tools) are blocked before execution. This is not a sandbox for other extensions, specialists, or commands the user runs manually.

The hook requests compaction at **85,000 estimated context tokens** at Pi tool-loop and settled boundaries. A mid-loop checkpoint can pause the run; send a follow-up to reconcile preserved changes into the checkpoint, obtain a fresh briefing, and resume. Keep the checkpoint current after material changes; if the complete working view cannot be recovered, affected work remains blocked. This threshold does not guarantee that an individual provider request or the compaction request stays below 100K: token estimates, large inputs, model/provider behavior and tool outputs can cause overshoot. It does not verify cache hit rates, quota rates, or cost savings. Existing progress checkpoints and independent verification remain required.

Backend dev-testing remains opt-in. The tester runs one consolidated read-only preflight before service startup and returns all failures in one sanitized report. On Pi, keep that tester run through sequential milestones, including targeted reruns and cleanup, whenever it remains eligible. See the [Kiro provider boundary and offline prefix check](docs/pi-kiro-prompt-cache.md) for the caching limits.

### Pi assistant telemetry

The local helper combines assistant message events from a parent session JSONL and its immediate child logs matching `*/run-0/session.jsonl`. It keeps the first record for each top-level event `id`, orders the output by timestamp, and writes JSONL to stdout.

Add an alias to your shell configuration, replacing the path with your local clone:

```sh
export TEAM_OF_AGENTS_DIR="/path/to/team-of-agents"
alias pi-assistant-telemetry='python3 "$TEAM_OF_AGENTS_DIR/scripts/pi-assistant-telemetry.py"'
```

Run it with the parent JSONL path and the directory that contains its child run directories:

```sh
pi-assistant-telemetry /path/to/parent-session.jsonl /path/to/parent-session-directory
```

For a compact parent-plus-child audit, run `scripts/pi_audit.py` with a Pi session ID or prefix. It reads the Pi session directory by default, includes child `run-*` transcripts, and writes a JSON report to stdout unless `-o` is supplied. For another session root, pass `--sessions-dir`.

```sh
python3 "$TEAM_OF_AGENTS_DIR/scripts/pi_audit.py" <session-id-or-prefix> --sessions-dir "$HOME/.pi/agent/sessions" -o audit.json
```

## Install the plugin

From the cloned repository, add its marketplace and install the plugin:

```sh
codex plugin marketplace add .
codex plugin install team-of-agents@team-of-agents
```

The plugin makes the bundled skill available to Codex. Try: “Use the tech-lead-orchestrator skill to plan this engineering task.”

## Install the companion agents

Codex plugins do not currently register custom agent TOML files. To use these definitions as subagents, copy them into your user agent directory:

```sh
mkdir -p ~/.codex/agents
cp agents/*.toml ~/.codex/agents/
```

Restart Codex after copying. The `backend-senior-engineer` and `test-writer` definitions also refer to a separately installed TDD skill at `/Users/jparate/.agents/skills/tdd/SKILL.md`; update those `skills.config` paths to your local TDD skill location before using them elsewhere. The `documentation-writer` agent explores an assigned feature slice and writes Markdown documentation only.

The Codex agent definitions use `gpt-6-luna`. The backend dev-tester and the planning `requirements-analyst` use Sonnet in Claude Code, Kiro, and Pi; the frontend dev-tester and the planning `design-analyst` and `test-strategist` use Haiku 5.5 for cost.

## Working with coding agents

See [`AGENTS.md`](AGENTS.md) for repository-specific guidance and validation steps. Claude Code plugin installation includes the skill and subagents. Codex plugin installation provides the skill only; copy the agent TOML files separately and restart Codex. Kiro Power installation also provides the skill only; use `/setup-kiro-subagents` in the target workspace to install the Kiro profiles. Pi package installation provides its skill and Pi-specific profiles; use `/skill:setup-pi-agents` to install Pi's subagent tool.

## Repository layout

- `plugin.json`: portable plugin manifest.
- `.agents/plugins/marketplace.json`: repo marketplace catalog.
- `.claude-plugin/`: Claude Code plugin and marketplace manifests.
- `hooks/`: Claude Code plugin lifecycle hooks.
- `package.json`: Pi package manifest, exposing the skills directory.
- `scripts/`: Claude hook, Pi assistant event combiner, and Pi session audit helper.
- `skills/`: skills bundled into the plugin.
- `agents/`: companion Codex TOML and Claude Code Markdown agent definitions.
- `pi/agents/`: Pi-specific subagent profiles (kept outside `agents/` so Claude Code does not load them as `team-of-agents:pi:*`).
- `.kiro/agents/`: Kiro project custom-agent profiles.
- `skills/setup-kiro-subagents/`: Power skill that installs the specialist profiles into another Kiro workspace.
