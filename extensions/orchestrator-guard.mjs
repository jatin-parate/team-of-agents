// Pi extension. Only the lead session is guarded; specialist processes are not.
import { isAbsolute, relative, resolve, sep } from "node:path";
import { lstatSync, realpathSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { homedir } from "node:os";

const LIMIT = 85_000;
const STATE = "team-of-agents:orchestrator-guard";
const SKILLS = ["tech-lead-orchestrator", "tech-lead-planner", "setup-pi-agents", "setup-kiro-subagents"];
const LEADS = new Set(SKILLS.slice(0, 2));
const SKILL_PATHS = new Map(SKILLS.map((name) => [
  fileURLToPath(new URL(`../skills/${name}/SKILL.md`, import.meta.url)), name,
]));
const PLAYBOOK_PATH = fileURLToPath(new URL("../skills/tech-lead-orchestrator/references/orchestration-playbook.md", import.meta.url));
const LEAD_PROMPT = /^<skill name="(tech-lead-orchestrator|tech-lead-planner)" location="([^"\r\n]+)">\n/;
// Workflow dispatch emits this internal admission hook for each child.
const DELEGATION_TOOLS = new Set(["subagent", "subagent_launch"]);
const LEAD_TOOLS = new Set(["read", "subagent"]);
const MAX_LEAD_READ_LINES = 200;
const LEAD_MODE_MARKER = "[HARNESS:team-of-agents mode=lead]";
const LEAD_MODE_INSTRUCTIONS = `${LEAD_MODE_MARKER}\nYou coordinate specialist agents. Available tools are limited to bounded read and subagent dispatch. Do not execute commands or edit/write files. You may inspect plans, diffs, context maps, and specifically targeted source files inside the workspace, and Pi session subagent artifacts; every read must include a limit from 1 to ${MAX_LEAD_READ_LINES} lines. Delegate broad discovery and all changes.`;
function isWithin(root, candidate) {
  const rel = relative(root, candidate);
  return rel === "" || (rel !== ".." && !rel.startsWith(`..${sep}`) && !isAbsolute(rel));
}

function isExistingContextMapWrite(path, cwd) {
  if (path === null) return false;
  const rel = relative(resolve(cwd, ".pi"), path);
  if (!/^context-map-[^/\\]+\.md$/.test(rel)) return false;
  try {
    const stat = lstatSync(path);
    return stat.isFile() || stat.isSymbolicLink();
  } catch {
    return false;
  }
}
const COMPACTION_INSTRUCTIONS = [
  "Preserve the task metadata block exactly: repo_root, branch, commit_hook_format, and lint_cmd;",
  "preserve the goal, scope and repositories; every in-scope requirement ID, description and acceptance criterion;",
  "every authorized task, dependency, owner and status; approved decisions with sources, assumptions, questions,",
  "blockers, verification expectations and results, context-map and durable checkpoint paths, coverage manifest",
  "and source version, missing pages, and next action. Preserve changes newer than the checkpoint explicitly.",
  "After compaction, delegate a writer to reconcile any newer preserved facts into the checkpoint in bounded stages,",
  "then use a fresh code-explorer briefing and reconcile coverage before dependent dispatches;",
  "if a complete working view cannot be recovered from authorized durable evidence, report the blocker.",
].join(" ");

function notify(ctx, message, level = "info") {
  if (ctx.hasUI) ctx.ui.notify(message, level);
}

export default function orchestratorGuard(pi) {
  let active = false;
  let compacting = false;
  let attemptedAt = null;
  let previousTools = null;

  function restrictLeadTools() {
    const available = new Set(pi.getAllTools().map((tool) => tool.name));
    pi.setActiveTools([...LEAD_TOOLS].filter((name) => available.has(name)));
  }

  function setActive(value, ctx) {
    if (value) {
      if (!active) previousTools = pi.getActiveTools();
      restrictLeadTools();
    } else if (active && previousTools !== null) {
      pi.setActiveTools(previousTools);
      previousTools = null;
    }
    if (active === value) return;
    active = value;
    pi.appendEntry(STATE, { active });
    notify(ctx, `Team of Agents guard ${active ? "on" : "off"}.`);
  }

  function compactIfNeeded(ctx, interruptedRun) {
    const tokens = ctx.getContextUsage()?.tokens;
    if (!active || compacting || !Number.isFinite(tokens)) return;
    if (tokens < LIMIT) {
      attemptedAt = null;
      return;
    }
    // Avoid a retry loop when compaction fails or cannot remove enough context.
    if (attemptedAt !== null && tokens <= attemptedAt + 4_000) return;
    attemptedAt = tokens;
    compacting = true;
    notify(ctx, "Team of Agents: 85K context checkpoint reached; compacting.");
    const onError = () => {
      compacting = false;
      // Avoid echoing provider errors or other potentially sensitive payloads.
      notify(ctx, "Team of Agents: automatic compaction failed. Save a checkpoint and retry with /compact.", "warning");
    };
    try {
      ctx.compact({
        customInstructions: COMPACTION_INSTRUCTIONS,
        onError,
        onComplete: () => {
          compacting = false;
          notify(ctx, interruptedRun
            ? "Team of Agents: compacted during a tool loop. Send a follow-up to resume from a fresh briefing; the interrupted run was not replayed."
            : "Team of Agents: compacted. Reconcile a fresh briefing before the next dependent dispatch.");
        },
      });
    } catch {
      onError();
    }
  }

  pi.on("session_start", (_event, ctx) => {
    const prior = ctx.sessionManager.getBranch().findLast((entry) =>
      entry.type === "custom" && entry.customType === STATE);
    const wasActive = prior?.data?.active === true;
    active = false;
    compacting = false;
    attemptedAt = null;
    setActive(wasActive, ctx);
    compactIfNeeded(ctx, false);
  });

  pi.on("before_agent_start", (event, ctx) => {
    if (typeof event.prompt !== "string") return;
    const match = LEAD_PROMPT.exec(event.prompt);
    if (match && SKILL_PATHS.get(resolve(ctx.cwd, match[2])) === match[1]) {
      setActive(true, ctx);
    }
    if (active && event.systemPromptOptions) {
      const options = event.systemPromptOptions;
      options.selectedTools = pi.getActiveTools();
      if (!options.appendSystemPrompt?.includes(LEAD_MODE_MARKER)) {
        options.appendSystemPrompt = [options.appendSystemPrompt, LEAD_MODE_INSTRUCTIONS].filter(Boolean).join("\n\n");
      }
    }
  });

  pi.on("tool_call", (event, ctx) => {
    const toolPath = typeof event.input?.path === "string" ? resolve(ctx.cwd, event.input.path) : null;
    if (event.toolName === "write" && isExistingContextMapWrite(toolPath, ctx.cwd)) {
      return {
        block: true,
        reason: "[HARNESS:team-of-agents rule=context-map-preserve] This context map already exists. Use the native edit tool to update only the assigned section; do not overwrite earlier sections.",
      };
    }

    const path = event.toolName === "read" ? toolPath : null;
    const skill = path === null ? undefined : SKILL_PATHS.get(path);
    if (LEADS.has(skill)) setActive(true, ctx);
    if (active && event.toolName === "read") {
      const { offset, limit } = event.input ?? {};
      if (!Number.isInteger(limit) || limit < 1 || limit > MAX_LEAD_READ_LINES) {
        return {
          block: true,
          reason: `[HARNESS:team-of-agents mode=lead rule=bounded-read] Read calls require an explicit limit from 1 to ${MAX_LEAD_READ_LINES} lines. Retry with a bounded offset/limit window.`,
        };
      }
      if (offset !== undefined && (!Number.isInteger(offset) || offset < 1)) {
        return {
          block: true,
          reason: "[HARNESS:team-of-agents mode=lead rule=bounded-read] Offset must be a positive line number. Retry with a valid offset and a limit of at most 200.",
        };
      }
    }
    const allowedLeadRead = active && path !== null && (() => {
      try {
        const workspacePath = realpathSync(ctx.cwd);
        const target = realpathSync(path);
        const sessionsPath = resolve(homedir(), ".pi/agent/sessions");
        if (isWithin(sessionsPath, path)) {
          const canonicalSessions = realpathSync(sessionsPath);
          const parts = relative(canonicalSessions, target).split(sep);
          if (isWithin(canonicalSessions, target) && parts.length >= 3 && parts.slice(1, -1).includes("subagent-artifacts")) return true;
        }
        const rel = relative(workspacePath, target);
        const excluded = rel.split(sep).some((part) => part === ".git" || part === "node_modules" || part === ".aws" || part === ".codex" || part.startsWith(".env"));
        return isWithin(workspacePath, target) && !excluded;
      } catch {
        return false;
      }
    })();
    if (!active || DELEGATION_TOOLS.has(event.toolName) || skill || path === PLAYBOOK_PATH || allowedLeadRead) return;
    // Block before execution, not after stdout may have reached the model or session.
    return {
      block: true,
      reason: "[HARNESS:team-of-agents mode=lead rule=tool-boundary] Lead mode allows bounded workspace and Pi session artifact reads and subagent dispatch only. Product edits and command execution remain delegated. Do not retry through another direct tool.",
    };
  });

  pi.on("turn_end", (event, ctx) => {
    if (event.toolResults?.length) compactIfNeeded(ctx, true);
  });
  pi.on("agent_settled", (event, ctx) => {
    if (!event.aborted) compactIfNeeded(ctx, false);
  });

  pi.registerCommand("team-orchestrator-guard", {
    description: "Team of Agents lead guard: on | off | status",
    handler: async (args, ctx) => {
      const mode = args.trim();
      if (mode === "on" || mode === "off") {
        setActive(mode === "on", ctx);
        if (active) compactIfNeeded(ctx, false);
      } else {
        notify(ctx, `Team of Agents guard: ${active ? "on" : "off"} (85K). Use on or off to change this session.`);
      }
    },
  });
}
