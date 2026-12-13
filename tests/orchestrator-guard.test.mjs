import assert from "node:assert/strict";
import test from "node:test";
import { fileURLToPath } from "node:url";
import extension from "../extensions/orchestrator-guard.mjs";

const playbook = fileURLToPath(new URL("../skills/tech-lead-orchestrator/references/orchestration-playbook.md", import.meta.url));
const skill = (name) => fileURLToPath(new URL(`../skills/${name}/SKILL.md`, import.meta.url));

function harness(branch = []) {
  const hooks = new Map(), commands = new Map(), compactions = [], notices = [];
  let tokens;
  const ctx = {
    cwd: "/test-project",
    hasUI: true,
    ui: { notify: (message) => notices.push(message) },
    sessionManager: { getBranch: () => branch },
    getContextUsage: () => ({ tokens }),
    compact: (options) => compactions.push(options),
  };
  const pi = {
    on: (name, handler) => hooks.set(name, handler),
    registerCommand: (name, command) => commands.set(name, command),
    appendEntry: (customType, data) => branch.push({ type: "custom", customType, data }),
  };
  extension(pi);
  const fire = (name, event = {}) => hooks.get(name)(event, ctx);
  return {
    branch, compactions, notices, fire,
    usage: (value) => { tokens = value; },
    call: (toolName, input = {}) => fire("tool_call", { toolName, input }),
    command: (args) => commands.get("team-orchestrator-guard").handler(args, ctx),
    activate: (name = "tech-lead-orchestrator") => fire("before_agent_start", {
      prompt: `<skill name="${name}" location="${skill(name)}">\n...</skill>`,
    }),
  };
}

test("inactive normal and child sessions leave tools and compaction alone", () => {
  const h = harness();
  h.fire("session_start");
  assert.equal(h.call("bash"), undefined);
  h.usage(110_000);
  h.fire("turn_end", { toolResults: [{}] });
  h.fire("agent_settled");
  assert.equal(h.compactions.length, 0);
});

test("trusted lead skill activates delegation-only tooling before commands run", () => {
  const h = harness();
  h.fire("before_agent_start", { prompt: '<skill name="tech-lead-orchestrator" location="/wrong/SKILL.md">\n' });
  assert.equal(h.call("bash"), undefined);
  h.activate();
  for (const name of ["bash", "powershell", "grep", "db_query", "write", "read"]) {
    assert.equal(h.call(name)?.block, true, name);
  }
  for (const name of ["subagent", "subagent_supervisor"]) assert.equal(h.call(name), undefined);
  assert.equal(h.call("read", { path: skill("setup-pi-agents") }), undefined);
  assert.equal(h.call("read", { path: playbook }), undefined);
  assert.equal(h.call("read", { path: "/test-project/skills/tech-lead-orchestrator/references/orchestration-playbook.md" })?.block, true);
  assert.equal(h.call("write", { path: playbook })?.block, true);
});

test("reading the installed planner activates guard; resume restores it until disabled", async () => {
  const h = harness();
  assert.equal(h.call("read", { path: skill("tech-lead-planner") }), undefined);
  assert.equal(h.call("bash")?.block, true);
  const resumed = harness(h.branch);
  resumed.fire("session_start");
  assert.equal(resumed.call("bash")?.block, true);
  await resumed.command("off");
  assert.equal(resumed.call("bash"), undefined);
  const later = harness(h.branch);
  later.fire("session_start");
  assert.equal(later.call("bash"), undefined);
});

test("at 85K, compact once during a tool loop and preserve reconciliation instructions", () => {
  const h = harness();
  h.activate();
  h.usage(84_999);
  h.fire("turn_end", { toolResults: [{}] });
  assert.equal(h.compactions.length, 0);
  h.usage(85_000);
  h.fire("turn_end", { toolResults: [{}] });
  h.fire("agent_settled", { aborted: true });
  assert.equal(h.compactions.length, 1);
  assert.match(h.compactions[0].customInstructions, /requirement ID, description and acceptance criterion/);
  assert.match(h.compactions[0].customInstructions, /changes newer than the checkpoint/);
  assert.match(h.compactions[0].customInstructions, /coverage manifest.*fresh code-explorer briefing/);
  h.compactions[0].onComplete();
  assert.match(h.notices.at(-1), /interrupted run was not replayed/);
  h.fire("agent_settled");
  assert.equal(h.compactions.length, 1);
  h.usage(40_000);
  h.fire("agent_settled");
  h.usage(85_000);
  h.fire("agent_settled");
  assert.equal(h.compactions.length, 2);
});

test("settled handles last turns, suppresses aborts, and does not leak errors", () => {
  const h = harness();
  h.activate();
  h.usage(null);
  h.fire("agent_settled");
  h.usage(85_000);
  h.fire("turn_end", { toolResults: [] });
  h.fire("agent_settled", { aborted: true });
  assert.equal(h.compactions.length, 0);
  h.fire("agent_settled");
  assert.equal(h.compactions.length, 1);
  h.compactions[0].onError(Error("sensitive data"));
  assert.doesNotMatch(h.notices.join("\n"), /sensitive data/);
  h.fire("agent_settled");
  assert.equal(h.compactions.length, 1);
});
