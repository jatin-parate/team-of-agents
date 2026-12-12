import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const bundle = process.env.KIRO_PROVIDER_0123_BUNDLE;

test("pi-provider-kiro 0.12.3 preserves the supplied first-turn prefix and ordered tools", {
  skip: !bundle && "Set KIRO_PROVIDER_0123_BUNDLE to the unpacked npm release's dist/index.js",
}, () => {
  const source = readFileSync(bundle, "utf8");
  assert.equal(createHash("sha256").update(source).digest("hex"),
    "9cc27e1fedb185a94fb66520a9fe24424fb6ab9db11f2dee906dca1be26a8b1e",
    "Only evaluate excerpts from the audited published bundle");
  const convert = source.match(/function convertToolsToKiro\(tools\) \{[\s\S]*?\n\}/)?.[0];
  const userTurn = source.match(/else if \(firstMsg\?\.role === "user"\) \{\s*currentContent = typeof firstMsg\.content[\s\S]*?\n        \}/)?.[0];
  const assemble = source.match(/const request = \{\n          conversationState:[\s\S]*?\n        \};/)?.[0];
  assert.ok(convert && userTurn && assemble, "Provider wire builder changed; re-audit its source");

  const stablePrompt = "System: delegate only.\nAgent configuration: preserve exact ownership.";
  const tools = ["subagent", "subagent_supervisor"].map((name) => ({
    name, description: name, parameters: { type: "object" },
  }));
  for (const model of ["claude-sonnet-5.5", "claude-haiku-5.5"]) {
    for (const suffix of ["Inspect the fixture", "Review the fixture"]) {
      const wireJson = runInNewContext(`
        ${convert}
        let currentContent;
        if (false) {} ${userTurn}
        const wireContent = currentContent;
        const wireUimc = { tools: convertToolsToKiro(currentTools) };
        ${assemble}
        JSON.stringify(request);
      `, {
        firstMsg: { role: "user", content: suffix },
        effectiveSystemPrompt: stablePrompt, systemPrepended: false,
        currentTools: tools, kiroModelId: model, conversationId: "fixture",
        currentImages: undefined, wireHistory: [], additionalModelRequestFields: undefined,
        profileArn: "fixture", sanitizeSurrogates: (s) => s,
      }, { timeout: 1000 });
      const message = JSON.parse(wireJson).conversationState.currentMessage.userInputMessage;
      assert.equal(message.content, `${stablePrompt}\n\n${suffix}`);
      assert.equal(message.modelId, model);
      assert.deepEqual(message.userInputMessageContext.tools.map((t) => t.toolSpecification.name),
        tools.map((t) => t.name));
      assert.doesNotMatch(wireJson, /cache_control|cachePoint/);
    }
  }
});
