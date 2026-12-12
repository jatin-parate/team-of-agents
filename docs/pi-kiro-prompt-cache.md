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
