#!/usr/bin/env python3
"""
pi_audit.py — Aggregate a Pi coding agent session (parent + all child subagent
transcripts, including detached/resumed runs) into a single compact JSON file.

Usage:
    python3 pi_audit.py <session-id-or-prefix>
    python3 pi_audit.py 01a212c9-2904-72cf-842f-4842c9438b6b -o audit.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

# Anthropic API list rates ($ per 1M tokens):
# (input, output, cache_read, cache_write_5m, cache_write_1h)
PRICING_2026: dict[str, tuple[float, float, float, float, float]] = {
    "haiku-5-5_le100k": (0.10, 0.50, 0.01, 0.125, 0.20),
    "haiku-5-5_gt100k": (0.50, 2.50, 0.05, 0.625, 1.00),
    "sonnet-5-5": (2.00, 10.00, 0.10, 2.50, 4.00),
    "sonnet-5": (2.00, 10.00, 0.20, 2.50, 4.00),
    "opus-5-5": (4.00, 20.00, 0.20, 5.00, 8.00),
    "opus-5": (5.00, 25.00, 0.50, 6.25, 10.00),
    "haiku-4-5": (1.00, 5.00, 0.10, 1.25, 2.00),
    "sonnet-4-6": (3.00, 15.00, 0.30, 3.75, 6.00),
    "sonnet-4-5": (3.00, 15.00, 0.30, 3.75, 6.00),
    "opus-4-6": (5.00, 25.00, 0.50, 6.25, 10.00),
}

SECRET_RE = re.compile(
    r"(\b[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH)[A-Z0-9_]*\s*=\s*)(['\"]?)([^\s'\"`]+)\2",
    re.IGNORECASE,
)
BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)


def redact(text: str | None, max_len: int = 400) -> str:
    if not text:
        return ""
    cleaned = SECRET_RE.sub(r"\1\2<REDACTED>\2", text)
    cleaned = BEARER_RE.sub(r"\1<REDACTED>", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


def parse_ts(ts: Any) -> datetime | None:
    if not ts:
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts / 1000.0)
    if isinstance(ts, str):
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def pricing_bucket(model: str, prompt_tokens: int) -> str:
    m = (model or "").lower()
    if "haiku-5-5" in m or "haiku-5.5" in m:
        return "haiku-5-5_gt100k" if prompt_tokens > 100_000 else "haiku-5-5_le100k"
    for key in (
        "sonnet-5-5",
        "sonnet-5",
        "opus-5-5",
        "opus-5",
        "haiku-4-5",
        "sonnet-4-6",
        "sonnet-4-5",
        "opus-4-6",
    ):
        if key in m or key.replace("-", ".") in m:
            return key
    return "sonnet-5-5"


def usage_count(usage: Any, *keys: str) -> int | None:
    """Return the first valid token counter, keeping provider aliases visible."""
    if not isinstance(usage, dict):
        return None
    for key in keys:
        value = usage.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value
    return None


def usage_tokens(usage: Any) -> int | None:
    """Normalize Pi child usage and common provider usage shapes to total tokens."""
    total = usage_count(usage, "tokens", "totalTokens", "total_tokens")
    if total is not None:
        return total
    components = (
        usage_count(usage, "input", "input_tokens", "uncachedInputTokens"),
        usage_count(usage, "output", "output_tokens", "outputTokens"),
        usage_count(usage, "reasoning", "reasoning_tokens"),
        usage_count(usage, "cacheRead", "cache_read_input_tokens", "cacheReadInputTokens"),
        usage_count(usage, "cacheWrite", "cache_creation_input_tokens", "cacheWriteInputTokens"),
    )
    present = [value for value in components if value is not None]
    return sum(present) if present else None


def calc_cost(model: str, usage: dict[str, Any]) -> tuple[str, float, float]:
    inp = usage_count(usage, "input", "input_tokens", "uncachedInputTokens") or 0
    out = usage_count(usage, "output", "output_tokens", "outputTokens") or 0
    cr = usage_count(usage, "cacheRead", "cache_read_input_tokens", "cacheReadInputTokens") or 0
    cw = usage_count(usage, "cacheWrite", "cache_creation_input_tokens", "cacheWriteInputTokens") or 0
    bucket = pricing_bucket(model, inp + cr + cw)
    r_in, r_out, r_cr, r_cw5, r_cw1 = PRICING_2026[bucket]
    base = (inp * r_in + out * r_out + cr * r_cr) / 1_000_000.0
    cost_5m = base + (cw * r_cw5) / 1_000_000.0
    cost_1h = base + (cw * r_cw1) / 1_000_000.0
    return bucket, cost_5m, cost_1h


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def find_session_paths(
    session_id: str, sessions_root: Path
) -> tuple[Path, list[Path]]:
    candidates = [
        p
        for p in sessions_root.rglob(f"*{session_id}*.jsonl")
        if "/run-" not in p.as_posix() and "\\run-" not in p.as_posix()
    ]
    if not candidates:
        raise FileNotFoundError(
            f"No Pi session JSONL matching '{session_id}' under {sessions_root}"
        )
    # Prefer exact suffix match if multiple prefixes match
    exact = [p for p in candidates if p.stem.endswith(session_id)]
    parent_file = sorted(exact or candidates)[-1]

    sibling_dir = parent_file.with_suffix("")
    child_files: list[Path] = []
    if sibling_dir.is_dir():
        child_files = sorted(sibling_dir.glob("*/run-*/session.jsonl"))
    return parent_file, child_files


def deduplicate_assistant_entries(
    entries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Deduplicate streamed assistant entries while preserving chronological order."""
    ordered_keys: list[str] = []
    latest_by_key: dict[str, dict[str, Any]] = {}
    for idx, entry in enumerate(entries):
        if entry.get("type") != "message":
            continue
        msg = entry.get("message") or {}
        if msg.get("role") != "assistant":
            continue
        dedup_key = msg.get("id") or entry.get("id") or f"idx-{idx}"
        if dedup_key not in latest_by_key:
            ordered_keys.append(dedup_key)
        latest_by_key[dedup_key] = entry
    return [latest_by_key[k] for k in ordered_keys]


def summarize_tool_call(tc: dict[str, Any]) -> dict[str, Any]:
    name = tc.get("name") or "unknown"
    args = tc.get("arguments") or tc.get("input") or {}
    if not isinstance(args, dict):
        return {"name": name, "args": redact(str(args), 160)}

    compact: dict[str, Any] = {}
    for k in ("action", "agent", "id", "label", "async", "path", "pattern", "reason"):
        if k in args and args[k] is not None:
            compact[k] = redact(str(args[k]), 120)
    if "command" in args:
        compact["command"] = redact(str(args["command"]), 200)
    if "task" in args:
        compact["task"] = redact(str(args["task"]), 220)
    if "message" in args:
        compact["message"] = redact(str(args["message"]), 200)
    return {"name": name, "args": compact}


def aggregate_usage(
    assistant_entries: list[dict[str, Any]], layer: str
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    by_bucket: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "layer": layer,
            "model": "",
            "tier": "",
            "turns": 0,
            "input": 0,
            "output": 0,
            "reasoning": 0,
            "cacheRead": 0,
            "cacheWrite": 0,
            "totalTokens": 0,
            "providerReportedCostUsd": 0.0,
            "estApiCost5mUsd": 0.0,
            "estApiCost1hUsd": 0.0,
        }
    )
    turns_detail: list[dict[str, Any]] = []

    for entry in assistant_entries:
        msg = entry.get("message") or {}
        usage = msg.get("usage")
        if not isinstance(usage, dict):
            continue
        model = msg.get("model") or "unknown"
        inp = usage_count(usage, "input", "input_tokens", "uncachedInputTokens") or 0
        out = usage_count(usage, "output", "output_tokens", "outputTokens") or 0
        reas = usage_count(usage, "reasoning", "reasoning_tokens") or 0
        cr = usage_count(usage, "cacheRead", "cache_read_input_tokens", "cacheReadInputTokens") or 0
        cw = usage_count(usage, "cacheWrite", "cache_creation_input_tokens", "cacheWriteInputTokens") or 0
        tot = usage_count(usage, "totalTokens", "total_tokens") or (inp + out + cr + cw)
        cost_obj = usage.get("cost") if isinstance(usage.get("cost"), dict) else {}
        prov_cost = float(cost_obj.get("total") or 0.0)

        bucket, c5, c1 = calc_cost(model, usage)
        rec = by_bucket[f"{model}|{bucket}"]
        rec["model"] = model
        rec["tier"] = bucket
        rec["turns"] += 1
        rec["input"] += inp
        rec["output"] += out
        rec["reasoning"] += reas
        rec["cacheRead"] += cr
        rec["cacheWrite"] += cw
        rec["totalTokens"] += tot
        rec["providerReportedCostUsd"] += prov_cost
        rec["estApiCost5mUsd"] += c5
        rec["estApiCost1hUsd"] += c1

        turns_detail.append(
            {
                "id": entry.get("id"),
                "timestamp": entry.get("timestamp"),
                "model": model,
                "promptTokens": inp + cr + cw,
                "outputTokens": out,
                "cacheRead": cr,
                "cacheWrite": cw,
                "durationMs": msg.get("durationMs"),
                "stopReason": msg.get("stopReason"),
            }
        )

    rows = []
    for rec in by_bucket.values():
        denom = rec["cacheRead"] + rec["cacheWrite"] + rec["input"]
        rec["cacheHitPct"] = round((rec["cacheRead"] / denom * 100.0), 2) if denom else 0.0
        rec["providerReportedCostUsd"] = round(rec["providerReportedCostUsd"], 4)
        rec["estApiCost5mUsd"] = round(rec["estApiCost5mUsd"], 4)
        rec["estApiCost1hUsd"] = round(rec["estApiCost1hUsd"], 4)
        rows.append(rec)

    return {"byModelTier": rows}, turns_detail



SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".venv", "__pycache__"}


def _est_tok(obj: Any) -> int:
    if obj is None:
        return 0
    if isinstance(obj, str):
        return max(1, round(len(obj) / 4.0)) if obj else 0
    try:
        s = json.dumps(obj, ensure_ascii=False)
    except TypeError:
        s = str(obj)
    return max(1, round(len(s) / 4.0)) if s else 0


def _safe_json(path: Path) -> dict[str, Any] | None:
    try:
        obj = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return obj if isinstance(obj, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _is_mcp_tool(tool_name: str, server_names: set[str]) -> tuple[bool, str | None]:
    low = tool_name.lower()
    if low.startswith("mcp__"):
        parts = tool_name.split("__")
        return True, parts[1] if len(parts) > 2 else "unknown"
    for srv in server_names:
        sl = srv.lower()
        if low.startswith(f"{sl}_") or low.startswith(f"{sl}:") or low.startswith(f"{sl}/"):
            return True, srv
    return False, None


def compute_pi_bloat_audit(
    cwd_str: str | None,
    parent_turns: list[dict[str, Any]],
    first_user_est: int,
    parent_tool_stats: dict[str, dict[str, Any]],
    parent_heaviest: list[dict[str, Any]],
    parent_files_read: set[str],
    ext_snapshots: list[dict[str, Any]],
    subagent_runs: list[dict[str, Any]],
) -> dict[str, Any]:
    home = Path.home()
    cwd = Path(cwd_str).expanduser() if cwd_str else None

    all_files_read = set(parent_files_read)
    for r in subagent_runs:
        all_files_read.update(r.get("filesRead") or [])
    read_joined = "\n".join(all_files_read)

    # 1) Skills & instruction files
    skill_candidates: list[tuple[str, Path]] = []
    scan_roots: list[tuple[str, Path, str]] = [
        ("global_pi_skills", home / ".pi" / "agent" / "skills", "SKILL.md"),
        ("global_agents_skills", home / ".agents" / "skills", "SKILL.md"),
        ("global_pi_prompts", home / ".pi" / "agent" / "prompts", "*.md"),
    ]
    if cwd and cwd.is_dir():
        scan_roots.extend([
            ("workspace_pi_skills", cwd / ".pi" / "skills", "SKILL.md"),
            ("workspace_agents_skills", cwd / ".agents" / "skills", "SKILL.md"),
        ])
        for fn in ("AGENTS.md", "CLAUDE.md"):
            if (cwd / fn).is_file():
                skill_candidates.append(("workspace_instructions", cwd / fn))
    for fp in (home / ".pi" / "agent" / "AGENTS.md", home / ".claude" / "CLAUDE.md"):
        if fp.is_file():
            skill_candidates.append(("global_instructions", fp))

    for scope, root, pat in scan_roots:
        if not root.is_dir():
            continue
        for f in sorted(root.rglob(pat)):
            if any(part in SKIP_DIRS for part in f.parts):
                continue
            if f.is_file():
                skill_candidates.append((scope, f))

    skills: list[dict[str, Any]] = []
    seen: set[Path] = set()
    for scope, fp in skill_candidates:
        rp = fp.resolve()
        if rp in seen:
            continue
        seen.add(rp)
        try:
            txt = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        toks = _est_tok(txt)
        used = (fp.name in read_joined and fp.parent.name in read_joined) or (str(fp) in read_joined)
        skills.append({
            "scope": scope,
            "path": str(fp),
            "bytes": len(txt.encode("utf-8", errors="replace")),
            "lines": txt.count("\n") + 1,
            "estTokens": toks,
            "referencedInSession": used,
        })
    skills.sort(key=lambda x: x["estTokens"], reverse=True)

    # 2) MCP servers (Pi + Claude Code / claude-bridge)
    mcp_sources: list[tuple[str, Path]] = [
        ("global_pi", home / ".pi" / "agent" / "mcp.json"),
        ("global_claude", home / ".claude.json"),
        ("global_claude_settings", home / ".claude" / "settings.json"),
    ]
    if cwd and cwd.is_dir():
        mcp_sources.extend([
            ("workspace_pi", cwd / ".pi" / "mcp.json"),
            ("workspace_claude", cwd / ".mcp.json"),
        ])

    mcp_servers: dict[str, dict[str, Any]] = {}
    for scope, mp in mcp_sources:
        cfg = _safe_json(mp)
        if not cfg:
            continue
        blocks = [cfg.get("mcpServers")]
        # ~/.claude.json also nests per-project mcpServers under projects[cwd]
        if isinstance(cfg.get("projects"), dict) and cwd_str and isinstance(cfg["projects"].get(cwd_str), dict):
            blocks.append(cfg["projects"][cwd_str].get("mcpServers"))
        for block in blocks:
            if not isinstance(block, dict):
                continue
            for sname, sdef in block.items():
                if not isinstance(sdef, dict):
                    continue
                disabled = bool(sdef.get("disabled", False))
                cmd = sdef.get("command")
                url = sdef.get("url")
                env_keys = sorted(sdef["env"].keys()) if isinstance(sdef.get("env"), dict) else []
                mcp_servers[f"{scope}:{sname}"] = {
                    "name": sname,
                    "scope": scope,
                    "configFile": str(mp),
                    "enabled": not disabled,
                    "transport": "http" if url else ("stdio" if cmd else "unknown"),
                    "command": Path(str(cmd)).name if cmd else None,
                    "envKeyNames": env_keys,
                }
    mcp_list = list(mcp_servers.values())
    server_names = {s["name"] for s in mcp_list}

    # 3) Pi extensions, packages & agent definitions
    pi_settings = _safe_json(home / ".pi" / "agent" / "settings.json") or {}
    ws_settings = _safe_json(cwd / ".pi" / "settings.json") if (cwd and cwd.is_dir()) else {}
    ext_files: list[str] = []
    for edir in [home / ".pi" / "agent" / "extensions", (cwd / ".pi" / "extensions") if cwd else None]:
        if edir and edir.is_dir():
            for ef in sorted(edir.iterdir()):
                if ef.name not in SKIP_DIRS:
                    ext_files.append(str(ef))
    agent_defs: list[dict[str, Any]] = []
    for adir in [home / ".pi" / "agent" / "agents", (cwd / ".pi" / "agents") if cwd else None]:
        if adir and adir.is_dir():
            for af in sorted(adir.rglob("*.md")) + sorted(adir.rglob("*.json")):
                if af.is_file():
                    try:
                        txt = af.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        txt = ""
                    agent_defs.append({"name": af.stem, "path": str(af), "estTokens": _est_tok(txt)})

    # 4) Merge per-tool bloat stats across orchestrator + all subagents
    merged_tools: dict[str, dict[str, Any]] = {}
    all_heavy: list[dict[str, Any]] = []

    def absorb(actor: str, stats: dict[str, Any], heavy: list[dict[str, Any]]) -> None:
        for tname, st in (stats or {}).items():
            rec = merged_tools.setdefault(
                tname,
                {"tool": tname, "calls": 0, "inputEstTokens": 0, "outputEstTokens": 0, "maxOutputEstTokens": 0, "errors": 0},
            )
            rec["calls"] += st.get("calls", 0)
            rec["inputEstTokens"] += st.get("inputEstTokens", 0)
            rec["outputEstTokens"] += st.get("outputEstTokens", 0)
            rec["maxOutputEstTokens"] = max(rec["maxOutputEstTokens"], st.get("maxOutputEstTokens", 0))
            rec["errors"] += st.get("errors", 0)
        for h in heavy or []:
            all_heavy.append({"actor": actor, **h})

    absorb("orchestrator", parent_tool_stats, parent_heaviest)
    for r in subagent_runs:
        label = f"subagent:{r.get('agent') or r.get('runId', '')[:8]}"
        absorb(label, r.get("toolBloatStats") or {}, r.get("heaviestToolCalls") or [])

    tool_rows: list[dict[str, Any]] = []
    mcp_calls_by_server: dict[str, dict[str, Any]] = {}
    for rec in merged_tools.values():
        calls = rec["calls"] or 1
        rec["avgOutputEstTokens"] = round(rec["outputEstTokens"] / calls, 1)
        is_mcp, srv = _is_mcp_tool(rec["tool"], server_names)
        rec["isMcp"] = is_mcp
        if is_mcp and srv:
            rec["mcpServer"] = srv
            ms = mcp_calls_by_server.setdefault(srv, {"calls": 0, "inputEstTokens": 0, "outputEstTokens": 0, "toolsUsed": []})
            ms["calls"] += rec["calls"]
            ms["inputEstTokens"] += rec["inputEstTokens"]
            ms["outputEstTokens"] += rec["outputEstTokens"]
            ms["toolsUsed"].append(rec["tool"])
        tool_rows.append(rec)

    tool_rows.sort(key=lambda x: x["outputEstTokens"], reverse=True)
    all_heavy.sort(key=lambda x: x["outputEstTokens"], reverse=True)

    # 5) Exact cold-start baseline tax (Turn 1 prompt tokens minus initial user message)
    orch_turn1_prompt = parent_turns[0]["promptTokens"] if parent_turns else 0
    orch_baseline_tax = max(0, orch_turn1_prompt - first_user_est)
    sub_baseline_by_agent: dict[str, list[int]] = defaultdict(list)
    for r in subagent_runs:
        cs = r.get("coldStartBaselineTokens")
        if isinstance(cs, int) and cs > 0:
            sub_baseline_by_agent[str(r.get("agent") or "unknown")].append(cs)
    sub_baseline_summary = {
        ag: {"runs": len(vals), "avgBaselineTokens": round(sum(vals) / len(vals)), "maxBaselineTokens": max(vals)}
        for ag, vals in sub_baseline_by_agent.items()
    }

    enabled_mcps = [s for s in mcp_list if s["enabled"]]
    used_srv_lower = {k.lower() for k in mcp_calls_by_server}
    unused_enabled_mcps = [s["name"] for s in enabled_mcps if s["name"].lower() not in used_srv_lower]

    flags: list[dict[str, Any]] = []
    if orch_baseline_tax >= 15000:
        flags.append({
            "severity": "high",
            "category": "context",
            "message": f"Orchestrator Turn-1 baseline tax is {orch_baseline_tax:,} real tokens (system + skills + tools + extensions + MCP schemas).",
            "metric": orch_baseline_tax,
        })
    if unused_enabled_mcps:
        flags.append({
            "severity": "high",
            "category": "mcp",
            "message": f"{len(unused_enabled_mcps)} enabled MCP server(s) had 0 tool calls in this session: {', '.join(sorted(set(unused_enabled_mcps)))}",
            "metric": len(unused_enabled_mcps),
        })
    for f in skills:
        if f["estTokens"] >= 2500:
            flags.append({
                "severity": "medium",
                "category": "skills",
                "message": f"Large skill/instruction file ({f['estTokens']:,} est tokens, scope={f['scope']}): {f['path']}",
                "metric": f["estTokens"],
            })
    for tr in tool_rows[:5]:
        if tr["tool"] != "subagent" and (tr["maxOutputEstTokens"] >= 4000 or tr["avgOutputEstTokens"] >= 1500):
            flags.append({
                "severity": "medium",
                "category": "tools",
                "message": f"Tool '{tr['tool']}' returned heavy outputs ({tr['outputEstTokens']:,} est tokens across {tr['calls']} calls; max {tr['maxOutputEstTokens']:,}).",
                "metric": tr["outputEstTokens"],
            })

    return {
        "coldStartBaseline": {
            "orchestratorTurn1PromptTokens": orch_turn1_prompt,
            "orchestratorEstimatedSystemToolsSkillsMcpTax": orch_baseline_tax,
            "subagentBaselineByRole": sub_baseline_summary,
        },
        "skillsAndSteering": {
            "filesCount": len(skills),
            "totalCorpusEstTokens": sum(i["estTokens"] for i in skills),
            "largestFiles": skills[:20],
        },
        "mcpServers": {
            "configuredCount": len(mcp_list),
            "enabledCount": len(enabled_mcps),
            "usedInSessionCount": len(mcp_calls_by_server),
            "unusedEnabledServers": sorted(set(unused_enabled_mcps)),
            "usageByServer": mcp_calls_by_server,
            "configuredServers": mcp_list,
        },
        "pluginsAndExtensions": {
            "globalPackages": pi_settings.get("packages") or [],
            "globalExtensions": pi_settings.get("extensions") or [],
            "workspacePackages": (ws_settings or {}).get("packages") or [],
            "workspaceExtensions": (ws_settings or {}).get("extensions") or [],
            "localExtensionFiles": ext_files,
            "subagentResolvedExtensionSamples": ext_snapshots[:3],
            "agentDefinitions": sorted(agent_defs, key=lambda a: a["estTokens"], reverse=True)[:20],
        },
        "toolBloat": {
            "totalToolOutputEstTokens": sum(r["outputEstTokens"] for r in tool_rows),
            "totalToolInputEstTokens": sum(r["inputEstTokens"] for r in tool_rows),
            "perToolBreakdown": tool_rows[:25],
            "topHeaviestToolCalls": all_heavy[:12],
        },
        "bloatFlags": flags,
    }


def build_audit(session_id: str, sessions_root: Path) -> dict[str, Any]:
    parent_file, child_files = find_session_paths(session_id, sessions_root)
    parent_entries = load_jsonl(parent_file)

    header = next((e for e in parent_entries if e.get("type") == "session"), {})
    parent_assistant = deduplicate_assistant_entries(parent_entries)
    parent_usage_summary, parent_turns = aggregate_usage(parent_assistant, "orchestrator")

    # Extract timeline & harvest subagent metadata keyed by runId
    timeline: list[dict[str, Any]] = []
    run_meta_from_parent: dict[str, dict[str, Any]] = {}
    compactions: list[dict[str, Any]] = []
    bridge_events: list[dict[str, Any]] = []
    model_changes: list[dict[str, Any]] = []
    user_timestamps: list[datetime] = []
    parent_tool_stats: dict[str, dict[str, Any]] = {}
    parent_tool_in_by_id: dict[str, int] = {}
    parent_dispatch_by_id: dict[str, dict[str, Any]] = {}
    parent_heaviest: list[dict[str, Any]] = []
    parent_files_read: set[str] = set()
    ext_snapshots: list[dict[str, Any]] = []
    first_user_est = 0

    for entry in parent_entries:
        etype = entry.get("type")
        ts_str = entry.get("timestamp")
        ts_dt = parse_ts(ts_str)

        if etype == "model_change":
            mc = {
                "timestamp": ts_str,
                "provider": entry.get("provider"),
                "modelId": entry.get("modelId"),
            }
            model_changes.append(mc)
            timeline.append({"type": "model_change", **mc})

        elif etype == "compaction":
            comp = {
                "id": entry.get("id"),
                "timestamp": ts_str,
                "tokensBefore": entry.get("tokensBefore"),
                "summaryPreview": redact(entry.get("summary"), 250),
            }
            compactions.append(comp)
            timeline.append({"type": "compaction", **comp})

        elif etype == "custom":
            ctype = entry.get("customType") or ""
            if "claude-bridge" in ctype or "claude-bridge" in json.dumps(entry):
                bridge_events.append(
                    {
                        "timestamp": ts_str,
                        "customType": ctype,
                        "data": redact(json.dumps(entry.get("data")), 200),
                    }
                )

        elif etype == "custom_message" and entry.get("customType") == "subagent-notify":
            details = entry.get("details") or {}
            for run in details.get("runs", []):
                if not isinstance(run, dict) or not run.get("runId"):
                    continue
                meta = run_meta_from_parent.setdefault(run["runId"], {})
                for source, target in (("agent", "agent"), ("sessionName", "sessionName")):
                    if run.get(source) is not None:
                        meta[target] = run[source]
                tokens = usage_tokens(run.get("usage"))
                if tokens is not None:
                    meta["parentLoggedTokens"] = tokens

        elif etype == "message":
            msg = entry.get("message") or {}
            role = msg.get("role")
            content = msg.get("content")

            if role == "user":
                if ts_dt:
                    user_timestamps.append(ts_dt)
                if first_user_est == 0:
                    first_user_est = _est_tok(content)
                text_parts = []
                if isinstance(content, str):
                    text_parts.append(content)
                elif isinstance(content, list):
                    for blk in content:
                        if isinstance(blk, dict) and blk.get("type") == "text":
                            text_parts.append(blk.get("text") or "")
                timeline.append(
                    {
                        "id": entry.get("id"),
                        "timestamp": ts_str,
                        "role": "user",
                        "text": redact(" ".join(text_parts), 300),
                    }
                )

            elif role == "assistant":
                tcs = []
                text_snip = ""
                if isinstance(content, list):
                    for blk in content:
                        if not isinstance(blk, dict):
                            continue
                        btype = blk.get("type")
                        if btype in ("toolCall", "tool_use"):
                            tcs.append(summarize_tool_call(blk))
                            pt_name = str(blk.get("name") or "unknown")
                            pt_args = blk.get("arguments") or blk.get("input") or {}
                            if pt_name == "subagent" and blk.get("id") and isinstance(pt_args, dict):
                                parent_dispatch_by_id[str(blk["id"])] = pt_args
                            pt_in = _est_tok(pt_args)
                            if blk.get("id"):
                                parent_tool_in_by_id[str(blk["id"])] = pt_in
                            pst = parent_tool_stats.setdefault(pt_name, {"calls": 0, "inputEstTokens": 0, "outputEstTokens": 0, "maxOutputEstTokens": 0, "errors": 0})
                            pst["calls"] += 1
                            pst["inputEstTokens"] += pt_in
                            if isinstance(pt_args, dict) and isinstance(pt_args.get("path"), str):
                                parent_files_read.add(pt_args["path"])
                        elif btype == "text" and not text_snip:
                            text_snip = redact(blk.get("text"), 240)
                usage = msg.get("usage") or {}
                timeline.append(
                    {
                        "id": entry.get("id"),
                        "timestamp": ts_str,
                        "role": "assistant",
                        "model": msg.get("model"),
                        "durationMs": msg.get("durationMs"),
                        "tokens": {
                            "prompt": (usage.get("input") or 0)
                            + (usage.get("cacheRead") or 0)
                            + (usage.get("cacheWrite") or 0),
                            "output": usage.get("output") or 0,
                            "reasoning": usage.get("reasoning") or 0,
                        },
                        "textPreview": text_snip,
                        "toolCalls": tcs,
                    }
                )

            elif role == "toolResult":
                details = msg.get("details") if isinstance(msg.get("details"), dict) else {}
                run_id = details.get("runId")
                results_list = details.get("results") if isinstance(details.get("results"), list) else []
                res0 = results_list[0] if results_list and isinstance(results_list[0], dict) else {}
                pt_rname = str(msg.get("toolName") or "unknown")
                pt_out_est = _est_tok(content)
                pst = parent_tool_stats.setdefault(pt_rname, {"calls": 0, "inputEstTokens": 0, "outputEstTokens": 0, "maxOutputEstTokens": 0, "errors": 0})
                pst["outputEstTokens"] += pt_out_est
                pst["maxOutputEstTokens"] = max(pst["maxOutputEstTokens"], pt_out_est)
                if msg.get("isError"):
                    pst["errors"] += 1
                if pt_out_est >= 500:
                    parent_heaviest.append({"tool": pt_rname, "timestamp": ts_str, "inputEstTokens": parent_tool_in_by_id.get(str(msg.get("toolCallId") or ""), 0), "outputEstTokens": pt_out_est, "isError": bool(msg.get("isError")), "preview": redact(str(content), 220)})
                if isinstance(res0.get("launchResolvedExtensions"), dict) and len(ext_snapshots) < 5:
                    ext_snapshots.append({"agent": res0.get("agent"), "resolved": res0["launchResolvedExtensions"]})
                if run_id:
                    dispatch = parent_dispatch_by_id.get(str(msg.get("toolCallId") or ""), {})
                    dispatch_args = dispatch.get("args") if isinstance(dispatch.get("args"), dict) else {}
                    parent_logged_tokens = usage_tokens(res0.get("usage"))
                    if parent_logged_tokens is None:
                        parent_logged_tokens = usage_tokens(msg.get("usage"))
                    prior_meta = run_meta_from_parent.get(run_id, {})
                    run_meta_from_parent[run_id] = {
                        "agent": res0.get("agent") or (details.get("mission") or {}).get("agent") or dispatch.get("agent") or dispatch_args.get("agent") or prior_meta.get("agent"),
                        "sessionName": res0.get("sessionName") or dispatch.get("sessionName") or dispatch_args.get("sessionName") or prior_meta.get("sessionName"),
                        "missionId": details.get("missionId"),
                        "exitCode": res0.get("exitCode"),
                        "detached": bool(res0.get("detached") or details.get("asyncId")),
                        "detachedReason": res0.get("detachedReason"),
                        "contextMode": res0.get("context") or details.get("context"),
                        "parentLoggedTokens": parent_logged_tokens if parent_logged_tokens is not None else prior_meta.get("parentLoggedTokens"),
                    }
                timeline.append(
                    {
                        "id": entry.get("id"),
                        "timestamp": ts_str,
                        "role": "toolResult",
                        "toolName": msg.get("toolName"),
                        "runId": run_id,
                        "isError": bool(msg.get("isError")),
                        "durationMs": msg.get("durationMs"),
                        "outputPreview": redact(
                            " ".join(
                                b.get("text", "")
                                for b in (content if isinstance(content, list) else [])
                                if isinstance(b, dict)
                            ),
                            260,
                        ),
                    }
                )

    # Process every child subagent session.jsonl
    all_child_assistant: list[dict[str, Any]] = []
    subagent_runs: list[dict[str, Any]] = []

    for cfile in child_files:
        run_id = cfile.parent.parent.name
        run_slot = cfile.parent.name
        centries = load_jsonl(cfile)
        cassist = deduplicate_assistant_entries(centries)
        all_child_assistant.extend(cassist)

        c_usage_summary, _ = aggregate_usage(cassist, "subagent")
        tool_counts: Counter[str] = Counter()
        c_tool_stats: dict[str, dict[str, Any]] = {}
        c_tool_in_by_id: dict[str, int] = {}
        c_heaviest: list[dict[str, Any]] = []
        c_files_read: set[str] = set()
        c_first_user_est = 0
        commands_or_files: list[str] = []
        errors: list[str] = []
        final_text = ""

        timestamps = [parse_ts(e.get("timestamp")) for e in centries]
        valid_ts = [t for t in timestamps if t is not None]
        dur_sec = (
            round((max(valid_ts) - min(valid_ts)).total_seconds(), 2)
            if len(valid_ts) >= 2
            else 0.0
        )

        for e in centries:
            if e.get("type") != "message":
                continue
            m = e.get("message") or {}
            c = m.get("content")
            if m.get("role") == "assistant" and isinstance(c, list):
                for blk in c:
                    if not isinstance(blk, dict):
                        continue
                    if blk.get("type") in ("toolCall", "tool_use"):
                        tname = str(blk.get("name") or "unknown")
                        tool_counts[tname] += 1
                        ct_args = blk.get("arguments") or blk.get("input") or {}
                        ct_in = _est_tok(ct_args)
                        if blk.get("id"):
                            c_tool_in_by_id[str(blk["id"])] = ct_in
                        cst = c_tool_stats.setdefault(tname, {"calls": 0, "inputEstTokens": 0, "outputEstTokens": 0, "maxOutputEstTokens": 0, "errors": 0})
                        cst["calls"] += 1
                        cst["inputEstTokens"] += ct_in
                        if isinstance(ct_args, dict) and isinstance(ct_args.get("path"), str):
                            c_files_read.add(ct_args["path"])
                        targs = blk.get("arguments") or blk.get("input") or {}
                        if isinstance(targs, dict):
                            target = targs.get("path") or targs.get("command") or targs.get("pattern")
                            if target and len(commands_or_files) < 12:
                                commands_or_files.append(f"{tname}: {redact(str(target), 120)}")
                    elif blk.get("type") == "text" and blk.get("text"):
                        final_text = redact(blk.get("text"), 350)
            elif m.get("role") == "user" and c_first_user_est == 0:
                c_first_user_est = _est_tok(c)
            elif m.get("role") == "toolResult":
                res_txt = " ".join(
                    b.get("text", "")
                    for b in (c if isinstance(c, list) else [])
                    if isinstance(b, dict)
                )
                ct_rname = str(m.get("toolName") or "unknown")
                ct_out = _est_tok(res_txt or c)
                cst = c_tool_stats.setdefault(ct_rname, {"calls": 0, "inputEstTokens": 0, "outputEstTokens": 0, "maxOutputEstTokens": 0, "errors": 0})
                cst["outputEstTokens"] += ct_out
                cst["maxOutputEstTokens"] = max(cst["maxOutputEstTokens"], ct_out)
                if m.get("isError"):
                    cst["errors"] += 1
                    errors.append(redact(res_txt, 220))
                if ct_out >= 500:
                    c_heaviest.append({"tool": ct_rname, "timestamp": e.get("timestamp"), "inputEstTokens": c_tool_in_by_id.get(str(m.get("toolCallId") or ""), 0), "outputEstTokens": ct_out, "isError": bool(m.get("isError")), "preview": redact(res_txt, 220)})

        # Sum child run tokens/costs
        c_tot = {
            "turns": sum(r["turns"] for r in c_usage_summary["byModelTier"]),
            "input": sum(r["input"] for r in c_usage_summary["byModelTier"]),
            "output": sum(r["output"] for r in c_usage_summary["byModelTier"]),
            "reasoning": sum(r["reasoning"] for r in c_usage_summary["byModelTier"]),
            "cacheRead": sum(r["cacheRead"] for r in c_usage_summary["byModelTier"]),
            "cacheWrite": sum(r["cacheWrite"] for r in c_usage_summary["byModelTier"]),
            "totalTokens": sum(r["totalTokens"] for r in c_usage_summary["byModelTier"]),
            "estApiCost5mUsd": round(
                sum(r["estApiCost5mUsd"] for r in c_usage_summary["byModelTier"]), 4
            ),
            "estApiCost1hUsd": round(
                sum(r["estApiCost1hUsd"] for r in c_usage_summary["byModelTier"]), 4
            ),
        }
        denom = c_tot["cacheRead"] + c_tot["cacheWrite"] + c_tot["input"]
        c_tot["cacheHitPct"] = round((c_tot["cacheRead"] / denom * 100.0), 2) if denom else 0.0

        pmeta = run_meta_from_parent.get(run_id, {})
        models_used = sorted({r["model"] for r in c_usage_summary["byModelTier"]})

        subagent_runs.append(
            {
                "runId": run_id,
                "runSlot": run_slot,
                "startedAt": min(valid_ts).isoformat() if valid_ts else None,
                "durationSec": dur_sec,
                "agent": pmeta.get("agent"),
                "sessionName": pmeta.get("sessionName"),
                "missionId": pmeta.get("missionId"),
                "exitCode": pmeta.get("exitCode"),
                "detached": pmeta.get("detached", False),
                "detachedReason": pmeta.get("detachedReason"),
                "models": models_used,
                "usage": c_tot,
                "parentLoggedTokens": pmeta.get("parentLoggedTokens"),
                "toolCounts": dict(tool_counts),
                "toolBloatStats": c_tool_stats,
                "heaviestToolCalls": sorted(c_heaviest, key=lambda x: x["outputEstTokens"], reverse=True)[:10],
                "filesRead": sorted(c_files_read),
                "coldStartBaselineTokens": max(0, (((cassist[0].get("message") or {}).get("usage") or {}).get("cacheRead", 0) + ((cassist[0].get("message") or {}).get("usage") or {}).get("cacheWrite", 0) + ((cassist[0].get("message") or {}).get("usage") or {}).get("input", 0)) - c_first_user_est) if cassist else 0,
                "sampleActions": commands_or_files,
                "errors": errors[:5],
                "finalResponsePreview": final_text,
            }
        )

    subagent_runs.sort(key=lambda r: r.get("startedAt") or "")
    child_usage_summary, _ = aggregate_usage(all_child_assistant, "subagent")

    # Combine grand totals
    all_rows = parent_usage_summary["byModelTier"] + child_usage_summary["byModelTier"]
    grand = {
        "turns": sum(r["turns"] for r in all_rows),
        "input": sum(r["input"] for r in all_rows),
        "output": sum(r["output"] for r in all_rows),
        "reasoning": sum(r["reasoning"] for r in all_rows),
        "cacheRead": sum(r["cacheRead"] for r in all_rows),
        "cacheWrite": sum(r["cacheWrite"] for r in all_rows),
        "totalTokens": sum(r["totalTokens"] for r in all_rows),
        "providerReportedCostUsd": round(
            sum(r["providerReportedCostUsd"] for r in all_rows), 4
        ),
        "estApiCost5mUsd": round(sum(r["estApiCost5mUsd"] for r in all_rows), 4),
        "estApiCost1hUsd": round(sum(r["estApiCost1hUsd"] for r in all_rows), 4),
    }
    g_denom = grand["cacheRead"] + grand["cacheWrite"] + grand["input"]
    grand["cacheHitPct"] = round((grand["cacheRead"] / g_denom * 100.0), 2) if g_denom else 0.0

    # Session timing
    all_parent_ts = [
        t for t in (parse_ts(e.get("timestamp")) for e in parent_entries) if t is not None
    ]
    wall_sec = (
        round((max(all_parent_ts) - min(all_parent_ts)).total_seconds(), 1)
        if len(all_parent_ts) >= 2
        else 0.0
    )

    return {
        "schemaVersion": "pi-session-audit-v1",
        "meta": {
            "sessionId": header.get("id") or session_id,
            "cwd": header.get("cwd"),
            "parentSessionFile": str(parent_file),
            "childTranscriptCount": len(child_files),
            "startedAt": min(all_parent_ts).isoformat() if all_parent_ts else None,
            "endedAt": max(all_parent_ts).isoformat() if all_parent_ts else None,
            "wallClockSec": wall_sec,
            "userMessageCount": len(user_timestamps),
            "compactionCount": len(compactions),
            "claudeBridgeEventsCount": len(bridge_events),
        },
        "grandTotals": grand,
        "breakdownByLayerAndModelTier": all_rows,
        "modelChanges": model_changes,
        "compactions": compactions,
        "claudeBridgeEvents": bridge_events,
        "bloatAudit": compute_pi_bloat_audit(
            header.get("cwd"), parent_turns, first_user_est, parent_tool_stats,
            parent_heaviest, parent_files_read, ext_snapshots, subagent_runs
        ),
        "subagentRuns": subagent_runs,
        "orchestratorTimeline": timeline,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export a complete, deduplicated Pi session + subagent audit JSON."
    )
    parser.add_argument("session_id", help="Full or partial Pi session UUID")
    parser.add_argument(
        "-o",
        "--out",
        help="Output JSON file path (default: ./pi-audit-<session-id>.json)",
    )
    parser.add_argument(
        "--sessions-dir",
        default=str(Path.home() / ".pi" / "agent" / "sessions"),
        help="Root Pi sessions directory (default: ~/.pi/agent/sessions)",
    )
    args = parser.parse_args()

    try:
        audit = build_audit(args.session_id, Path(args.sessions_dir).expanduser())
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    short_id = audit["meta"]["sessionId"][:8]
    out_path = Path(args.out) if args.out else Path(f"pi-audit-{short_id}.json")
    out_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")

    gt = audit["grandTotals"]
    size_kb = out_path.stat().st_size / 1024.0
    print(f"Wrote {out_path} ({size_kb:.1f} KB)")
    print(
        f"Session {audit['meta']['sessionId']} | "
        f"Child runs: {audit['meta']['childTranscriptCount']} | "
        f"Total turns: {gt['turns']} | "
        f"Total tokens: {gt['totalTokens']:,} (Cache hit: {gt['cacheHitPct']}%)"
    )
    print(
        f"Provider billed: ${gt['providerReportedCostUsd']:.2f} | "
        f"Est. API value: ${gt['estApiCost5mUsd']:.2f} (5m TTL) – ${gt['estApiCost1hUsd']:.2f} (1h TTL)"
    )
    ba = audit.get("bloatAudit") or {}
    cs = ba.get("coldStartBaseline") or {}
    mi = ba.get("mcpServers") or {}
    print(
        f"Bloat audit | Turn-1 baseline tax: {cs.get('orchestratorEstimatedSystemToolsSkillsMcpTax', 0):,} tok | "
        f"Flags: {len(ba.get('bloatFlags') or [])} | "
        f"MCP enabled/unused: {mi.get('enabledCount', 0)}/{len(mi.get('unusedEnabledServers') or [])} | "
        f"Tool output est tok: {(ba.get('toolBloat') or {}).get('totalToolOutputEstTokens', 0):,}"
    )


if __name__ == "__main__":
    main()
