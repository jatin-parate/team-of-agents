---
name: setup-pi-agents
description: Install Pi subagent support and this repository's specialist agent profiles. Use when setting up team-of-agents in Pi or when its subagents are missing.
---

# Set up Team of Agents in Pi

Install the Pi subagent extension and this repository's Pi package so Pi can discover and run the specialist profiles.

1. Check installed packages with `pi list` and check Pi’s `/model` picker for both `claude-bridge/claude-haiku-5.5` and `claude-bridge/claude-sonnet-5.5`. These profiles require a separately configured Pi provider named `claude-bridge`; this skill does not install a provider, sign in, change global defaults, or fall back to another provider. If either ID is missing, report which one and ask the user to enable it in their existing claude-bridge provider before dispatching work that needs it.
2. If `npm:pi-subagents` is missing, run:

   ```sh
   pi install npm:pi-subagents
   ```

3. If `git:github.com/jatin-parate/team-of-agents` is missing, run:

   ```sh
   pi install git:github.com/jatin-parate/team-of-agents
   ```

4. If the repository package is already installed and the user asks to update it, run `pi update git:github.com/jatin-parate/team-of-agents`. Update `npm:pi-subagents` separately only when the user asks to update the runner extension.
5. Reload Pi with `/reload`, or restart the session.
6. Confirm the `subagent` tool is available, that both claude-bridge models are registered, and that the repository agents appear. To run the main Pi session on claude-bridge too, select a `claude-bridge/` model in `/model` or launch with `pi --model claude-bridge/claude-sonnet-5.5`. The profiles are `code-explorer`, `backend-senior-engineer`, `frontend-senior-engineer`, `test-writer`, `independent-reviewer`, `qa-tester`, `backend-dev-tester`, `frontend-dev-tester`, `documentation-writer`, `planning-researcher`, `requirements-analyst`, `design-analyst`, `architecture-specialist`, `test-strategist`, and `plan-critic`. The junior profiles are `backend-junior-engineer`, `frontend-junior-engineer`, `junior-test-writer`, `junior-backend-dev-tester`, `junior-frontend-dev-tester`, `junior-requirements-analyst`, `junior-design-analyst`, `junior-architecture-specialist`, `junior-test-strategist`, `junior-plan-critic`, `junior-documentation-writer`, `junior-independent-reviewer`.

If Pi reports a project trust prompt, review the repository and approve it before using project resources. If a package is already installed, do not reinstall it unless the user asks to update it. Do not overwrite local agent definitions; the profiles ship inside the repository's installed Pi package.

The senior engineers, `requirements-analyst`, `documentation-writer`, `architecture-specialist`, and `plan-critic` pin `claude-bridge/claude-sonnet-5.5`; `backend-dev-tester` uses `claude-bridge/claude-haiku-5.5` for targeted API checks. All juniors and other explicitly small profiles pin `claude-bridge/claude-haiku-5.5`. The standard `independent-reviewer` profile defaults to Haiku; use its small pin for bounded, low-risk semantic review and explicitly select `claude-bridge/claude-sonnet-5.5` for consequential or inconclusive semantic review. Use `junior-independent-reviewer` for separate mechanical checks. Verify that the installed provider exposes any capabilities needed by the assignment, especially image input for visual work. If unavailable, report the blocked capability instead of claiming verification or silently changing providers. Some role instructions refer to tools or paths that are specific to another environment; check availability in Pi.

The orchestrator requires exact verification commands in the initial context map, authorizes child agents to execute within assigned scope without another approval prompt, and prohibits `git stash` and `git checkout` in delegation instructions. In Pi, target 10 turns for the explorer, QA tester, and mechanical reviewer, and 16 turns for the backend engineer, frontend engineer, test writer, backend dev-tester, and frontend dev-tester. These are prompt-level limits: `pi-subagents@0.90.0` does not enforce per-child turn budgets. Keep the explorer out of `node_modules` unless the parent requests it. For iterative feedback on the same work item, resume the retained child with `subagent({ action: "resume", id: "<most-recent-run-id>", message: "..." })`; use the latest returned run ID and start fresh after 55,000 prompt/window tokens or 15 turns. A backend engineer may also be resumed for up to five closely related tasks in the same feature slice and module; keep other roles scoped to one work item and start fresh when switching domains. Batch small related polish changes where practical. Use the named junior engineer for bounded, low-risk work; hand off uncertain or behavior-sensitive work to the standard engineer. Do not resume an engineer's Sonnet run above about 40k context for small diagnostics or unrelated work; use a fresh small model for bounded diagnostics and apply the routing gate again for unrelated implementation. The bundled guard enables a per-lead-session 85K estimated-context compaction trigger without changing global settings. Keep child handoffs to 400 tokens or fewer, with longer evidence returned as a path. Check `/team-orchestrator-guard status` after activating a lead skill. If the package uses a custom extension filter, enable its `extensions/orchestrator-guard.mjs` entry. If Pi package setup needs shell commands while the guard is on, ask the user to run them; do not bypass the lead restrictions.
