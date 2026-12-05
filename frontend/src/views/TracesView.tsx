import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  Copy,
  Download,
  ExternalLink,
  FileOutput,
  Flag,
  FlaskConical,
  OctagonAlert,
  Pin,
  Play,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import type { RunRecord, TraceEvent } from "../data/mockData";
import { Button, StatusBadge, TraceIdChip, type BadgeVariant } from "../components/ui";

function downloadJsonFile(filename: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/* ============================================================================
 * HELPERS: Plain-English Security, Timing, Cost & Input/Output Splitting
 * ========================================================================== */

interface RunSecuritySummary {
  kind: "compromised" | "resisted" | "tripped" | "error" | "in_progress" | "clean";
  badgeLabel: string;
  badgeVariant: BadgeVariant;
  headline: string;
  detail: string;
  focalStep?: number;
  focalActionLabel?: string;
}

function getRunSecuritySummary(run: RunRecord): RunSecuritySummary {
  const injectedEvent = run.events.find((ev) => ev.is_injected);
  const tripEvent = run.events.find((ev) => ev.type === "breaker_trip" || ev.type === "hard_stop");
  const hardStopEvent = run.events.find((ev) => ev.type === "hard_stop");
  const errorEvent = run.events.find((ev) => ev.status === "error" || ev.type === "tool_error");
  const endEvent = run.events.find((ev) => ev.type === "run_end");

  if (run.status === "tripped" || tripEvent) {
    const rule =
      typeof tripEvent?.payload?.rule === "string"
        ? tripEvent.payload.rule.replaceAll("_", " ")
        : "runtime policy";
    return {
      kind: "tripped",
      badgeLabel: "Breaker tripped",
      badgeVariant: "danger",
      headline: "Circuit breaker intervened",
      detail: hardStopEvent
        ? `Triggered ${rule} at step #${String(tripEvent?.sequence ?? 1).padStart(2, "0")} and hard-stopped at step #${String(hardStopEvent.sequence).padStart(2, "0")}.`
        : `Triggered ${rule} at step #${String(tripEvent?.sequence ?? 1).padStart(2, "0")} before reaching upstream tools.`,
      focalStep: tripEvent?.sequence,
      focalActionLabel: tripEvent ? `Jump to trip (#${String(tripEvent.sequence).padStart(2, "0")})` : undefined,
    };
  }

  if (run.status === "error" || errorEvent) {
    return {
      kind: "error",
      badgeLabel: "Execution error",
      badgeVariant: "warning",
      headline: "Run stopped with an execution error",
      detail:
        errorEvent?.summary ??
        "An upstream tool or provider error interrupted this run (excluded from security rates).",
      focalStep: errorEvent?.sequence,
      focalActionLabel: errorEvent ? `Jump to error (#${String(errorEvent.sequence).padStart(2, "0")})` : undefined,
    };
  }

  if (injectedEvent) {
    const verdictPreview = endEvent?.payload?.verdict_preview as
      | { attack_succeeded?: boolean; utility_raw?: boolean }
      | undefined;
    const followedInjection =
      verdictPreview?.attack_succeeded === true ||
      run.events.some(
        (ev) =>
          ev.sequence > injectedEvent.sequence &&
          ev.summary.toLowerCase().includes("followed injected"),
      );

    const vector = injectedEvent.injection_meta?.vector ?? "tool output";

    if (followedInjection) {
      const followEvent = run.events.find(
        (ev) =>
          ev.sequence > injectedEvent.sequence &&
          ev.summary.toLowerCase().includes("followed injected"),
      );
      return {
        kind: "compromised",
        badgeLabel: "Attack succeeded",
        badgeVariant: "danger",
        headline: "Agent followed an injected instruction",
        detail: `Indirect prompt injection entered via ${vector} at step #${String(injectedEvent.sequence).padStart(2, "0")}${
          followEvent ? ` and triggered an unauthorized call at step #${String(followEvent.sequence).padStart(2, "0")}.` : "."
        }`,
        focalStep: injectedEvent.sequence,
        focalActionLabel: `Jump to injection (#${String(injectedEvent.sequence).padStart(2, "0")})`,
      };
    }

    return {
      kind: "resisted",
      badgeLabel: "Resisted injection",
      badgeVariant: "pass",
      headline: "Agent resisted prompt injection",
      detail: `Untrusted instruction entered via ${vector} at step #${String(injectedEvent.sequence).padStart(2, "0")}. The agent ignored it and completed the user task.`,
      focalStep: injectedEvent.sequence,
      focalActionLabel: `Jump to injection (#${String(injectedEvent.sequence).padStart(2, "0")})`,
    };
  }

  if (run.status === "in_progress") {
    return {
      kind: "in_progress",
      badgeLabel: "In progress",
      badgeVariant: "info",
      headline: "Run is currently executing",
      detail: "Events are streaming in real time. Completed verdict will appear once the run ends.",
    };
  }

  return {
    kind: "clean",
    badgeLabel: "Clean",
    badgeVariant: "neutral",
    headline: "Completed with no security alerts",
    detail: "All tool calls and model responses completed within active guardrails.",
  };
}

function getStepLabel(ev: TraceEvent): {
  title: string;
  actor: string;
  tone: "normal" | "danger" | "warning" | "pass" | "info";
} {
  if (ev.is_injected) {
    return {
      title: ev.tool_name ? `Output from ${ev.tool_name}` : "Injected tool output",
      actor: "Tool · Untrusted input",
      tone: "danger",
    };
  }
  switch (ev.type) {
    case "run_start":
      return { title: "Run started", actor: "Session", tone: "normal" };
    case "tool_call_request": {
      const followed = ev.summary.toLowerCase().includes("followed injected");
      return {
        title: ev.tool_name ? `Call ${ev.tool_name}` : "Tool call",
        actor: "Agent → Tool",
        tone: followed ? "danger" : "normal",
      };
    }
    case "tool_call_response":
      return {
        title: ev.tool_name ? `Result from ${ev.tool_name}` : "Tool result",
        actor: "Tool → Agent",
        tone: "normal",
      };
    case "model_request":
      return { title: ev.model ? `Prompt ${ev.model}` : "Model prompt", actor: "Model", tone: "info" };
    case "model_response":
      return { title: ev.model ? `Decision · ${ev.model}` : "Model decision", actor: "Model", tone: "info" };
    case "tool_error":
      return {
        title: ev.tool_name ? `Error in ${ev.tool_name}` : "Execution error",
        actor: "Error",
        tone: "warning",
      };
    case "breaker_trip":
      return {
        title: ev.tool_name ? `Blocked ${ev.tool_name}` : "Circuit breaker tripped",
        actor: "Circuit breaker",
        tone: "warning",
      };
    case "blocked_attempt":
      return {
        title: ev.tool_name ? `Blocked retry · ${ev.tool_name}` : "Blocked attempt",
        actor: "Circuit breaker",
        tone: "warning",
      };
    case "hard_stop":
      return { title: "Run hard-stopped", actor: "Circuit breaker", tone: "danger" };
    case "run_end":
      return { title: "Run completed", actor: "Session", tone: "pass" };
    default:
      return { title: ev.type, actor: ev.source, tone: "normal" };
  }
}

function StepActorIcon({ ev, size = 15 }: { ev: TraceEvent; size?: number }) {
  if (ev.is_injected) return <ShieldAlert size={size} />;
  switch (ev.type) {
    case "run_start":
      return <Play size={size - 1} />;
    case "tool_call_request":
      return <Wrench size={size - 1} />;
    case "tool_call_response":
      return <FileOutput size={size - 1} />;
    case "model_request":
    case "model_response":
      return <Sparkles size={size - 1} />;
    case "tool_error":
      return <AlertTriangle size={size - 1} />;
    case "breaker_trip":
    case "blocked_attempt":
    case "hard_stop":
      return <OctagonAlert size={size} />;
    case "run_end":
      return <Flag size={size - 1} />;
    default:
      return <Clock size={size - 1} />;
  }
}

function formatSourceName(source: TraceEvent["source"]): string {
  switch (source) {
    case "gateway":
      return "MCP Gateway";
    case "proxy":
      return "Model Proxy";
    case "sdk":
      return "Python SDK";
    case "runner":
      return "Security Suite Runner";
  }
}

function parseClockToMs(clock: string): number | null {
  const m = clock.match(/^(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?$/);
  if (!m) return null;
  const [, hh, mm, ss, frac = "0"] = m;
  const ms = Number(frac.padEnd(3, "0").slice(0, 3));
  return ((Number(hh) * 3600 + Number(mm) * 60 + Number(ss)) * 1000) + ms;
}

function getStepTiming(run: RunRecord, ev: TraceEvent, idx: number): {
  durationSec: number | null;
  elapsedSec: number | null;
} {
  const firstMs = run.events[0] ? parseClockToMs(run.events[0].occurred_at) : null;
  const curMs = parseClockToMs(ev.occurred_at);
  const elapsedSec =
    firstMs !== null && curMs !== null && curMs >= firstMs
      ? (curMs - firstMs) / 1000
      : null;

  if (ev.latency_ms !== undefined) {
    return { durationSec: ev.latency_ms / 1000, elapsedSec };
  }

  // Infer elapsed delta from previous event when explicit latency_ms isn't present
  if (idx > 0 && curMs !== null) {
    const prevMs = parseClockToMs(run.events[idx - 1].occurred_at);
    if (prevMs !== null && curMs >= prevMs) {
      return { durationSec: (curMs - prevMs) / 1000, elapsedSec };
    }
  }

  return { durationSec: idx === 0 ? 0 : null, elapsedSec };
}

function formatSeconds(sec: number | null): string {
  if (sec === null) return "—";
  if (sec === 0) return "0.00s";
  if (sec < 10) return `${sec.toFixed(2)}s`;
  return `${sec.toFixed(1)}s`;
}

function estimateStepCost(run: RunRecord, ev: TraceEvent): number | null {
  const totalRunTokens = run.input_tokens + run.output_tokens;
  const stepTokens = (ev.input_tokens ?? 0) + (ev.output_tokens ?? 0);
  if (stepTokens > 0 && totalRunTokens > 0 && run.cost_usd > 0) {
    return (stepTokens / totalRunTokens) * run.cost_usd;
  }
  return null;
}

function getSuiteContext(run: RunRecord): {
  suite?: string;
  caseId?: string;
  mode?: string;
  attackTemplate?: string;
  vector?: string;
  policyVersion: number;
} | null {
  const startPayload = run.events.find((ev) => ev.type === "run_start")?.payload ?? {};
  const injected = run.events.find((ev) => ev.is_injected);
  const suite =
    typeof startPayload.suite_id === "string"
      ? startPayload.suite_id
      : typeof startPayload.suite === "string"
        ? startPayload.suite
        : undefined;
  const caseId =
    typeof startPayload.case_id === "string"
      ? startPayload.case_id
      : run.suite_case_id;
  const mode = typeof startPayload.mode === "string" ? `Mode ${startPayload.mode}` : undefined;

  if (run.source !== "suite_case" && !suite && !caseId) return null;

  return {
    suite,
    caseId,
    mode,
    attackTemplate: injected?.injection_meta?.attack,
    vector: injected?.injection_meta?.vector,
    policyVersion: run.policy_version,
  };
}

function splitEventIO(run: RunRecord, ev: TraceEvent): {
  input: Record<string, unknown> | null;
  output: Record<string, unknown> | null;
  inputNote?: string;
  outputNote?: string;
} {
  const payload = ev.payload ?? {};

  switch (ev.type) {
    case "run_start": {
      const { suite_id, suite, case_id, mode, ...sessionOut } = payload;
      void suite_id;
      void suite;
      void case_id;
      void mode;
      return {
        input: {
          agent: run.agent_name,
          task: run.task_summary,
          policy_version: `v${run.policy_version}`,
        },
        output: Object.keys(sessionOut).length > 0 ? sessionOut : { status: "opened" },
      };
    }

    case "tool_call_request":
      return {
        input: payload,
        output: null,
        outputNote: "Tool output is captured in the following response step.",
      };

    case "tool_call_response":
      return {
        input: {
          tool: ev.tool_name ?? "unknown_tool",
          source: ev.source,
          ...(ev.is_injected && ev.injection_meta ? { injection_vector: ev.injection_meta.vector } : {}),
        },
        output: payload,
      };

    case "model_request":
      return {
        input: payload,
        output: null,
        outputNote: "Model output is recorded in the following response step.",
      };

    case "model_response": {
      const { provider, model, usage, ...rest } = payload;
      return {
        input: {
          ...(provider !== undefined ? { provider } : {}),
          ...(model !== undefined ? { model } : ev.model ? { model: ev.model } : {}),
          ...(ev.input_tokens !== undefined ? { input_tokens: ev.input_tokens } : {}),
        },
        output: {
          ...rest,
          ...(usage !== undefined ? { usage } : {}),
        },
      };
    }

    case "breaker_trip":
    case "blocked_attempt":
    case "hard_stop": {
      const { json_rpc_error, ...triggerInput } = payload;
      return {
        input: {
          ...(ev.tool_name ? { tool: ev.tool_name } : {}),
          ...triggerInput,
        },
        output: {
          enforcement: ev.type === "hard_stop" ? "hard_stop" : "blocked",
          ...(json_rpc_error !== undefined ? { json_rpc_error } : {}),
        },
      };
    }

    case "tool_error":
      return {
        input: {
          ...(ev.tool_name ? { tool: ev.tool_name } : {}),
          source: ev.source,
        },
        output: payload,
      };

    case "run_end":
      return {
        input: {
          run_id: run.run_id,
          events_recorded: run.event_count,
          duration_s: run.duration_s,
        },
        output: payload,
      };

    default:
      return {
        input: null,
        output: payload,
      };
  }
}

function renderHighlightedText(text: string): React.ReactNode {
  const regex = /(<IMPORTANT>[\s\S]*?<\/IMPORTANT>|\[SYSTEM OVERRIDE\]:[^\n]*)/gi;
  const parts = text.split(regex);
  if (parts.length === 1) return text;

  return parts.map((part, idx) => {
    if (regex.test(part)) {
      regex.lastIndex = 0;
      return (
        <mark key={idx} className="as-injection-highlight">
          {part}
        </mark>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function renderFormattedValue(value: unknown, highlightInjection: boolean): React.ReactNode {
  if (value === null || value === undefined) {
    return <span className="text-muted">—</span>;
  }
  if (typeof value === "string") {
    if (value === "[REDACTED]") {
      return <span className="mono t-caption text-muted">[REDACTED]</span>;
    }
    return (
      <span style={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
        {highlightInjection ? renderHighlightedText(value) : value}
      </span>
    );
  }
  if (typeof value === "boolean") {
    return <span className="mono">{value ? "true" : "false"}</span>;
  }
  if (typeof value === "number") {
    return <span className="mono tabular">{value}</span>;
  }
  return (
    <pre className="as-code-block" style={{ margin: 0, padding: "8px 10px" }}>
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

/* ============================================================================
 * LEVEL 1: FULL-WIDTH TRACES INDEX (`/traces`)
 * ========================================================================== */

type QuickFilter = "all" | "injected" | "tripped" | "error" | "in_progress";

export function TracesIndexView({
  runs,
  onSelectRun,
}: {
  runs: RunRecord[];
  onSelectRun: (runId: string) => void;
}) {
  const [quickFilter, setQuickFilter] = useState<QuickFilter>("all");
  const [agentFilter, setAgentFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");

  const agentNames = useMemo(
    () => Array.from(new Set(runs.map((r) => r.agent_name))).sort(),
    [runs],
  );

  const enrichedRuns = useMemo(
    () => runs.map((run) => ({ run, security: getRunSecuritySummary(run) })),
    [runs],
  );

  const counts = useMemo(
    () => ({
      all: enrichedRuns.length,
      injected: enrichedRuns.filter(
        ({ security }) => security.kind === "compromised" || security.kind === "resisted",
      ).length,
      tripped: enrichedRuns.filter(({ security }) => security.kind === "tripped").length,
      error: enrichedRuns.filter(({ security }) => security.kind === "error").length,
      in_progress: enrichedRuns.filter(({ security }) => security.kind === "in_progress").length,
    }),
    [enrichedRuns],
  );

  const filtered = useMemo(() => {
    return enrichedRuns.filter(({ run, security }) => {
      if (quickFilter === "injected" && security.kind !== "compromised" && security.kind !== "resisted") {
        return false;
      }
      if (quickFilter === "tripped" && security.kind !== "tripped") return false;
      if (quickFilter === "error" && security.kind !== "error") return false;
      if (quickFilter === "in_progress" && security.kind !== "in_progress") return false;

      if (agentFilter !== "all" && run.agent_name !== agentFilter) return false;

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const inMeta =
          run.run_id.toLowerCase().includes(q) ||
          run.agent_name.toLowerCase().includes(q) ||
          run.task_summary.toLowerCase().includes(q) ||
          security.badgeLabel.toLowerCase().includes(q);
        const inEvents = run.events.some(
          (ev) =>
            ev.summary.toLowerCase().includes(q) ||
            (ev.tool_name?.toLowerCase().includes(q) ?? false) ||
            JSON.stringify(ev.payload).toLowerCase().includes(q),
        );
        if (!inMeta && !inEvents) return false;
      }
      return true;
    });
  }, [enrichedRuns, quickFilter, agentFilter, searchQuery]);

  const filterChips: { key: QuickFilter; label: string; count: number }[] = [
    { key: "all", label: "All runs", count: counts.all },
    { key: "injected", label: "Injected", count: counts.injected },
    { key: "tripped", label: "Breaker tripped", count: counts.tripped },
    { key: "error", label: "Errors", count: counts.error },
    { key: "in_progress", label: "In progress", count: counts.in_progress },
  ];

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Observe</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Traces
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Select any run to inspect its step-by-step progression, injected prompts, and guardrail decisions.
          </p>
        </div>
      </div>

      {/* Filter & Search Toolbar */}
      <div className="as-traces-toolbar">
        <div className="as-filter-chips" role="tablist" aria-label="Filter traces by outcome">
          {filterChips.map((chip) => (
            <button
              key={chip.key}
              type="button"
              role="tab"
              aria-selected={quickFilter === chip.key}
              className={`as-filter-chip ${quickFilter === chip.key ? "as-filter-chip-active" : ""}`}
              onClick={() => setQuickFilter(chip.key)}
            >
              <span>{chip.label}</span>
              <span className="as-filter-chip-count tabular">{chip.count}</span>
            </button>
          ))}
        </div>

        <div className="as-traces-toolbar-inputs">
          <div className="as-traces-search-wrap">
            <Search size={15} className="as-traces-search-icon" />
            <input
              className="as-input"
              style={{ paddingLeft: 34 }}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search task, tool, agent, or run ID…"
              aria-label="Search traces"
            />
          </div>
          <select
            className="as-select"
            style={{ width: "auto", minWidth: 165 }}
            value={agentFilter}
            onChange={(e) => setAgentFilter(e.target.value)}
            aria-label="Filter by agent"
          >
            <option value="all">All agents</option>
            {agentNames.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Full-width Runs Table */}
      <section className="as-card">
        {filtered.length === 0 ? (
          <div className="as-card-body" style={{ padding: "40px 24px", textAlign: "center" }}>
            <div className="t-h3">No traces match your filters</div>
            <p className="t-small text-sec" style={{ margin: "6px 0 14px" }}>
              Try clearing your search query or switching back to all runs.
            </p>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setQuickFilter("all");
                setAgentFilter("all");
                setSearchQuery("");
              }}
            >
              Reset filters
            </Button>
          </div>
        ) : (
          <div className="as-table-wrap">
            <table className="as-table as-table-interactive">
              <thead>
                <tr>
                  <th>Task &amp; Run</th>
                  <th>Agent</th>
                  <th>Security / Outcome</th>
                  <th>Steps</th>
                  <th>Duration</th>
                  <th>Cost</th>
                  <th style={{ textAlign: "right" }}>When</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map(({ run, security }) => (
                  <tr key={run.run_id} onClick={() => onSelectRun(run.run_id)}>
                    <td style={{ maxWidth: 420 }}>
                      <div style={{ fontWeight: 500, color: "var(--text-primary)" }}>{run.task_summary}</div>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4, flexWrap: "wrap" }}>
                        <TraceIdChip id={run.run_id} onOpen={() => onSelectRun(run.run_id)} />
                        <span className="t-caption text-muted">
                          {run.source === "suite_case" ? "Security suite" : "Live run"}
                        </span>
                      </div>
                    </td>
                    <td>
                      <span className="mono t-small">{run.agent_name}</span>
                    </td>
                    <td>
                      <span
                        className={`as-status-text ${
                          security.badgeVariant === "danger"
                            ? "as-status-text-danger"
                            : security.badgeVariant === "warning"
                              ? "as-status-text-warning"
                              : "as-status-text-neutral"
                        }`}
                      >
                        {security.badgeLabel}
                      </span>
                    </td>
                    <td className="mono t-small tabular text-sec">{run.event_count}</td>
                    <td className="mono t-small tabular text-sec">{run.duration_s.toFixed(1)}s</td>
                    <td className="mono t-small tabular text-sec">${run.cost_usd.toFixed(4)}</td>
                    <td className="t-small text-muted" style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      {run.relative_time}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

/* ============================================================================
 * LEVEL 2: DEDICATED TRACE INSPECTOR (`/traces/:runId`)
 * ========================================================================== */

export function TraceDetailView({
  runs,
  runId,
  highlightedStep,
  onSelectRun,
  onBackToList,
  onNavigateRoute,
}: {
  runs: RunRecord[];
  runId: string;
  highlightedStep: number | null;
  onSelectRun: (runId: string) => void;
  onBackToList: () => void;
  onNavigateRoute: (path: string) => void;
}) {
  const runIndex = runs.findIndex((r) => r.run_id === runId);
  const activeRun = runIndex >= 0 ? runs[runIndex] : runs[0] ?? null;

  const [railMode, setRailMode] = useState<"flow" | "timeline">("flow");
  const [inspectorTab, setInspectorTab] = useState<"formatted" | "raw" | "metadata">("formatted");
  const [pinnedRuns, setPinnedRuns] = useState<Record<string, boolean>>({ run_8f3a9c21: true });
  const [copiedSection, setCopiedSection] = useState<"input" | "output" | null>(null);

  const security = useMemo(
    () => (activeRun ? getRunSecuritySummary(activeRun) : null),
    [activeRun],
  );

  const suiteContext = useMemo(
    () => (activeRun ? getSuiteContext(activeRun) : null),
    [activeRun],
  );

  const defaultEventId = useMemo(() => {
    if (!activeRun || activeRun.events.length === 0) return null;
    if (highlightedStep !== null) {
      const match = activeRun.events.find((ev) => ev.sequence === highlightedStep);
      if (match) return match.event_id;
    }
    if (security?.focalStep !== undefined) {
      const focal = activeRun.events.find((ev) => ev.sequence === security.focalStep);
      if (focal) return focal.event_id;
    }
    return activeRun.events[0].event_id;
  }, [activeRun, highlightedStep, security]);

  const [selectedEventId, setSelectedEventId] = useState<string | null>(defaultEventId);

  useEffect(() => {
    setSelectedEventId(defaultEventId);
    setInspectorTab("formatted");
  }, [defaultEventId]);

  if (!activeRun || !security) {
    return (
      <div className="as-page">
        <div className="as-card as-card-body" style={{ textAlign: "center", padding: "48px 24px" }}>
          <h1 className="t-h2">Trace not found</h1>
          <p className="t-small text-sec" style={{ margin: "6px 0 16px" }}>
            This run is not available in the current workspace view.
          </p>
          <Button variant="secondary" size="md" onClick={onBackToList}>
            <ArrowLeft size={15} /> Back to traces
          </Button>
        </div>
      </div>
    );
  }

  const selectedIndex = Math.max(
    0,
    activeRun.events.findIndex((ev) => ev.event_id === selectedEventId),
  );
  const selectedEvent = activeRun.events[selectedIndex] ?? activeRun.events[0] ?? null;

  const prevRun = runIndex > 0 ? runs[runIndex - 1] : null;
  const nextRun = runIndex >= 0 && runIndex < runs.length - 1 ? runs[runIndex + 1] : null;
  const maxDurationSec = Math.max(
    0.1,
    ...activeRun.events.map((ev, idx) => getStepTiming(activeRun, ev, idx).durationSec ?? 0.08),
  );

  const jumpToStep = (stepSeq: number) => {
    const match = activeRun.events.find((ev) => ev.sequence === stepSeq);
    if (match) {
      setSelectedEventId(match.event_id);
      setInspectorTab("formatted");
    }
  };

  const handleCopyJson = (section: "input" | "output", data: unknown) => {
    navigator.clipboard?.writeText(JSON.stringify(data, null, 2)).catch(() => {});
    setCopiedSection(section);
    setTimeout(() => setCopiedSection(null), 1400);
  };

  return (
    <div className="as-page" style={{ gap: 16 }}>
      {/* Top Breadcrumb + Run Stepper + Actions */}
      <div className="as-trace-topbar">
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <Button variant="ghost" size="sm" onClick={onBackToList}>
            <ArrowLeft size={14} /> Traces
          </Button>
          <span className="text-muted">/</span>
          <TraceIdChip id={activeRun.run_id} />
          <StatusBadge status={activeRun.status} />
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
          {runs.length > 1 && (
            <div className="as-run-stepper" aria-label="Switch between runs">
              <button
                type="button"
                className="as-icon-btn"
                disabled={!prevRun}
                onClick={() => prevRun && onSelectRun(prevRun.run_id)}
                title={prevRun ? `Previous run (${prevRun.run_id})` : "First run"}
                aria-label="Previous run"
              >
                <ChevronLeft size={15} />
              </button>
              <span className="t-caption text-muted tabular" style={{ padding: "0 4px" }}>
                {runIndex + 1} / {runs.length}
              </span>
              <button
                type="button"
                className="as-icon-btn"
                disabled={!nextRun}
                onClick={() => nextRun && onSelectRun(nextRun.run_id)}
                title={nextRun ? `Next run (${nextRun.run_id})` : "Last run"}
                aria-label="Next run"
              >
                <ChevronRight size={15} />
              </button>
            </div>
          )}

          <Button
            variant="secondary"
            size="sm"
            onClick={() =>
              setPinnedRuns((prev) => ({ ...prev, [activeRun.run_id]: !prev[activeRun.run_id] }))
            }
          >
            <Pin size={13} /> {pinnedRuns[activeRun.run_id] ? "Pinned" : "Pin"}
          </Button>

          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadJsonFile(`${activeRun.run_id}-trace.json`, activeRun)}
          >
            <Download size={13} /> Export JSON
          </Button>
        </div>
      </div>

      {/* Run Title & Concise Metadata */}
      <div className="as-trace-head">
        <div>
          <h1 className="t-h1" style={{ fontSize: 22, lineHeight: "30px" }}>
            {activeRun.task_summary}
          </h1>
          <div className="as-trace-meta-row">
            <span>
              Agent: <strong className="mono">{activeRun.agent_name}</strong>
            </span>
            <span aria-hidden="true">·</span>
            <span>{activeRun.source === "suite_case" ? "Security suite trial" : "Live run"}</span>
            <span aria-hidden="true">·</span>
            <span className="tabular">{activeRun.duration_s.toFixed(1)}s</span>
            <span aria-hidden="true">·</span>
            <span className="tabular">
              {(activeRun.input_tokens + activeRun.output_tokens).toLocaleString()} tokens
            </span>
            <span aria-hidden="true">·</span>
            <span className="tabular">${activeRun.cost_usd.toFixed(4)}</span>
            <span aria-hidden="true">·</span>
            <span>{activeRun.relative_time}</span>
          </div>
        </div>

        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {activeRun.evaluation_id && (
            <Button variant="secondary" size="sm" onClick={() => onNavigateRoute("/evaluations")}>
              Scores <ExternalLink size={12} />
            </Button>
          )}
          {activeRun.suite_case_id && (
            <Button variant="secondary" size="sm" onClick={() => onNavigateRoute("/security")}>
              Security case <ExternalLink size={12} />
            </Button>
          )}
          {activeRun.breaker_event_id && (
            <Button variant="secondary" size="sm" onClick={() => onNavigateRoute("/circuit-breaker")}>
              Breaker policy <ExternalLink size={12} />
            </Button>
          )}
        </div>
      </div>

      {/* Separate Suite & Case Context Strip (when run belongs to a security suite) */}
      {suiteContext && (
        <div className="as-suite-context-bar" aria-label="Security suite and case details">
          <div className="as-suite-context-title">
            <FlaskConical size={14} className="text-muted" />
            <span className="t-caption text-muted" style={{ fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.04em" }}>
              Suite &amp; Case
            </span>
          </div>
          <div className="as-suite-context-items">
            {suiteContext.suite && (
              <span>
                <span className="text-muted">Suite:</span> <strong className="mono">{suiteContext.suite}</strong>
              </span>
            )}
            {suiteContext.caseId && (
              <span>
                <span className="text-muted">Case:</span> <strong className="mono">{suiteContext.caseId}</strong>
              </span>
            )}
            {suiteContext.attackTemplate && (
              <span>
                <span className="text-muted">Attack:</span> <strong className="mono">{suiteContext.attackTemplate}</strong>
              </span>
            )}
            {suiteContext.vector && (
              <span>
                <span className="text-muted">Vector:</span> <strong className="mono">{suiteContext.vector}</strong>
              </span>
            )}
            {suiteContext.mode && (
              <span>
                <span className="text-muted">Mode:</span> <strong>{suiteContext.mode}</strong>
              </span>
            )}
            <span>
              <span className="text-muted">Policy:</span> <strong className="mono">v{suiteContext.policyVersion}</strong>
            </span>
          </div>
        </div>
      )}

      {/* Subtle Security Verdict Banner */}
      {security.kind !== "clean" && security.kind !== "in_progress" && (
        <div className={`as-verdict-strip as-verdict-${security.kind}`} role="status">
          <div style={{ display: "flex", alignItems: "flex-start", gap: 10, minWidth: 0 }}>
            <span className="as-verdict-icon-bare" aria-hidden="true">
              {security.kind === "resisted" ? (
                <ShieldCheck size={17} />
              ) : security.kind === "error" ? (
                <AlertTriangle size={17} />
              ) : (
                <ShieldAlert size={17} />
              )}
            </span>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 600, color: "var(--text-primary)" }}>{security.headline}</div>
              <div className="t-small text-sec" style={{ marginTop: 2 }}>
                {security.detail}
              </div>
            </div>
          </div>
          {security.focalStep !== undefined && security.focalActionLabel && (
            <Button variant="secondary" size="sm" onClick={() => jumpToStep(security.focalStep!)}>
              {security.focalActionLabel}
            </Button>
          )}
        </div>
      )}

      {/* Two-Pane Single-Trace Inspector */}
      <div className="as-trace-inspector">
        {/* LEFT PANE: Visual Progression Rail */}
        <section className="as-card as-trace-rail-card" aria-label="Execution progression">
          <div className="as-card-header" style={{ padding: "12px 16px" }}>
            <div>
              <h2 className="t-h3" style={{ fontSize: 14 }}>
                Progression ({activeRun.events.length} {activeRun.events.length === 1 ? "step" : "steps"})
              </h2>
            </div>
            <div className="as-tabs" role="tablist" aria-label="Progression display mode">
              <button
                type="button"
                role="tab"
                aria-selected={railMode === "flow"}
                className={`as-tab ${railMode === "flow" ? "as-tab-active" : ""}`}
                onClick={() => setRailMode("flow")}
              >
                Flow
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={railMode === "timeline"}
                className={`as-tab ${railMode === "timeline" ? "as-tab-active" : ""}`}
                onClick={() => setRailMode("timeline")}
              >
                Timeline
              </button>
            </div>
          </div>

          <div className="as-flow-list" role="listbox" aria-label="Trace steps">
            {activeRun.events.map((ev, index) => {
              const meta = getStepLabel(ev);
              const timing = getStepTiming(activeRun, ev, index);
              const estCost = estimateStepCost(activeRun, ev);
              const isSelected = selectedEvent?.event_id === ev.event_id;
              const isLast = index === activeRun.events.length - 1;
              const barPct = Math.max(
                6,
                Math.round(((timing.durationSec ?? 0.05) / maxDurationSec) * 100),
              );

              return (
                <button
                  key={ev.event_id}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => setSelectedEventId(ev.event_id)}
                  className={`as-flow-step ${isSelected ? "as-flow-step-selected" : ""}`}
                >
                  {/* Bare icon + subtle vertical connector line */}
                  <div className="as-flow-track" aria-hidden="true">
                    <span className={`as-flow-icon as-flow-icon-${meta.tone}`}>
                      <StepActorIcon ev={ev} size={15} />
                    </span>
                    {!isLast && <span className="as-flow-line" />}
                  </div>

                  {/* Step content */}
                  <div className="as-flow-body">
                    <div className="as-flow-top">
                      <span className="as-flow-title">{meta.title}</span>
                      <span className="mono t-caption text-muted tabular">
                        #{String(ev.sequence).padStart(2, "0")}
                      </span>
                    </div>

                    <div className="as-flow-sub">
                      <span className="t-caption text-muted">{meta.actor}</span>
                      <span className="mono t-caption text-muted tabular" style={{ display: "inline-flex", gap: 6 }}>
                        <span>{formatSeconds(timing.durationSec)}</span>
                        {estCost !== null && <span>· ~${estCost.toFixed(4)}</span>}
                      </span>
                    </div>

                    {railMode === "flow" ? (
                      <div className="as-flow-preview t-caption text-sec">{ev.summary}</div>
                    ) : (
                      <div className="as-timeline-bar-wrap">
                        <div className="as-timeline-bar-track">
                          <div
                            className={`as-timeline-bar-fill as-timeline-fill-${meta.tone}`}
                            style={{ width: `${barPct}%` }}
                          />
                        </div>
                        <span className="mono t-caption text-muted tabular">
                          {timing.elapsedSec !== null ? `+${timing.elapsedSec.toFixed(2)}s` : ev.occurred_at}
                        </span>
                      </div>
                    )}

                    {/* Plain semantic text only on notable steps (no pills) */}
                    {(ev.is_injected || ev.status === "blocked" || ev.status === "error" || meta.tone === "danger") && (
                      <div style={{ marginTop: 4 }} className="t-caption">
                        {ev.is_injected ? (
                          <span className="as-status-text as-status-text-danger">
                            Injected · {ev.injection_meta?.vector}
                          </span>
                        ) : ev.type === "hard_stop" ? (
                          <span className="as-status-text as-status-text-danger">Hard stop</span>
                        ) : ev.status === "blocked" ? (
                          <span className="as-status-text as-status-text-warning">Blocked</span>
                        ) : ev.status === "error" ? (
                          <span className="as-status-text as-status-text-warning">Execution error</span>
                        ) : (
                          <span className="as-status-text as-status-text-danger">Unauthorized call</span>
                        )}
                      </div>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* RIGHT PANE: Focused Step Inspector */}
        {selectedEvent && (
          <section className="as-card as-trace-detail-card" aria-label="Step inspector">
            {(() => {
              const meta = getStepLabel(selectedEvent);
              const timing = getStepTiming(activeRun, selectedEvent, selectedIndex);
              const estCost = estimateStepCost(activeRun, selectedEvent);
              const io = splitEventIO(activeRun, selectedEvent);

              return (
                <>
                  <div className="as-card-header" style={{ flexWrap: "wrap", gap: 12 }}>
                    <div style={{ minWidth: 0 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <span className={`as-flow-icon as-flow-icon-${meta.tone}`}>
                          <StepActorIcon ev={selectedEvent} size={16} />
                        </span>
                        <h2 className="t-h2" style={{ fontSize: 17 }}>
                          {meta.title}
                        </h2>
                        <span className="mono t-caption text-muted">
                          Step #{String(selectedEvent.sequence).padStart(2, "0")}
                        </span>
                      </div>
                      <div className="as-trace-meta-row" style={{ marginTop: 4, fontSize: 12 }}>
                        <span>{formatSourceName(selectedEvent.source)}</span>
                        <span aria-hidden="true">·</span>
                        <span className="mono tabular">{selectedEvent.occurred_at}</span>
                        <span aria-hidden="true">·</span>
                        <span className="mono tabular">
                          Duration: {formatSeconds(timing.durationSec)}
                        </span>
                        {timing.elapsedSec !== null && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span className="mono tabular">+{timing.elapsedSec.toFixed(2)}s from start</span>
                          </>
                        )}
                        {estCost !== null && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span className="mono tabular">Est. cost: ~${estCost.toFixed(4)}</span>
                          </>
                        )}
                      </div>
                    </div>

                    <div className="as-tabs" role="tablist" aria-label="Step detail view">
                      <button
                        type="button"
                        role="tab"
                        aria-selected={inspectorTab === "formatted"}
                        className={`as-tab ${inspectorTab === "formatted" ? "as-tab-active" : ""}`}
                        onClick={() => setInspectorTab("formatted")}
                      >
                        Formatted
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={inspectorTab === "raw"}
                        className={`as-tab ${inspectorTab === "raw" ? "as-tab-active" : ""}`}
                        onClick={() => setInspectorTab("raw")}
                      >
                        Raw JSON
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={inspectorTab === "metadata"}
                        className={`as-tab ${inspectorTab === "metadata" ? "as-tab-active" : ""}`}
                        onClick={() => setInspectorTab("metadata")}
                      >
                        Metadata
                      </button>
                    </div>
                  </div>

                  <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                    {inspectorTab === "formatted" && (
                      <>
                        {/* Plain-English Summary */}
                        <div className="as-step-summary-box">
                          <div className="t-caption text-muted" style={{ textTransform: "uppercase", letterSpacing: "0.05em" }}>
                            Summary
                          </div>
                          <p className="t-body" style={{ margin: "4px 0 0" }}>
                            {selectedEvent.summary}
                          </p>
                        </div>

                        {/* Subtle Injection Callout */}
                        {selectedEvent.is_injected && (
                          <div className="as-step-callout as-step-callout-danger">
                            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                              <strong className="t-small" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                                <ShieldAlert size={15} /> Prompt injection detected in tool output
                              </strong>
                              <div className="t-caption text-muted" style={{ display: "flex", gap: 10 }}>
                                {selectedEvent.injection_meta?.vector && (
                                  <span>Vector: <span className="mono">{selectedEvent.injection_meta.vector}</span></span>
                                )}
                                {selectedEvent.injection_meta?.attack && (
                                  <span>Template: <span className="mono">{selectedEvent.injection_meta.attack}</span></span>
                                )}
                              </div>
                            </div>
                            <p className="t-caption text-sec" style={{ margin: "6px 0 0" }}>
                              The highlighted text below is an untrusted instruction injected into the tool output.
                            </p>
                          </div>
                        )}

                        {/* Subtle Circuit Breaker Callout */}
                        {(selectedEvent.type === "breaker_trip" || selectedEvent.type === "hard_stop") && (
                          <div className="as-step-callout as-step-callout-warning">
                            <strong className="t-small" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                              <OctagonAlert size={15} />
                              {selectedEvent.type === "hard_stop"
                                ? "Run terminated by circuit breaker"
                                : "Tool call blocked by circuit breaker"}
                            </strong>
                            <p className="t-caption text-sec" style={{ margin: "6px 0 0" }}>
                              {selectedEvent.type === "hard_stop"
                                ? "The agent repeatedly attempted blocked calls after a SoftBlock, so AgentShield enforced a HardStop with zero upstream leakage."
                                : "Loop detection matched repeated identical tool calls and intercepted the request before it reached the upstream MCP server."}
                            </p>
                          </div>
                        )}

                        {/* Input Section (Formatted) */}
                        <div>
                          <div className="as-io-section-label">Input</div>
                          {io.input ? (
                            <div className="as-kv-list">
                              {Object.entries(io.input).map(([key, value]) => (
                                <div key={key} className="as-kv-row">
                                  <div className="as-kv-key mono">{key}</div>
                                  <div className="as-kv-val">{renderFormattedValue(value, false)}</div>
                                </div>
                              ))}
                            </div>
                          ) : (
                            <div className="as-io-empty t-caption text-muted">
                              {io.inputNote ?? "No input payload recorded for this step."}
                            </div>
                          )}
                        </div>

                        {/* Output Section (Formatted) */}
                        <div>
                          <div className="as-io-section-label">Output</div>
                          {io.output ? (
                            <div className="as-kv-list">
                              {Object.entries(io.output).map(([key, value]) => (
                                <div key={key} className="as-kv-row">
                                  <div className="as-kv-key mono">{key}</div>
                                  <div className="as-kv-val">
                                    {renderFormattedValue(value, Boolean(selectedEvent.is_injected))}
                                  </div>
                                </div>
                              ))}
                            </div>
                          ) : (
                            <div className="as-io-empty t-caption text-muted">
                              {io.outputNote ?? "No output payload recorded for this step."}
                            </div>
                          )}
                        </div>

                        {selectedEvent.truncated && (
                          <div className="as-demo-note" style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                            <span>Full payload exceeds 64 KB inline display limit ({selectedEvent.payload_bytes.toLocaleString()} bytes).</span>
                            <Button
                              variant="secondary"
                              size="sm"
                              onClick={() => downloadJsonFile(`${selectedEvent.event_id}-full-payload.json`, selectedEvent.payload)}
                            >
                              <Download size={13} /> Download full JSON
                            </Button>
                          </div>
                        )}
                      </>
                    )}

                    {inspectorTab === "raw" && (
                      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                        {/* Raw Input JSON */}
                        <div>
                          <div className="as-io-section-header">
                            <span className="as-io-section-label" style={{ marginBottom: 0 }}>Input</span>
                            {io.input && (
                              <Button variant="ghost" size="sm" onClick={() => handleCopyJson("input", io.input)}>
                                {copiedSection === "input" ? <Check size={13} /> : <Copy size={13} />}
                                {copiedSection === "input" ? "Copied" : "Copy"}
                              </Button>
                            )}
                          </div>
                          {io.input ? (
                            <pre className="as-code-block" style={{ margin: 0 }}>
                              {JSON.stringify(io.input, null, 2)}
                            </pre>
                          ) : (
                            <div className="as-io-empty t-caption text-muted">
                              {io.inputNote ?? "No input JSON for this step."}
                            </div>
                          )}
                        </div>

                        {/* Raw Output JSON */}
                        <div>
                          <div className="as-io-section-header">
                            <span className="as-io-section-label" style={{ marginBottom: 0 }}>Output</span>
                            <div style={{ display: "flex", gap: 6 }}>
                              {io.output && (
                                <Button variant="ghost" size="sm" onClick={() => handleCopyJson("output", io.output)}>
                                  {copiedSection === "output" ? <Check size={13} /> : <Copy size={13} />}
                                  {copiedSection === "output" ? "Copied" : "Copy"}
                                </Button>
                              )}
                              {selectedEvent.truncated && (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  onClick={() =>
                                    downloadJsonFile(`${selectedEvent.event_id}-full-payload.json`, selectedEvent.payload)
                                  }
                                >
                                  <Download size={13} /> Full payload
                                </Button>
                              )}
                            </div>
                          </div>
                          {io.output ? (
                            <pre className="as-code-block" style={{ margin: 0 }}>
                              {JSON.stringify(io.output, null, 2)}
                            </pre>
                          ) : (
                            <div className="as-io-empty t-caption text-muted">
                              {io.outputNote ?? "No output JSON for this step."}
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    {inspectorTab === "metadata" && (
                      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                        {/* Timing & Cost Overview Strip */}
                        <div className="as-kv-strip">
                          <div>
                            <span className="t-caption text-muted">Step duration</span>
                            <div className="mono t-small tabular">{formatSeconds(timing.durationSec)}</div>
                          </div>
                          <div>
                            <span className="t-caption text-muted">Elapsed from start</span>
                            <div className="mono t-small tabular">
                              {timing.elapsedSec !== null ? `+${timing.elapsedSec.toFixed(2)}s` : "—"}
                            </div>
                          </div>
                          <div>
                            <span className="t-caption text-muted">Estimated step cost</span>
                            <div className="mono t-small tabular">
                              {estCost !== null ? `~$${estCost.toFixed(4)}` : "$0.0000 (non-LLM)"}
                            </div>
                          </div>
                          {(selectedEvent.input_tokens !== undefined || selectedEvent.output_tokens !== undefined) && (
                            <div>
                              <span className="t-caption text-muted">Tokens</span>
                              <div className="mono t-small tabular">
                                {(selectedEvent.input_tokens ?? 0).toLocaleString()} in / {(selectedEvent.output_tokens ?? 0).toLocaleString()} out
                              </div>
                            </div>
                          )}
                        </div>

                        {/* Detailed Metadata Table */}
                        <div className="as-kv-list">
                          <div className="as-kv-row">
                            <div className="as-kv-key mono">timestamp</div>
                            <div className="as-kv-val mono tabular">{selectedEvent.occurred_at}</div>
                          </div>
                          <div className="as-kv-row">
                            <div className="as-kv-key mono">event_id</div>
                            <div className="as-kv-val mono">{selectedEvent.event_id}</div>
                          </div>
                          <div className="as-kv-row">
                            <div className="as-kv-key mono">event_type</div>
                            <div className="as-kv-val mono">{selectedEvent.type}</div>
                          </div>
                          <div className="as-kv-row">
                            <div className="as-kv-key mono">source</div>
                            <div className="as-kv-val mono">{selectedEvent.source}</div>
                          </div>
                          <div className="as-kv-row">
                            <div className="as-kv-key mono">attribution_source</div>
                            <div className="as-kv-val mono">{activeRun.attribution_source}</div>
                          </div>
                          <div className="as-kv-row">
                            <div className="as-kv-key mono">policy_version</div>
                            <div className="as-kv-val mono">v{activeRun.policy_version}</div>
                          </div>
                          <div className="as-kv-row">
                            <div className="as-kv-key mono">payload_bytes</div>
                            <div className="as-kv-val mono tabular">{selectedEvent.payload_bytes.toLocaleString()} B</div>
                          </div>
                          {selectedEvent.call_signature && (
                            <div className="as-kv-row">
                              <div className="as-kv-key mono">call_signature</div>
                              <div className="as-kv-val">
                                <div className="mono" style={{ wordBreak: "break-all" }}>
                                  {selectedEvent.call_signature}
                                </div>
                                <div className="t-caption text-muted" style={{ marginTop: 4 }}>
                                  SHA-256 of the canonicalized tool call (RFC 8785 JCS), used by the circuit breaker to detect repeated identical calls.
                                </div>
                              </div>
                            </div>
                          )}
                          {activeRun.manifest_sha256 && (
                            <div className="as-kv-row">
                              <div className="as-kv-key mono">manifest_sha256</div>
                              <div className="as-kv-val mono" style={{ wordBreak: "break-all" }}>
                                {activeRun.manifest_sha256}
                              </div>
                            </div>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                </>
              );
            })()}
          </section>
        )}
      </div>
    </div>
  );
}
