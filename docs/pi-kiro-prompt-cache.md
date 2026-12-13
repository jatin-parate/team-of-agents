# Pi / Kiro prompt-cache boundary

The direct provider that owns request formatting is [mikeyobrien/pi-provider-kiro](https://github.com/mikeyobrien/pi-provider-kiro/tree/dd93f2e884b60cecd85c7fb4a818fb6d64ba3dba), not this plugin or the separate Kiro ACP bridge. The [published v0.12.3 bundle](https://registry.npmjs.org/pi-provider-kiro/-/pi-provider-kiro-0.12.3.tgz) maps the supplied tools in order, puts the system prompt at the beginning of the first user content when it has not already been prepended to history, and sends a Kiro `conversationState` request. Its request assembly does not define `cache_control` or `cachePoint`. That is evidence about this provider, not proof about what the Kiro service would accept. [Amazon Bedrock's explicit cache points](https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-caching.html) use a different documented API. No explicit breakpoint for this Kiro request was verified. A breakpoint change belongs in the provider source or an approved upstream/fork path, not a patch to an installed bundle.

Keep unchanged role/configuration instructions and tool order stable, append changing milestone instructions as follow-ups, and use the same tester/model for a retained run. Stability here means each role's unchanged prefix keeps its order across requests; models, role-specific prompts, history repairs, and session/cache boundaries can still differ. A model switch is not assumed to reuse cached tokens.

## Offline regression

Unpack the package into a scratch directory without executing or modifying the installed package:

```sh
scratch="$(mktemp -d)"
npm pack pi-provider-kiro@0.12.3 --pack-destination "$scratch" --ignore-scripts
tar -xzf "$scratch/pi-provider-kiro-0.12.3.tgz" -C "$scratch"
KIRO_PROVIDER_0123_BUNDLE="$scratch/package/dist/index.js" node --test tests/kiro-request-prefix.test.mjs
```

The checksum-pinned test executes small excerpts of the published builder offline for two different user suffixes under Sonnet and Haiku model IDs. It checks the supplied system/agent prompt prefix and ordered tool names in the serialized first-turn request. It does not exercise OAuth, history repair, multi-turn service behavior, or provider-side cache accounting. An updated provider version requires a new source audit and fixture.

The supplied audit states that 27 tester runs included one referenced run with a 94.57% cache hit rate and many Sonnet runs at zero; this comparison was not independently rerun. Code-level prefix stability is not a measurement of hit rate, quota, or savings.

## Existing token accounting in the current upstream packages

The installed `pi-subagents` v0.90.0 resolves ambient extensions per launch. Its shared child tool plan disables them when an extension list is explicitly configured or the capability ceiling denies extensions; detached runner sessions otherwise load ambient extensions. The `disableAmbientExtensions` field in this repository's Kiro JSON profiles is a Kiro setting, not a Pi agent frontmatter setting. Pi profiles with no explicit `extensions` list therefore do not establish that detached children disable ambient extensions. An empty list also disables ambient model providers, so do not apply it blindly to Kiro-backed Pi agents. These source findings do not establish the cause of a particular token increase; compare the affected runs' effective tools, extensions and prompts to measure it.

A source check of `mikeyobrien/pi-provider-kiro` v0.12.3 found that `MetadataEvent.tokenUsage` is already mapped into Pi usage: `uncachedInputTokens` becomes uncached input, `cacheReadInputTokens` becomes `cacheRead`, and `cacheWriteInputTokens` becomes `cacheWrite`. `totalTokens` is preferred when present. The provider's event parser uses Kiro's camelCase field names; no matching snake_case header fields were found in the inspected stream contract. When wire cache counters are absent, the provider can optionally estimate repeated prompt tokens and marks those estimates with `cacheEstimated`.

The published provider also offers opt-in `usageTracking.estimateCacheUsage` (disabled by default), which estimates repeated prompt tokens for usage reporting. It does not add request cache markers or prove that Kiro served a cache hit; keep estimates separate from wire-reported cache counters. See the provider's [estimated-usage documentation](https://github.com/mikeyobrien/pi-provider-kiro#estimated-usage).

A source check of `pi-subagents` v0.90.0 found that completed foreground runs return aggregate child usage to the caller, including input, output, cache-read, and cache-write tokens. The checked source does not define a `parentLoggedTokens` field. The uploaded local audit script is now included as `scripts/pi_audit.py`; it derives `parentLoggedTokens` from the returned child usage counters and accepts both Pi-normalized and common snake_case cache fields.

References: [Kiro event parser](https://github.com/mikeyobrien/pi-provider-kiro/blob/main/src/event-parser.ts), [provider stream accounting](https://github.com/mikeyobrien/pi-provider-kiro/blob/main/src/stream.ts), and [pi-subagents aggregate usage](https://github.com/nicobailon/pi-subagents/blob/main/src/runs/foreground/subagent-executor.ts).
