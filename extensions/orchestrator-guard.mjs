// Pi extension. Only the lead session is guarded; specialist processes are not.
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const LIMIT = 85_000;
const STATE = "team-of-agents:orchestrator-guard";
const SKILLS = ["tech-lead-orchestrator", "tech-lead-planner", "setup-pi-agents", "setup-kiro-subagents"];
const LEADS = new Set(SKILLS.slice(0, 2));
const SKILL_PATHS = new Map(SKILLS.map((name) => [
  fileURLToPath(new URL(`../skills/${name}/SKILL.md`, import.meta.url)), name,
]));
const PLAYBOOK_PATH = fileURLToPath(new URL("../skills/tech-lead-orchestrator/references/orchestration-playbook.md", import.meta.url));
const LEAD_PROMPT = /^<skill name="(tech-lead-orchestrator|tech-lead-planner)" location="([^"\r\n]+)">\n/;
const DELEGATION_TOOLS = new Set(["subagent", "subagent_supervisor"]);
const COMPACTION_INSTRUCTIONS = [
  "Preserve the goal, scope and repositories; every in-scope requirement ID, description and acceptance criterion;",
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

  function setActive(value, ctx) {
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
    active = prior?.data?.active === true;
    compacting = false;
    attemptedAt = null;
    compactIfNeeded(ctx, false);
  });

  pi.on("before_agent_start", (event, ctx) => {
    if (typeof event.prompt !== "string") return;
    const match = LEAD_PROMPT.exec(event.prompt);
    if (match && SKILL_PATHS.get(resolve(ctx.cwd, match[2])) === match[1]) {
      setActive(true, ctx);
    }
  });

  pi.on("tool_call", (event, ctx) => {
    const path = event.toolName === "read" && typeof event.input?.path === "string"
      ? resolve(ctx.cwd, event.input.path) : null;
    const skill = path === null ? undefined : SKILL_PATHS.get(path);
    if (LEADS.has(skill)) setActive(true, ctx);
    if (!active || DELEGATION_TOOLS.has(event.toolName) || skill || path === PLAYBOOK_PATH) return;
    // Block before execution, not after stdout may have reached the model or session.
    return {
      block: true,
      reason: "Team of Agents lead is delegation-only. Route repository discovery to code-explorer, or authorized test-data inspection to backend-dev-tester. Do not retry through another direct tool; delegate to the assigned specialist.",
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
