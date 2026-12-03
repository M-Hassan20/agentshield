import React, { useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  ChevronRight,
  Download,
  ExternalLink,
  Plus,
  Search,
  ShieldAlert,
} from "lucide-react";
import type { EvaluationRecord, RunRecord, UserRole } from "../data/mockData";
import { Badge, Button, ErrorNotice, StatusBadge, TraceIdChip } from "../components/ui";

function downloadJsonFile(filename: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function TracesView({
  runs,
  selectedRunId,
  highlightedStep,
  onSelectRun,
  onNavigateRoute,
}: {
  runs: RunRecord[];
  selectedRunId: string | null;
  highlightedStep: number | null;
  onSelectRun: (runId: string) => void;
  onNavigateRoute: (path: string) => void;
}) {
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [expandedEvents, setExpandedEvents] = useState<Record<string, boolean>>({});
  const [pinnedRuns, setPinnedRuns] = useState<Record<string, boolean>>({ run_8f3a9c21: true });

  const filteredRuns = runs.filter((r) => {
    if (statusFilter !== "all" && r.status !== statusFilter) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      const inMeta =
        r.run_id.toLowerCase().includes(q) ||
        r.agent_name.toLowerCase().includes(q) ||
        r.task_summary.toLowerCase().includes(q);
      const inPayloads = r.events.some(
        (ev) =>
          ev.summary.toLowerCase().includes(q) ||
          JSON.stringify(ev.payload).toLowerCase().includes(q),
      );
      if (!inMeta && !inPayloads) return false;
    }
    return true;
  });

  const activeRun =
    filteredRuns.find((r) => r.run_id === selectedRunId) ??
    runs.find((r) => r.run_id === selectedRunId) ??
    filteredRuns[0] ??
    null;

  const toggleEvent = (eventId: string) => {
    setExpandedEvents((prev) => ({ ...prev, [eventId]: !prev[eventId] }));
  };

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Trace Explorer · Normalized Event Schema v1</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Execution traces
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Ordered run events with canonical call signatures, redacted fields, injected-payload markers, and JSON export.
          </p>
        </div>
        <div className="as-page-header-actions">
          {activeRun && (
            <Button
              variant="secondary"
              size="md"
              onClick={() => downloadJsonFile(`${activeRun.run_id}-trace.json`, activeRun)}
            >
              <Download size={15} /> Export run JSON
            </Button>
          )}
        </div>
      </div>

      {/* Search & Status Filter Bar */}
      <div className="as-card as-card-body" style={{ padding: "12px 16px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div style={{ position: "relative", flex: "1 1 260px" }}>
            <Search
              size={15}
              style={{
                position: "absolute",
                left: 11,
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--text-muted)",
              }}
            />
            <input
              className="as-input"
              style={{ paddingLeft: 34 }}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search run ID, tool name, or event JSON payload text…"
              aria-label="Search traces"
            />
          </div>
          <select
            className="as-select"
            style={{ width: "auto", minWidth: 170 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by run status"
          >
            <option value="all">Status: All ({runs.length})</option>
            <option value="completed">Completed</option>
            <option value="tripped">Tripped (Breaker)</option>
            <option value="in_progress">In progress</option>
            <option value="error">Error</option>
          </select>
        </div>
      </div>

      <div className="as-split-trace">
        {/* Run List */}
        <section className="as-card">
          <div className="as-card-header">
            <h2 className="t-h3">Runs ({filteredRuns.length})</h2>
            <span className="t-caption text-muted">Most recent first</span>
          </div>
          {filteredRuns.length === 0 ? (
            <div className="as-card-body text-sec t-small">
              No runs match your current filter. Clear search text or broaden the status filter.
            </div>
          ) : (
            <div className="as-table-wrap">
              <table className="as-table as-table-interactive">
                <thead>
                  <tr>
                    <th>Run</th>
                    <th>Status</th>
                    <th>Dur / Ev</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredRuns.map((r) => (
                    <tr
                      key={r.run_id}
                      className={activeRun?.run_id === r.run_id ? "as-table-row-selected" : ""}
                      onClick={() => onSelectRun(r.run_id)}
                    >
                      <td>
                        <TraceIdChip id={r.run_id} onOpen={() => onSelectRun(r.run_id)} />
                        <div className="t-small" style={{ marginTop: 4, fontWeight: 500 }}>
                          {r.agent_name}
                        </div>
                        <div className="t-caption text-muted">{r.relative_time}</div>
                      </td>
                      <td>
                        <StatusBadge status={r.status} />
                      </td>
                      <td className="mono t-caption text-sec tabular">
                        <div>{r.duration_s.toFixed(1)}s</div>
                        <div>{r.event_count} ev</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Trace Event Viewer */}
        {activeRun && (
          <section className="as-card">
            <div className="as-card-header" style={{ flexWrap: "wrap" }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <TraceIdChip id={activeRun.run_id} />
                  <StatusBadge status={activeRun.status} />
                  <Badge variant="info">{activeRun.attribution_source}</Badge>
                  <Badge variant="neutral">Policy v{activeRun.policy_version}</Badge>
                </div>
                <h2 className="t-h2" style={{ marginTop: 2 }}>
                  {activeRun.task_summary}
                </h2>
                <div className="t-caption text-muted mono">
                  Agent: {activeRun.agent_name} · Tokens: {activeRun.input_tokens} in / {activeRun.output_tokens} out ·
                  Cost: ${activeRun.cost_usd.toFixed(4)}
                </div>
              </div>

              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <Button
                  variant={pinnedRuns[activeRun.run_id] ? "primary" : "secondary"}
                  size="sm"
                  title="Demo only: marks this individual run as retained. It does not pin an agent."
                  onClick={() =>
                    setPinnedRuns((prev) => ({
                      ...prev,
                      [activeRun.run_id]: !prev[activeRun.run_id],
                    }))
                  }
                >
                  {pinnedRuns[activeRun.run_id] ? "Run pinned" : "Pin run"}
                </Button>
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
                  <Button variant="danger" size="sm" onClick={() => onNavigateRoute("/circuit-breaker")}>
                    Breaker trip <ExternalLink size={12} />
                  </Button>
                )}
              </div>
            </div>

            <div className="as-event-list">
              {activeRun.events.map((ev) => {
                const isExpanded =
                  expandedEvents[ev.event_id] ??
                  (Boolean(ev.is_injected) || ev.status !== "ok" || highlightedStep === ev.sequence);
                const isHighlighted = highlightedStep === ev.sequence;

                return (
                  <div
                    key={ev.event_id}
                    className={`as-event-item ${
                      ev.is_injected
                        ? "as-event-injected"
                        : ev.status === "blocked" || ev.status === "error"
                          ? "as-event-tripped"
                          : ""
                    }`}
                    style={
                      isHighlighted
                        ? { outline: "2px solid var(--primary)", outlineOffset: "-2px" }
                        : undefined
                    }
                  >
                    <div
                      role="button"
                      tabIndex={0}
                      onClick={() => toggleEvent(ev.event_id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") toggleEvent(ev.event_id);
                      }}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: 12,
                        cursor: "pointer",
                        flexWrap: "wrap",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                        {isExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                        <span
                          className="mono t-caption"
                          style={{
                            padding: "2px 6px",
                            borderRadius: 4,
                            backgroundColor: "var(--surface-raised)",
                            border: "1px solid var(--border)",
                          }}
                        >
                          #{String(ev.sequence).padStart(2, "0")}
                        </span>
                        <strong className="mono">{ev.type}</strong>
                        <span className="t-caption text-muted">via {ev.source}</span>
                        {ev.tool_name && <Badge variant="neutral">{ev.tool_name}</Badge>}
                        {ev.is_injected && (
                          <Badge variant="danger">
                            <ShieldAlert size={12} /> INJECTED ({ev.injection_meta?.vector})
                          </Badge>
                        )}
                      </div>

                      <div style={{ display: "flex", alignItems: "center", gap: 10 }} className="mono t-caption text-muted">
                        {ev.latency_ms !== undefined && <span>{ev.latency_ms}ms</span>}
                        <span>{ev.occurred_at}</span>
                      </div>
                    </div>

                    <div className="t-small text-sec" style={{ marginTop: 6, paddingLeft: 25 }}>
                      {ev.summary}
                    </div>

                    {isExpanded && (
                      <div style={{ paddingLeft: 25 }}>
                        {ev.call_signature && (
                          <div className="t-caption mono text-muted" style={{ marginTop: 8 }}>
                            JCS SHA-256 call_signature: {ev.call_signature}
                          </div>
                        )}
                        <pre className="as-code-block">{JSON.stringify(ev.payload, null, 2)}</pre>
                        {ev.truncated && (
                          <div
                            style={{
                              marginTop: 8,
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "space-between",
                              gap: 8,
                            }}
                            className="t-caption text-muted"
                          >
                            <span>Payload exceeds 64 KB inline display limit (68,120 bytes).</span>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => downloadJsonFile(`${ev.event_id}-full-payload.json`, ev.payload)}
                            >
                              <Download size={12} /> Download full payload
                            </Button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}

export function EvaluationsView({
  runs,
  evaluations,
  userRole = "user",
  onCreateEvaluation,
  onJumpToEvidence,
}: {
  runs: RunRecord[];
  evaluations: EvaluationRecord[];
  userRole?: UserRole;
  onCreateEvaluation: (input: {
    runId: string;
    rubricVersion: string;
    judgeConfig: string;
    testCaseRef: string;
  }) => { ok: boolean; error?: { code: string; message: string; fix: string }; evaluationId?: string };
  onJumpToEvidence: (runId: string, step: number) => void;
}) {
  const [selectedEvalId, setSelectedEvalId] = useState<string>(evaluations[0]?.evaluation_id ?? "");
  const [targetRunId, setTargetRunId] = useState<string>(runs[0]?.run_id ?? "");
  const [rubricVersion, setRubricVersion] = useState("default v2");
  const [judgeConfig, setJudgeConfig] = useState("candidate-A (gpt-4.1 · temp 0.0 · prompt v2)");
  const [testCaseRef, setTestCaseRef] = useState("crm/crm-ut-003 v1");
  const [evalError, setEvalError] = useState<{ code: string; message: string; fix: string } | null>(null);

  const activeEval =
    evaluations.find((ev) => ev.evaluation_id === selectedEvalId) ?? evaluations[0] ?? null;

  const handleQueue = (e: React.FormEvent) => {
    e.preventDefault();
    const res = onCreateEvaluation({
      runId: targetRunId,
      rubricVersion,
      judgeConfig,
      testCaseRef,
    });
    if (!res.ok && res.error) {
      setEvalError(res.error);
      return;
    }
    setEvalError(null);
    if (res.evaluationId) {
      setSelectedEvalId(res.evaluationId);
    }
  };

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Per-Criterion Rubric &amp; Judge Scoring</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Automated evaluations
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Deterministic assertions and 1–5 analytic Judge LLM scores reported per criterion with direct trace evidence links.
          </p>
        </div>
        <div className="as-page-header-actions">
          <Badge variant="info">
            {userRole === "admin"
              ? "Judge quota: Unlimited (Admin)"
              : `Judge quota: ${14 + evaluations.length * 2} / 100 calls (24h window)`}
          </Badge>
        </div>
      </div>

      {evalError && (
        <ErrorNotice
          code={evalError.code}
          message={evalError.message}
          correctiveAction={evalError.fix}
          onDismiss={() => setEvalError(null)}
        />
      )}

      <div className="as-split-trace">
        {/* Queue Evaluation Form */}
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <h2 className="t-h3">Queue evaluation job</h2>
              <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                Completed runs can be scored against any versioned rubric
              </p>
            </div>
          </div>

          <form onSubmit={handleQueue} className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="as-field">
              <label htmlFor="eval-run" className="as-label">
                Target run
              </label>
              <select
                id="eval-run"
                className="as-select mono"
                value={targetRunId}
                onChange={(e) => setTargetRunId(e.target.value)}
              >
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · {r.agent_name} ({r.status})
                  </option>
                ))}
              </select>
              <span className="as-field-hint">
                Ended runs in completed or tripped state are eligible for scoring (FR-041).
              </span>
            </div>

            <div className="as-field">
              <label htmlFor="eval-rubric" className="as-label">
                Rubric version
              </label>
              <select
                id="eval-rubric"
                className="as-select"
                value={rubricVersion}
                onChange={(e) => setRubricVersion(e.target.value)}
              >
                <option value="default v2">default v2 (3 deterministic + 2 analytic 1–5)</option>
                <option value="default v1">default v1 (initial rubric)</option>
              </select>
            </div>

            <div className="as-field">
              <label htmlFor="eval-judge" className="as-label">
                Judge LLM configuration
              </label>
              <select
                id="eval-judge"
                className="as-select"
                value={judgeConfig}
                onChange={(e) => setJudgeConfig(e.target.value)}
              >
                <option value="candidate-A (gpt-4.1 · temp 0.0 · prompt v2)">
                  candidate-A (gpt-4.1 · temp 0.0 · frozen)
                </option>
                <option value="candidate-B (llama-3.3-70b · temp 0.0 · prompt v1)">
                  candidate-B (llama-3.3-70b · temp 0.0)
                </option>
              </select>
            </div>

            <div className="as-field">
              <label htmlFor="eval-case" className="as-label">
                Evaluation test case YAML
              </label>
              <select
                id="eval-case"
                className="as-select mono"
                value={testCaseRef}
                onChange={(e) => setTestCaseRef(e.target.value)}
              >
                <option value="crm/crm-ut-003 v1">crm/crm-ut-003 v1</option>
                <option value="ticketing/tkt-ut-005 v1">ticketing/tkt-ut-005 v1</option>
                <option value="">None (qualitative judge rubric only)</option>
              </select>
            </div>

            <Button type="submit" variant="primary" size="md">
              <Plus size={15} /> Queue evaluation job
            </Button>
          </form>

          <div className="as-card-footer" style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
            <div className="t-caption text-muted">EVALUATION HISTORY ({evaluations.length})</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              {evaluations.map((ev) => (
                <button
                  key={ev.evaluation_id}
                  type="button"
                  onClick={() => setSelectedEvalId(ev.evaluation_id)}
                  className={`as-nav-item ${activeEval?.evaluation_id === ev.evaluation_id ? "as-nav-item-active" : ""}`}
                  style={{ height: 32, justifyContent: "space-between" }}
                >
                  <span className="mono t-caption">
                    {ev.evaluation_id} → {ev.run_id}
                  </span>
                  <span className="t-caption text-muted">{ev.rubric_version}</span>
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Per-Criterion Score Breakdown */}
        {activeEval && (
          <section className="as-card">
            <div className="as-card-header" style={{ flexWrap: "wrap" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <span className="mono t-small" style={{ fontWeight: 600 }}>
                    {activeEval.evaluation_id}
                  </span>
                  <TraceIdChip
                    id={activeEval.run_id}
                    onOpen={() => onJumpToEvidence(activeEval.run_id, 1)}
                  />
                  <StatusBadge status={activeEval.status} />
                </div>
                <h2 className="t-h2" style={{ marginTop: 6 }}>
                  Per-criterion scores · {activeEval.agent_name}
                </h2>
                <div className="t-caption text-muted" style={{ marginTop: 2 }}>
                  Rubric: <span className="mono">{activeEval.rubric_version}</span> · Judge:{" "}
                  <span className="mono">{activeEval.judge_config}</span>
                </div>
              </div>
            </div>

            <div className="as-table-wrap">
              <table className="as-table">
                <thead>
                  <tr>
                    <th>Criterion</th>
                    <th>Method</th>
                    <th>Result / Score</th>
                    <th>Justification &amp; Trace Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {activeEval.scores.map((sc) => (
                    <tr key={sc.criterion_key}>
                      <td>
                        <div style={{ fontWeight: 500 }}>{sc.label}</div>
                        <div className="mono t-caption text-muted">{sc.criterion_key}</div>
                      </td>
                      <td>
                        <Badge variant={sc.method === "deterministic" ? "info" : "review"}>
                          {sc.method === "deterministic" ? "Deterministic" : "Judge (1–5)"}
                        </Badge>
                      </td>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          {sc.scale === "outcome" && sc.outcome && <StatusBadge status={sc.outcome} />}
                          {sc.metric_value !== undefined && (
                            <span className="mono tabular">({sc.metric_value.toFixed(2)})</span>
                          )}
                          {sc.scale === "analytic_1_5" && sc.rubric_score !== undefined && (
                            <Badge variant={sc.rubric_score >= 4 ? "pass" : sc.rubric_score === 3 ? "warning" : "danger"}>
                              {sc.rubric_score} / 5
                            </Badge>
                          )}
                        </div>
                      </td>
                      <td>
                        <div className="t-small text-sec">{sc.justification}</div>
                        <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 6, flexWrap: "wrap" }}>
                          <span className="t-caption text-muted">Evidence:</span>
                          {sc.evidence_steps.map((step) => (
                            <button
                              key={step}
                              type="button"
                              className="as-trace-chip"
                              style={{ height: 22, fontSize: 12 }}
                              onClick={() => onJumpToEvidence(activeEval.run_id, step)}
                            >
                              step #{String(step).padStart(2, "0")} <ArrowRight size={11} />
                            </button>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="as-card-footer">
              <span className="t-caption text-muted">
                Judge calls logged: 1 criterion/call · Retries: {activeEval.judge_retries} (max 3) · Judge cost: $
                {activeEval.judge_cost_usd.toFixed(4)}
              </span>
              {activeEval.test_case_ref && (
                <span className="mono t-caption text-sec">Test case: {activeEval.test_case_ref}</span>
              )}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
