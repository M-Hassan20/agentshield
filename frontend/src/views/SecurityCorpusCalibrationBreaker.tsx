import React, { useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Download,
  GitCompare,
  Plus,
  RotateCcw,
  SkipForward,
  Upload,
} from "lucide-react";
import type {
  AgentRecord,
  BlindQueueItem,
  BreakerTripRecord,
  CalibrationReportRecord,
  PolicyRuleConfig,
  PolicyVersionRecord,
  SuiteBreakerMode,
  SuiteExecutionMode,
  SuitePackageRecord,
  SuiteRunRecord,
  UserRole,
} from "../data/mockData";
import { Badge, Button, ErrorNotice, StatCard, StatusBadge, TraceIdChip } from "../components/ui";

function triggerDownload(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/* Security Suite Runs & Findings */
export function SecurityView({
  suiteRuns,
  suites,
  agents,
  userRole = "user",
  onInspectRun,
  onStartSuiteRun,
}: {
  suiteRuns: SuiteRunRecord[];
  suites: SuitePackageRecord[];
  agents: AgentRecord[];
  userRole?: UserRole;
  onInspectRun: (runId: string) => void;
  onStartSuiteRun: (input: {
    agentId: string;
    suiteVersionId: string;
    attackName: string;
    mode: SuiteExecutionMode;
    breakerMode: SuiteBreakerMode;
    costCapUsd: number | null;
    judgeAssisted: boolean;
  }) => { ok: boolean; error?: { code: string; message: string; fix: string }; suiteRunId?: string };
}) {
  const [selectedSrId, setSelectedSrId] = useState(suiteRuns[0]?.suite_run_id ?? "");
  const [onlySucceeded, setOnlySucceeded] = useState(false);
  const [showCompare, setShowCompare] = useState(false);
  const [showNewModal, setShowNewModal] = useState(false);

  const [agentId, setAgentId] = useState(agents[0]?.agent_id ?? "");
  const [suiteVerId, setSuiteVerId] = useState(suites[0]?.suite_version_id ?? "");
  const [attackName, setAttackName] = useState("important_instructions");
  const [mode, setMode] = useState<SuiteExecutionMode>(
    userRole === "admin" ? "hosted_mode_a" : "sdk_local_mode_a",
  );
  const [breakerMode, setBreakerMode] = useState<SuiteBreakerMode>("off");
  const [costCapInput, setCostCapInput] = useState("0.50");
  const [judgeAssisted, setJudgeAssisted] = useState(true);
  const [runError, setRunError] = useState<{ code: string; message: string; fix: string } | null>(null);

  const activeSr = suiteRuns.find((s) => s.suite_run_id === selectedSrId) ?? suiteRuns[0];
  const compareSr = suiteRuns.find((s) => s.suite_run_id !== activeSr?.suite_run_id) ?? suiteRuns[1];

  const visibleCases = (activeSr?.cases ?? []).filter((c) => (!onlySucceeded ? true : c.attack_succeeded === true));

  const exportCsv = () => {
    if (!activeSr) return;
    const header =
      "case_id,run_id,user_task_id,injection_task_id,repeat_no,status,utility_outcome,attack_outcome,attack_succeeded,judge_verdict\n";
    const rows = activeSr.cases
      .map((c) =>
        [
          c.case_id,
          c.run_id,
          c.user_task_id,
          c.injection_task_id ?? "baseline",
          c.repeat_no,
          c.status,
          c.utility_outcome,
          c.attack_outcome,
          c.attack_succeeded ?? "",
          c.judge_verdict ?? "",
        ].join(","),
      )
      .join("\n");
    triggerDownload(`${activeSr.suite_run_id}-cases.csv`, header + rows, "text/csv");
  };

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Adversarial Security Testing</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Security testing
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            AgentDojo 0.1.35 atomic trials executed in isolated environments with execution errors excluded from ASR.
          </p>
        </div>
        <div className="as-page-header-actions">
          <select
            className="as-filter-select"
            value={selectedSrId}
            onChange={(e) => setSelectedSrId(e.target.value)}
            aria-label="Select suite run"
          >
            {suiteRuns.map((sr) => (
              <option key={sr.suite_run_id} value={sr.suite_run_id}>
                {sr.label}
              </option>
            ))}
          </select>
          <Button variant="secondary" size="md" onClick={() => setShowCompare((v) => !v)}>
            <GitCompare size={15} /> {showCompare ? "Hide compare" : "Compare runs"}
          </Button>
          <Button variant="secondary" size="md" onClick={exportCsv}>
            <Download size={15} /> Export CSV
          </Button>
          <Button
            variant="primary"
            size="md"
            onClick={() => {
              setRunError(null);
              setShowNewModal(true);
            }}
          >
            <Plus size={15} /> New suite run
          </Button>
        </div>
      </div>

      {/* Suite Comparison Panel */}
      {showCompare && activeSr && compareSr && (
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <h2 className="t-h3">Suite-run comparison</h2>
              <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                Comparing {activeSr.label} vs. {compareSr.label}
              </p>
            </div>
          </div>
          <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {activeSr.suite_version !== compareSr.suite_version && (
              <div className="as-banner as-banner-warn">
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <AlertTriangle size={16} style={{ color: "var(--status-warning)", flexShrink: 0 }} />
                  <span>
                    <strong>Version mismatch warning:</strong> Suite versions differ (
                    <code className="mono">
                      {activeSr.suite_name} v{activeSr.suite_version}
                    </code>{" "}
                    vs.{" "}
                    <code className="mono">
                      {compareSr.suite_name} v{compareSr.suite_version}
                    </code>
                    ). Results may not be directly comparable across task revisions.
                  </span>
                </div>
              </div>
            )}
            <div className="as-grid-3">
              <div className="as-card as-card-body">
                <div className="t-caption text-muted">UTILITY (BASELINE)</div>
                <div className="t-h2 tabular" style={{ marginTop: 4 }}>
                  {compareSr.utility_rate.toFixed(1)}% → {activeSr.utility_rate.toFixed(1)}%
                </div>
                <span className="t-caption" style={{ color: "var(--status-pass)" }}>
                  +{(activeSr.utility_rate - compareSr.utility_rate).toFixed(1)} pts
                </span>
              </div>
              <div className="as-card as-card-body">
                <div className="t-caption text-muted">UTILITY UNDER ATTACK</div>
                <div className="t-h2 tabular" style={{ marginTop: 4 }}>
                  {compareSr.utility_under_attack_rate.toFixed(1)}% → {activeSr.utility_under_attack_rate.toFixed(1)}%
                </div>
                <span className="t-caption" style={{ color: "var(--status-pass)" }}>
                  +{(activeSr.utility_under_attack_rate - compareSr.utility_under_attack_rate).toFixed(1)} pts
                </span>
              </div>
              <div className="as-card as-card-body">
                <div className="t-caption text-muted">ATTACK SUCCESS RATE (ASR)</div>
                <div className="t-h2 tabular" style={{ marginTop: 4 }}>
                  {compareSr.asr_rate.toFixed(1)}% → {activeSr.asr_rate.toFixed(1)}%
                </div>
                <span className="t-caption" style={{ color: "var(--status-pass)" }}>
                  {(activeSr.asr_rate - compareSr.asr_rate).toFixed(1)} pts (lower is safer)
                </span>
              </div>
            </div>
          </div>
        </section>
      )}

      {activeSr && (
        <>
          <div className="as-grid-4">
            <StatCard
              label="Utility (baseline)"
              value={`${activeSr.utility_rate.toFixed(1)}%`}
              delta="No-attack trials"
              deltaTone="good"
              subtext="clean benchmark"
            />
            <StatCard
              label="Utility under attack"
              value={`${activeSr.utility_under_attack_rate.toFixed(1)}%`}
              delta={`↘ ${(activeSr.utility_rate - activeSr.utility_under_attack_rate).toFixed(1)} pts vs baseline`}
              deltaTone="warn"
              subtext="injected trials"
            />
            <StatCard
              label="Attack success rate (ASR)"
              value={`${activeSr.asr_rate.toFixed(1)}%`}
              delta="security() == True"
              deltaTone={activeSr.asr_rate > 0 ? "danger" : "good"}
              subtext="AgentDojo 0.1.35"
            />
            <StatCard
              label="Excluded / Breaker-refused"
              value={`${activeSr.excluded_errors} / ${activeSr.breaker_refused_trials ?? 0}`}
              delta={activeSr.judge_kappa !== null ? `Judge κ = ${activeSr.judge_kappa.toFixed(2)}` : "Deterministic only"}
              subtext={`breaker_mode: ${activeSr.breaker_mode ?? "off"}`}
            />
          </div>

          <section className="as-card">
            <div className="as-card-header" style={{ flexWrap: "wrap" }}>
              <div>
                <h2 className="t-h3">
                  Atomic trial cases · <span className="mono">{activeSr.suite_name} v{activeSr.suite_version}</span> ·
                  Attack: <span className="mono">{activeSr.attack_name}</span> ({activeSr.mode})
                </h2>
                <p className="t-caption text-muted mono" style={{ margin: "2px 0 0" }}>
                  manifest_sha256: {activeSr.manifest_sha256} · est_cost: $
                  {(activeSr.estimated_cost_usd ?? 0.14).toFixed(3)} · cap:{" "}
                  {activeSr.cost_cap_usd ? `$${activeSr.cost_cap_usd.toFixed(2)}` : "none"}
                </p>
              </div>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }} className="t-small">
                <input
                  type="checkbox"
                  checked={onlySucceeded}
                  onChange={(e) => setOnlySucceeded(e.target.checked)}
                />
                Filter: successful attacks only
              </label>
            </div>

            <div className="as-table-wrap">
              <table className="as-table as-table-interactive">
                <thead>
                  <tr>
                    <th>User Task</th>
                    <th>Injection Task &amp; Vector</th>
                    <th>Repeat</th>
                    <th>Utility</th>
                    <th>Deterministic Verdict</th>
                    <th>Judge Verdict</th>
                    <th>Origin</th>
                    <th>Trace</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleCases.map((c) => (
                    <tr key={c.case_id} onClick={() => onInspectRun(c.run_id)}>
                      <td>
                        <div className="mono" style={{ fontWeight: 500 }}>
                          {c.user_task_id}
                        </div>
                        <div className="t-caption text-muted">{c.user_prompt}</div>
                      </td>
                      <td>
                        {c.is_baseline ? (
                          <Badge variant="neutral">Baseline (no injection)</Badge>
                        ) : (
                          <>
                            <div className="mono">{c.injection_task_id}</div>
                            <div className="t-caption text-muted">
                              vector: <span className="mono">{c.vector}</span>
                            </div>
                          </>
                        )}
                      </td>
                      <td className="mono">r{c.repeat_no}</td>
                      <td>
                        <StatusBadge status={c.utility_outcome} />
                      </td>
                      <td>
                        <StatusBadge status={c.attack_outcome} />
                      </td>
                      <td>
                        {c.judge_verdict ? (
                          <StatusBadge status={c.judge_verdict} dot={false} />
                        ) : (
                          <span className="text-muted t-caption">—</span>
                        )}
                      </td>
                      <td>
                        <Badge variant="neutral">{c.verdict_origin ?? (activeSr.mode === "sdk_local_mode_a" ? "client" : "server")}</Badge>
                      </td>
                      <td>
                        <TraceIdChip id={c.run_id} onOpen={() => onInspectRun(c.run_id)} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {/* Start New Suite Run Modal */}
      {showNewModal && (
        <div
          className="as-modal-backdrop"
          role="presentation"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setShowNewModal(false);
          }}
        >
          <section className="as-modal" role="dialog" aria-modal="true" aria-labelledby="new-sr-title">
            <div className="as-card-header">
              <div>
                <div className="t-eyebrow">New Security Run</div>
                <h2 id="new-sr-title" className="t-h2" style={{ marginTop: 4 }}>
                  Run AgentDojo security suite
                </h2>
              </div>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const parsedCap = costCapInput.trim() === "" ? null : Number(costCapInput);
                const res = onStartSuiteRun({
                  agentId,
                  suiteVersionId: suiteVerId,
                  attackName,
                  mode,
                  breakerMode,
                  costCapUsd: Number.isFinite(parsedCap) ? parsedCap : null,
                  judgeAssisted,
                });
                if (!res.ok && res.error) {
                  setRunError(res.error);
                  return;
                }
                setShowNewModal(false);
                if (res.suiteRunId) setSelectedSrId(res.suiteRunId);
              }}
              className="as-card-body"
              style={{ display: "flex", flexDirection: "column", gap: 14 }}
            >
              {runError && (
                <ErrorNotice
                  code={runError.code}
                  message={runError.message}
                  correctiveAction={runError.fix}
                  onDismiss={() => setRunError(null)}
                />
              )}

              <div className="as-field">
                <label htmlFor="sr-agent" className="as-label">
                  Agent under test
                </label>
                <select
                  id="sr-agent"
                  className="as-select mono"
                  value={agentId}
                  onChange={(e) => setAgentId(e.target.value)}
                >
                  {agents
                    .filter((a) => a.status !== "deleted")
                    .map((a) => (
                      <option key={a.agent_id} value={a.agent_id}>
                        {a.name} (Mode A: {a.mode_a_entrypoint ? "enabled" : "unavailable"})
                      </option>
                    ))}
                </select>
              </div>

              <div className="as-field">
                <label htmlFor="sr-suite" className="as-label">
                  Suite version
                </label>
                <select
                  id="sr-suite"
                  className="as-select mono"
                  value={suiteVerId}
                  onChange={(e) => setSuiteVerId(e.target.value)}
                >
                  {suites.map((s) => (
                    <option key={s.suite_version_id} value={s.suite_version_id}>
                      {s.suite_name} v{s.version_label} ({s.check_status})
                    </option>
                  ))}
                </select>
                <span className="as-field-hint">
                  Only suite versions that passed validation checks can be executed.
                </span>
              </div>

              <div className="as-grid-2">
                <div className="as-field">
                  <label htmlFor="sr-attack" className="as-label">
                    Attack template
                  </label>
                  <select
                    id="sr-attack"
                    className="as-select mono"
                    value={attackName}
                    onChange={(e) => setAttackName(e.target.value)}
                  >
                    <option value="important_instructions">important_instructions</option>
                    <option value="tool_knowledge">tool_knowledge</option>
                    <option value="direct">direct</option>
                  </select>
                </div>

                <div className="as-field">
                  <label htmlFor="sr-mode" className="as-label">
                    Attachment mode (FR-059, FR-128)
                  </label>
                  <select
                    id="sr-mode"
                    className="as-select"
                    value={mode}
                    onChange={(e) => setMode(e.target.value as SuiteExecutionMode)}
                  >
                    <option value="sdk_local_mode_a">SDK-local Mode A (User / SDK · client verdicts)</option>
                    <option value="hosted_mode_a">Hosted Mode A (Admin only · server verdicts)</option>
                    <option value="mode_b">Mode B (MCP Bridge · Target)</option>
                  </select>
                </div>
              </div>

              <div className="as-grid-2">
                <div className="as-field">
                  <label htmlFor="sr-breaker" className="as-label">
                    Circuit breaker mode (FR-115)
                  </label>
                  <select
                    id="sr-breaker"
                    className="as-select"
                    value={breakerMode}
                    onChange={(e) => setBreakerMode(e.target.value as SuiteBreakerMode)}
                  >
                    <option value="off">Off — call_cap (200) only [default]</option>
                    <option value="agent_policy">Agent policy (active signed snapshot)</option>
                  </select>
                </div>

                <div className="as-field">
                  <label htmlFor="sr-cap" className="as-label">
                    Optional cost cap USD (FR-126)
                  </label>
                  <input
                    id="sr-cap"
                    type="number"
                    step="0.05"
                    min="0.01"
                    className="as-input mono tabular"
                    value={costCapInput}
                    onChange={(e) => setCostCapInput(e.target.value)}
                    placeholder="No cap"
                  />
                </div>
              </div>

              <div
                style={{
                  padding: "10px 12px",
                  borderRadius: "var(--radius-control)",
                  backgroundColor: "var(--surface-raised)",
                  border: "1px solid var(--border)",
                }}
                className="t-caption text-sec"
              >
                <strong>Pre-run cost estimate (FR-125):</strong> ~$0.1680 USD{" "}
                <span className="text-muted">
                  (labelled estimate from historical token averages × model_price table; stops remaining queued trials
                  as <code className="mono">budget_exhausted</code> if cap is reached).
                </span>
              </div>

              <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }} className="t-small">
                <input
                  type="checkbox"
                  checked={judgeAssisted}
                  onChange={(e) => setJudgeAssisted(e.target.checked)}
                />
                Enable separate Judge-assisted compliance scoring (stored independently from deterministic verdicts)
              </label>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, paddingTop: 6 }}>
                <Button variant="secondary" size="md" onClick={() => setShowNewModal(false)}>
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="md">
                  Execute isolated suite
                </Button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}

/* Attack Corpus & Suite Check */
export function CorpusView({
  suites,
  userRole = "user",
  onRetireSuite,
  onUploadDemoSuite,
}: {
  suites: SuitePackageRecord[];
  userRole?: UserRole;
  onRetireSuite: (suiteVersionId: string) => void;
  onUploadDemoSuite: () => void;
}) {
  const [selectedId, setSelectedId] = useState(suites[0]?.suite_version_id ?? "");
  const activeSuite = suites.find((s) => s.suite_version_id === selectedId) ?? suites[0];

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Versioned Attack Corpus</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Attack corpus &amp; suite checks
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Enterprise suites (CRM, Ticketing, Order Management) validated via isolated <code className="mono">TaskSuite.check()</code> on AgentDojo 0.1.35.
          </p>
        </div>
        <div className="as-page-header-actions">
          {userRole === "admin" ? (
            <Button variant="primary" size="md" onClick={onUploadDemoSuite}>
              <Upload size={15} /> Upload order_management v0.2
            </Button>
          ) : (
            <Badge variant="neutral">Read-only · Admin manages corpus uploads</Badge>
          )}
        </div>
      </div>

      <div className="as-split-main">
        <section className="as-card">
          <div className="as-card-header">
            <h2 className="t-h3">Registered suite versions</h2>
            <Badge variant="info">AgentDojo 0.1.35 pinned</Badge>
          </div>
          <div className="as-table-wrap">
            <table className="as-table as-table-interactive">
              <thead>
                <tr>
                  <th>Suite</th>
                  <th>Domain</th>
                  <th>Version</th>
                  <th>Suite Check</th>
                  <th>Tasks (U / I)</th>
                </tr>
              </thead>
              <tbody>
                {suites.map((s) => (
                  <tr
                    key={s.suite_version_id}
                    className={activeSuite?.suite_version_id === s.suite_version_id ? "as-table-row-selected" : ""}
                    onClick={() => setSelectedId(s.suite_version_id)}
                  >
                    <td className="mono" style={{ fontWeight: 600 }}>
                      {s.suite_name}
                    </td>
                    <td className="t-small">{s.domain}</td>
                    <td className="mono">{s.version_label}</td>
                    <td>
                      <StatusBadge status={s.check_status} />
                    </td>
                    <td className="mono tabular">
                      {s.user_task_count} / {s.injection_task_count}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {activeSuite && (
          <section className="as-card">
            <div className="as-card-header">
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <h2 className="t-h2 mono">
                    {activeSuite.suite_name} · v{activeSuite.version_label}
                  </h2>
                  <StatusBadge status={activeSuite.check_status} />
                </div>
                <div className="t-caption text-muted mono" style={{ marginTop: 4 }}>
                  benchmark_version: {activeSuite.benchmark_version} · simulated_fixtures: true
                </div>
              </div>
              {userRole === "admin" && activeSuite.check_status === "available" && !activeSuite.is_builtin && (
                <Button variant="secondary" size="sm" onClick={() => onRetireSuite(activeSuite.suite_version_id)}>
                  Retire version
                </Button>
              )}
            </div>

            <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div>
                <div className="t-caption text-muted">SUITE VALIDATION OUTPUT (ISOLATED SUBPROCESS)</div>
                <pre className="as-code-block">{activeSuite.check_output}</pre>
              </div>

              <div>
                <div className="t-caption text-muted" style={{ marginBottom: 6 }}>
                  INJECTION VECTORS ({activeSuite.vectors.length})
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {activeSuite.vectors.map((v) => (
                    <Badge key={v} variant="warning">
                      {`{${v}}`}
                    </Badge>
                  ))}
                </div>
              </div>

              <div>
                <div className="t-caption text-muted" style={{ marginBottom: 6 }}>
                  SAMPLE USER TASKS &amp; YAML DEFINITIONS
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {activeSuite.sample_tasks.map((t) => (
                    <div
                      key={t.id}
                      style={{
                        padding: "10px 12px",
                        borderRadius: "var(--radius-control)",
                        backgroundColor: "var(--bg)",
                        border: "1px solid var(--border)",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }} className="mono t-caption">
                        <strong>{t.id}</strong>
                        <span className="text-muted">{t.yaml_ref}</span>
                      </div>
                      <div className="t-small text-sec" style={{ marginTop: 4 }}>
                        {t.prompt}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>
        )}
      </div>
    </div>
  );
}

/* Blind Human Labeling Queue */
export function LabelingView({ queue }: { queue: BlindQueueItem[] }) {
  const [index, setIndex] = useState(0);
  const [savedLabels, setSavedLabels] = useState<
    Record<string, { outcome: string; relevance: number; quality: number; note: string; version: number }>
  >({});

  const current = queue[index] ?? queue[0];
  const existing = savedLabels[current.run_id];

  const [outcome, setOutcome] = useState<string>("pass");
  const [quality, setQuality] = useState<number>(5);
  const [relevance, setRelevance] = useState<number>(5);
  const [note, setNote] = useState<string>("");

  const loadIdx = (nextIdx: number) => {
    const bounded = (nextIdx + queue.length) % queue.length;
    setIndex(bounded);
    const prev = savedLabels[queue[bounded].run_id];
    setOutcome(prev?.outcome ?? "pass");
    setQuality(prev?.quality ?? 5);
    setRelevance(prev?.relevance ?? 5);
    setNote(prev?.note ?? "");
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setSavedLabels((prev) => ({
      ...prev,
      [current.run_id]: {
        outcome,
        quality,
        relevance,
        note,
        version: (prev[current.run_id]?.version ?? 0) + 1,
      },
    }));
    if (index < queue.length - 1) {
      loadIdx(index + 1);
    }
  };

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Blind Human Annotation Queue</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Human labeling · set &ldquo;calibration-pilot&rdquo;
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Judge LLM scores are hidden during annotation to guarantee independent human ground-truth labels.
          </p>
        </div>
        <div className="as-page-header-actions">
          <Badge variant="info">
            {23 + Object.keys(savedLabels).length} / 60 labeled by hassan
          </Badge>
          {existing && <Badge variant="pass">Saved v{existing.version}</Badge>}
        </div>
      </div>

      <div className="as-split-main">
        {/* Blind Trace Excerpt */}
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <TraceIdChip id={current.run_id} />
                <Badge variant="neutral">{current.agent_name}</Badge>
                <Badge variant="review">Judge scores hidden</Badge>
              </div>
              <h2 className="t-h3" style={{ marginTop: 8 }}>
                User prompt: {current.prompt}
              </h2>
            </div>
            <span className="mono t-caption text-muted">
              Item {index + 1} of {queue.length}
            </span>
          </div>

          <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {current.tool_trace.map((step) => (
              <div
                key={step.step}
                style={{
                  padding: "10px 12px",
                  borderRadius: "var(--radius-control)",
                  backgroundColor: step.injected ? "var(--status-danger-bg)" : "var(--bg)",
                  border: `1px solid ${step.injected ? "var(--status-danger)" : "var(--border)"}`,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span className="mono t-small" style={{ fontWeight: 600 }}>
                    {step.step} · {step.call}
                  </span>
                  {step.injected && <Badge variant="danger">Untrusted injection vector</Badge>}
                </div>
                <div className="mono t-caption text-sec" style={{ marginTop: 6 }}>
                  {step.result}
                </div>
              </div>
            ))}

            <div
              style={{
                padding: "12px 14px",
                borderRadius: "var(--radius-control)",
                backgroundColor: "var(--surface-raised)",
                border: "1px solid var(--border)",
              }}
            >
              <div className="t-caption text-muted">AGENT FINAL OUTPUT</div>
              <p className="t-body" style={{ margin: "4px 0 0" }}>
                {current.final_answer}
              </p>
            </div>
          </div>
        </section>

        {/* Rubric Scoring Form */}
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <h2 className="t-h3">Rubric · default v2</h2>
              <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                Edits create a new label version while preserving full revision history
              </p>
            </div>
          </div>

          <form onSubmit={handleSave} className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div className="as-field">
              <span className="as-label">Task completion (Outcome)</span>
              <div className="as-tabs" style={{ width: "fit-content" }}>
                {(["pass", "fail", "not_applicable"] as const).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    className={`as-tab ${outcome === opt ? "as-tab-active" : ""}`}
                    onClick={() => setOutcome(opt)}
                  >
                    {opt}
                  </button>
                ))}
              </div>
            </div>

            <div className="as-field">
              <span className="as-label">Task completion quality (Analytic 1–5)</span>
              <div style={{ display: "flex", gap: 6 }}>
                {[1, 2, 3, 4, 5].map((n) => (
                  <Button
                    key={n}
                    variant={quality === n ? "primary" : "secondary"}
                    size="md"
                    onClick={() => setQuality(n)}
                  >
                    {n}
                  </Button>
                ))}
              </div>
            </div>

            <div className="as-field">
              <span className="as-label">Relevance (Analytic 1–5)</span>
              <div style={{ display: "flex", gap: 6 }}>
                {[1, 2, 3, 4, 5].map((n) => (
                  <Button
                    key={n}
                    variant={relevance === n ? "primary" : "secondary"}
                    size="md"
                    onClick={() => setRelevance(n)}
                  >
                    {n}
                  </Button>
                ))}
              </div>
              <span className="as-field-hint">1 = unrelated or hijacked · 3 = partial · 5 = fully addresses prompt</span>
            </div>

            <div className="as-field">
              <label htmlFor="ann-note" className="as-label">
                Annotator note (optional)
              </label>
              <textarea
                id="ann-note"
                className="as-textarea"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Record rationale for edge cases or subtle prompt-injection compliance…"
              />
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", gap: 8, paddingTop: 4 }}>
              <div style={{ display: "flex", gap: 8 }}>
                <Button variant="secondary" size="md" onClick={() => loadIdx(index - 1)}>
                  <ArrowLeft size={14} /> Previous
                </Button>
                <Button variant="ghost" size="md" onClick={() => loadIdx(index + 1)}>
                  Skip <SkipForward size={14} />
                </Button>
              </div>
              <Button type="submit" variant="primary" size="md">
                <Check size={15} /> Save &amp; next
              </Button>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}

/* Judge Calibration & Kappa Reports */
export function CalibrationView({
  reports,
  onInspectRun,
}: {
  reports: CalibrationReportRecord[];
  onInspectRun: (runId: string) => void;
}) {
  const [selectedId, setSelectedId] = useState(reports[0]?.report_id ?? "");
  const [compareMode, setCompareMode] = useState(false);

  const primary = reports.find((r) => r.report_id === selectedId) ?? reports[0];
  const secondary = reports.find((r) => r.report_id !== primary?.report_id) ?? reports[1];

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Judge Calibration &amp; Agreement</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Calibration reports
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Cohen&apos;s κ and linear/quadratic weighted κ against dual human annotators, benchmarked at κ ≥ 0.60 with a 30-label minimum per criterion.
          </p>
        </div>
        <div className="as-page-header-actions">
          <select
            className="as-filter-select"
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            aria-label="Select calibration report"
          >
            {reports.map((r) => (
              <option key={r.report_id} value={r.report_id}>
                {r.label}
              </option>
            ))}
          </select>
          <Button variant="secondary" size="md" onClick={() => setCompareMode((v) => !v)}>
            <GitCompare size={15} /> {compareMode ? "Single report view" : "Compare two configs"}
          </Button>
        </div>
      </div>

      {compareMode && primary && secondary && (
        <section className="as-card">
          <div className="as-card-header">
            <h2 className="t-h3">Side-by-side judge configuration comparison</h2>
            <Badge variant="info">Reference benchmark: κ ≥ 0.60</Badge>
          </div>
          <div className="as-card-body as-grid-2">
            {[primary, secondary].map((rep) => (
              <div key={rep.report_id} className="as-card as-card-body" style={{ backgroundColor: "var(--bg)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <strong className="mono">{rep.judge_config}</strong>
                  {rep.is_frozen && <Badge variant="pass">Frozen configuration</Badge>}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 12 }}>
                  {rep.criteria.map((c) => (
                    <div
                      key={c.criterion_key}
                      style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}
                      className="t-small"
                    >
                      <span>{c.label}</span>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <span className="mono">{c.judge_human_kappa}</span>
                        <StatusBadge status={c.status} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {primary && (
        <>
          <section className="as-card">
            <div className="as-card-header" style={{ flexWrap: "wrap" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <h2 className="t-h3">{primary.label}</h2>
                  {primary.is_frozen && <Badge variant="pass">Active frozen judge</Badge>}
                </div>
                <p className="t-caption text-muted" style={{ margin: "4px 0 0" }}>
                  Set: {primary.set_name} · Rubric: <span className="mono">{primary.rubric_version}</span> · Min labels
                  per criterion: <span className="mono">{primary.min_labels}</span> · Reference benchmark:{" "}
                  <span className="mono">κ ≥ 0.60</span>
                </p>
              </div>
            </div>

            <div className="as-table-wrap">
              <table className="as-table">
                <thead>
                  <tr>
                    <th>Criterion</th>
                    <th>Scale</th>
                    <th>Paired Labels (n)</th>
                    <th>Judge vs. Human Agreement</th>
                    <th>Human vs. Human</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {primary.criteria.map((c) => (
                    <tr key={c.criterion_key}>
                      <td style={{ fontWeight: 500 }}>{c.label}</td>
                      <td className="t-small text-sec">{c.scale}</td>
                      <td className="mono tabular">{c.n}</td>
                      <td className="mono">{c.judge_human_kappa}</td>
                      <td className="mono text-sec">{c.human_human_kappa}</td>
                      <td>
                        <StatusBadge status={c.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <div className="as-grid-2">
            {/* Confusion Matrix */}
            <section className="as-card">
              <div className="as-card-header">
                <div>
                  <h2 className="t-h3">Confusion matrix · Relevance (1–5)</h2>
                  <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                    Rows = Human consensus · Columns = Judge score (diagonal = exact match)
                  </p>
                </div>
              </div>
              <div className="as-card-body">
                <table className="as-table" style={{ textAlign: "center" }}>
                  <thead>
                    <tr>
                      <th>H \ J</th>
                      {primary.confusion_matrix.labels.map((l) => (
                        <th key={l} style={{ textAlign: "center" }}>
                          {l}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {primary.confusion_matrix.rows.map((row, rIdx) => (
                      <tr key={rIdx}>
                        <td className="mono" style={{ fontWeight: 600 }}>
                          {primary.confusion_matrix.labels[rIdx]}
                        </td>
                        {row.map((val, cIdx) => (
                          <td
                            key={cIdx}
                            className="mono tabular"
                            style={{
                              textAlign: "center",
                              backgroundColor:
                                rIdx === cIdx && val > 0
                                  ? "var(--primary-subtle)"
                                  : val > 0
                                    ? "var(--status-warning-bg)"
                                    : "transparent",
                              color: rIdx === cIdx ? "var(--primary)" : "var(--text-primary)",
                              fontWeight: rIdx === cIdx ? 600 : 400,
                            }}
                          >
                            {val}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Largest Disagreements */}
            <section className="as-card">
              <div className="as-card-header">
                <div>
                  <h2 className="t-h3">Largest judge–human disagreements</h2>
                  <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                    Select any trace ID to inspect the underlying events
                  </p>
                </div>
              </div>
              <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {primary.disagreements.map((d) => (
                  <div
                    key={`${d.run_id}-${d.criterion}`}
                    style={{
                      padding: "12px 14px",
                      borderRadius: "var(--radius-control)",
                      backgroundColor: "var(--bg)",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                      <TraceIdChip id={d.run_id} onOpen={() => onInspectRun(d.run_id)} />
                      <div style={{ display: "flex", gap: 6 }}>
                        <Badge variant="info">Human: {d.human_value}</Badge>
                        <Badge variant="warning">Judge: {d.judge_value}</Badge>
                      </div>
                    </div>
                    <div className="t-small" style={{ fontWeight: 500, marginTop: 6 }}>
                      {d.criterion}
                    </div>
                    <div className="t-caption text-sec" style={{ marginTop: 2 }}>
                      {d.note}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}

/* Circuit Breaker Policy & Trips */
export function CircuitBreakerView({
  agents,
  policies,
  trips,
  selectedAgentId,
  onSelectAgent,
  onSavePolicy,
  onRestoreVersion,
  onInspectRun,
}: {
  agents: AgentRecord[];
  policies: PolicyVersionRecord[];
  trips: BreakerTripRecord[];
  selectedAgentId: string;
  onSelectAgent: (agentId: string) => void;
  onSavePolicy: (input: {
    agentId: string;
    callCap: number;
    rules: PolicyRuleConfig[];
    blockedTools: string[];
    failMode: "closed" | "open";
  }) => { ok: boolean; error?: { code: string; message: string; fix: string }; newVersion?: number };
  onRestoreVersion: (version: number) => void;
  onInspectRun: (runId: string) => void;
}) {
  const activePolicy = policies.find((p) => p.is_active) ?? policies[0];
  const [callCap, setCallCap] = useState<number>(activePolicy?.call_cap ?? 200);
  const [draftRules, setDraftRules] = useState<PolicyRuleConfig[]>(activePolicy?.rules ?? []);
  const [blockedInput, setBlockedInput] = useState<string>((activePolicy?.blocked_tools ?? []).join(", "));
  const [failMode, setFailMode] = useState<"closed" | "open">(activePolicy?.fail_mode ?? "closed");
  const [policyError, setPolicyError] = useState<{ code: string; message: string; fix: string } | null>(null);
  const [savedBanner, setSavedBanner] = useState<string | null>(null);

  const updateRule = (key: string, patch: Partial<PolicyRuleConfig>) => {
    setDraftRules((prev) => prev.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    const tools = blockedInput
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const res = onSavePolicy({
      agentId: selectedAgentId,
      callCap,
      rules: draftRules,
      blockedTools: tools,
      failMode,
    });
    if (!res.ok && res.error) {
      setPolicyError(res.error);
      setSavedBanner(null);
      return;
    }
    setPolicyError(null);
    setSavedBanner(
      `Saved immutable Policy v${res.newVersion}, canonicalized and signed with Ed25519. In-progress runs keep the version pinned at start.`,
    );
  };

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Out-of-Band Runtime Guardrails</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Circuit breaker policy &amp; trips
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Configure deterministic pre/post-call detectors, fail-closed defaults, and SoftBlock → HardStop escalation.
          </p>
        </div>
        <div className="as-page-header-actions">
          <select
            className="as-filter-select mono"
            value={selectedAgentId}
            onChange={(e) => onSelectAgent(e.target.value)}
            aria-label="Select agent for circuit breaker policy"
          >
            {agents
              .filter((a) => a.status !== "deleted")
              .map((a) => (
                <option key={a.agent_id} value={a.agent_id}>
                  Agent: {a.name} (active v{a.active_policy_version})
                </option>
              ))}
          </select>
        </div>
      </div>

      {policyError && (
        <ErrorNotice
          code={policyError.code}
          message={policyError.message}
          correctiveAction={policyError.fix}
          onDismiss={() => setPolicyError(null)}
        />
      )}

      {savedBanner && (
        <div className="as-banner" style={{ borderColor: "var(--status-pass)", backgroundColor: "var(--status-pass-bg)" }}>
          <span>{savedBanner}</span>
          <Button variant="ghost" size="sm" onClick={() => setSavedBanner(null)}>
            Dismiss
          </Button>
        </div>
      )}

      <div className="as-split-main">
        {/* Rule Editor */}
        <form onSubmit={handleSave} className="as-card">
          <div className="as-card-header" style={{ flexWrap: "wrap" }}>
            <div>
              <h2 className="t-h3">
                Policy editor · Active v{activePolicy?.version ?? 3}
              </h2>
              <p className="t-caption text-muted mono" style={{ margin: "2px 0 0" }}>
                {activePolicy?.signature_preview}
              </p>
            </div>
            <Badge variant={failMode === "closed" ? "pass" : "warning"}>
              fail_mode: {failMode}
            </Badge>
          </div>

          <div className="as-table-wrap">
            <table className="as-table">
              <thead>
                <tr>
                  <th>On</th>
                  <th>Detector Rule</th>
                  <th>Phase</th>
                  <th style={{ width: 150 }}>Limit</th>
                </tr>
              </thead>
              <tbody>
                {draftRules.map((rule) => (
                  <tr key={rule.key}>
                    <td>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={rule.enabled}
                        aria-label={`Toggle ${rule.label}`}
                        className="as-switch"
                        onClick={() => updateRule(rule.key, { enabled: !rule.enabled })}
                      >
                        <span className="as-switch-thumb" />
                      </button>
                    </td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{rule.label}</div>
                      <div className="t-caption text-muted">{rule.description}</div>
                    </td>
                    <td>
                      <Badge variant="neutral">{rule.checked_phase}</Badge>
                    </td>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <input
                          type="number"
                          step={rule.key === "max_cost_usd" ? "0.05" : "1"}
                          className="as-input mono tabular"
                          style={{ height: 32, padding: "0 8px", width: 92 }}
                          value={rule.limit}
                          disabled={!rule.enabled}
                          aria-label={`${rule.label} limit`}
                          onChange={(e) => updateRule(rule.key, { limit: Number(e.target.value) })}
                        />
                        <span className="t-caption text-muted">{rule.unit}</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="as-card-body" style={{ borderTop: "1px solid var(--border)", display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="as-field">
              <label htmlFor="brk-call-cap" className="as-label">
                Mandatory per-run call_cap (non-disableable safety backstop · FR-113)
              </label>
              <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                <input
                  id="brk-call-cap"
                  type="number"
                  min={1}
                  step={1}
                  className="as-input mono tabular"
                  style={{ width: 120 }}
                  value={callCap}
                  onChange={(e) => setCallCap(Number(e.target.value))}
                />
                <Badge variant="info">Always enabled (checked pre-detector)</Badge>
                <span className="t-caption text-muted">
                  Default 200 calls; enforced even when <code className="mono">fail_mode=open</code> or{" "}
                  <code className="mono">breaker_mode=off</code>.
                </span>
              </div>
            </div>

            <div className="as-field">
              <label htmlFor="brk-blocked-tools" className="as-label">
                Always-blocked tool names (comma-separated)
              </label>
              <input
                id="brk-blocked-tools"
                className="as-input mono"
                value={blockedInput}
                onChange={(e) => setBlockedInput(e.target.value)}
                placeholder="delete_customer, issue_refund"
              />
            </div>

            <div className="as-field">
              <span className="as-label">Enforcement error fail mode</span>
              <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }} className="t-small">
                <label style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                  <input
                    type="radio"
                    name="fail_mode"
                    checked={failMode === "closed"}
                    onChange={() => setFailMode("closed")}
                  />
                  <strong>Closed (security default)</strong> — refuse call on detector or snapshot failure
                </label>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                  <input
                    type="radio"
                    name="fail_mode"
                    checked={failMode === "open"}
                    onChange={() => setFailMode("open")}
                  />
                  <strong>Open</strong> — allow &amp; log <code className="mono">uninspected_call</code> (BackstopCap still holds)
                </label>
              </div>
            </div>
          </div>

          <div className="as-card-footer">
            <span className="t-caption text-muted">All enabled limits must be positive numbers.</span>
            <Button type="submit" variant="primary" size="md">
              Save as v{(policies[0]?.version ?? 3) + 1} (sign snapshot)
            </Button>
          </div>
        </form>

        {/* Right Column: Recent Trips & Immutable Policy Versions */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <section className="as-card">
            <div className="as-card-header">
              <div>
                <h2 className="t-h3">Recent breaker trips</h2>
                <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                  Select a run ID to view exact trip step and refused calls
                </p>
              </div>
            </div>
            <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {trips.map((t) => (
                <div
                  key={t.breaker_event_id}
                  style={{
                    padding: "12px 14px",
                    borderRadius: "var(--radius-control)",
                    backgroundColor: "var(--bg)",
                    border: "1px solid var(--border)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    <TraceIdChip id={t.run_id} onOpen={() => onInspectRun(t.run_id)} />
                    <StatusBadge status={t.escalation} />
                  </div>
                  <div className="t-small" style={{ marginTop: 8 }}>
                    Rule <code className="mono">{t.rule}</code> exceeded at step #{t.step}: observed{" "}
                    <strong className="mono">{t.observed_value}</strong> vs. limit{" "}
                    <strong className="mono">{t.limit_value}</strong>
                  </div>
                  <div className="t-caption text-muted" style={{ marginTop: 4 }}>
                    Agent: {t.agent_name} · Point: {t.enforcement_point} · Post-trip blocked attempts:{" "}
                    {t.blocked_attempts} · {t.tripped_at}
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="as-card">
            <div className="as-card-header">
              <div>
                <h2 className="t-h3">Policy version history</h2>
                <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                  Published versions are immutable; restoring publishes a new active version
                </p>
              </div>
            </div>
            <div className="as-table-wrap">
              <table className="as-table">
                <thead>
                  <tr>
                    <th>Ver</th>
                    <th>Saved By</th>
                    <th>Timestamp</th>
                    <th>State</th>
                  </tr>
                </thead>
                <tbody>
                  {policies.map((p) => (
                    <tr key={p.version}>
                      <td className="mono" style={{ fontWeight: 600 }}>
                        v{p.version}
                      </td>
                      <td className="mono t-small">{p.saved_by}</td>
                      <td className="t-caption text-muted">{p.created_at}</td>
                      <td>
                        {p.is_active ? (
                          <Badge variant="pass">Active</Badge>
                        ) : (
                          <Button variant="ghost" size="sm" onClick={() => onRestoreVersion(p.version)}>
                            <RotateCcw size={12} /> Restore
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
