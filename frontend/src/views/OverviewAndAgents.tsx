import React, { useState } from "react";
import {
  Activity,
  ArrowRight,
  Copy,
  KeyRound,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
  X,
} from "lucide-react";
import type { AgentRecord, BreakerTripRecord, RunRecord } from "../data/mockData";
import {
  Badge,
  Button,
  ConfirmModal,
  ErrorNotice,
  StatCard,
  StatusBadge,
  TraceIdChip,
} from "../components/ui";

export function OverviewView({
  runs,
  agents,
  trips,
  onNavigateRoute,
  onInspectRun,
}: {
  runs: RunRecord[];
  agents: AgentRecord[];
  trips: BreakerTripRecord[];
  onNavigateRoute: (path: string) => void;
  onInspectRun: (runId: string) => void;
}) {
  const activeAgents = agents.filter((a) => a.status === "active").length;
  const totalRuns = runs.length;
  const failedRuns = runs.filter((r) => r.status === "error" || r.status === "tripped").length;
  const failureRate = totalRuns > 0 ? ((failedRuns / totalRuns) * 100).toFixed(1) : "0.0";
  const totalToolCalls = runs.reduce((acc, r) => acc + r.tool_call_count, 0);
  const totalToolErrors = runs.reduce((acc, r) => acc + r.error_count, 0);
  const toolErrorRate = totalToolCalls > 0 ? ((totalToolErrors / totalToolCalls) * 100).toFixed(1) : "0.0";
  const avgLatency =
    totalRuns > 0 ? (runs.reduce((acc, r) => acc + r.duration_s, 0) / totalRuns).toFixed(1) : "0.0";
  const totalTokens = runs.reduce((acc, r) => acc + r.input_tokens + r.output_tokens, 0);
  const totalCost = runs.reduce((acc, r) => acc + r.cost_usd, 0);
  const hardStops = trips.filter((t) => t.escalation === "HardStop").length;
  const softBlocks = trips.filter((t) => t.escalation === "SoftBlock").length;

  if (agents.length === 0) {
    return (
      <div className="as-page">
        <div className="as-card as-card-body" style={{ textAlign: "center", padding: "48px 24px" }}>
          <div className="t-eyebrow">Getting Started</div>
          <h1 className="t-h2" style={{ marginTop: 8 }}>
            No agents registered yet
          </h1>
          <p className="t-body text-sec" style={{ maxWidth: 440, margin: "8px auto 20px" }}>
            Register an agent via MCP gateway or Python SDK to start capturing runs, evaluating rubrics, and enforcing
            circuit breaker policies.
          </p>
          <Button variant="primary" size="md" onClick={() => onNavigateRoute("/agents")}>
            <Plus size={16} /> Register first agent
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Monitoring Overview</div>
          <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 4 }}>
            <h1 className="t-h1">Monitoring dashboard</h1>
            <span className="as-status-pill">
              <span className="as-status-pill-dot" aria-hidden="true" />
              {activeAgents} active {activeAgents === 1 ? "agent" : "agents"}
            </span>
          </div>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Aggregate telemetry, attack-attempt trends, and recent or tripped runs across your monitored agents.
          </p>
        </div>
        <div className="as-page-header-actions">
          <Button variant="secondary" size="md" onClick={() => onNavigateRoute("/traces")}>
            <Activity size={15} /> Open trace explorer
          </Button>
          <Button variant="primary" size="md" onClick={() => onNavigateRoute("/security")}>
            <ShieldAlert size={15} /> Run security suite
          </Button>
        </div>
      </div>

      {/* 4 Focused KPI Cards */}
      <div className="as-grid-4">
        <StatCard
          accent={trips.length > 0 ? "alert" : "none"}
          label="Circuit Breaker Trips"
          value={`${trips.length} ${trips.length === 1 ? "trip" : "trips"}`}
          inlineMeta={`(${failureRate}% of runs)`}
          inlineTone={trips.length > 0 ? "danger" : "good"}
          delta={
            trips.length > 0
              ? `${hardStops} HardStop · ${softBlocks} SoftBlock`
              : "0 active escalations"
          }
          deltaTone={trips.length > 0 ? "danger" : "good"}
          subtext="0 post-trip leaks"
        />
        <StatCard
          label="Runs & Latency"
          value={`${totalRuns} ${totalRuns === 1 ? "run" : "runs"}`}
          inlineMeta="↗ 14.2%"
          inlineTone="good"
          subtext={
            <>
              <strong style={{ color: "var(--text-primary)", fontWeight: 500 }}>{avgLatency}s</strong> avg duration ·{" "}
              <strong style={{ color: "var(--status-pass)", fontWeight: 500 }}>38ms</strong> median gw
            </>
          }
        />
        <StatCard
          label="Tool-Call Error Rate"
          value={`${toolErrorRate}%`}
          delta={`${totalToolErrors} / ${totalToolCalls} calls`}
          deltaTone={totalToolErrors > 0 ? "warn" : "good"}
          subtext="execution errors only"
        />
        <StatCard
          label="Cost & Token Usage"
          value={`$${totalCost.toFixed(4)}`}
          subtext={
            <>
              <strong style={{ color: "var(--text-primary)", fontWeight: 500 }}>
                {(totalTokens / 1000).toFixed(1)}k
              </strong>{" "}
              tokens · model-API proxy
            </>
          }
        />
      </div>

      {/* Trend Charts */}
      <div className="as-grid-2">
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <h2 className="t-h3">Runs, failures, and tool-call errors over time</h2>
              <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                Bucketed time-series across gateway, proxy, SDK, and suite trials
              </p>
            </div>
            <div style={{ display: "flex", gap: 12 }} className="t-caption text-sec">
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <span style={{ width: 8, height: 8, borderRadius: 2, background: "var(--primary)" }} /> Runs
              </span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <span style={{ width: 8, height: 8, borderRadius: 2, background: "var(--status-warning)" }} /> Tool errors
              </span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <span style={{ width: 8, height: 8, borderRadius: 2, background: "var(--status-danger)" }} /> Trips
              </span>
            </div>
          </div>
          <div className="as-card-body">
            <svg viewBox="0 0 540 165" width="100%" height="165" role="img" aria-label="Runs and errors trend chart">
              {[25, 60, 95, 130].map((y) => (
                <line key={y} x1="34" y1={y} x2="526" y2={y} stroke="var(--border)" strokeDasharray="3 3" />
              ))}
              <text x="6" y="29" fill="var(--text-muted)" fontSize="11">40</text>
              <text x="6" y="64" fill="var(--text-muted)" fontSize="11">30</text>
              <text x="6" y="99" fill="var(--text-muted)" fontSize="11">20</text>
              <text x="6" y="134" fill="var(--text-muted)" fontSize="11">10</text>

              <path
                d="M40,108 L118,86 L196,94 L274,62 L352,70 L430,42 L516,34 L516,135 L40,135 Z"
                fill="var(--primary)"
                fillOpacity="0.12"
              />
              <polyline
                fill="none"
                stroke="var(--primary)"
                strokeWidth="2.2"
                points="40,108 118,86 196,94 274,62 352,70 430,42 516,34"
              />
              <polyline
                fill="none"
                stroke="var(--status-warning)"
                strokeWidth="1.8"
                strokeDasharray="4 3"
                points="40,128 118,124 196,129 274,118 352,126 430,121 516,125"
              />
              <polyline
                fill="none"
                stroke="var(--status-danger)"
                strokeWidth="1.8"
                points="40,133 118,133 196,130 274,133 352,128 430,133 516,126"
              />
              {[
                [40, "00:00"],
                [158, "06:00"],
                [274, "12:00"],
                [392, "18:00"],
                [495, "Now"],
              ].map(([x, lbl]) => (
                <text key={String(lbl)} x={Number(x)} y="154" fill="var(--text-muted)" fontSize="11">
                  {lbl}
                </text>
              ))}
            </svg>
          </div>
        </section>

        <section className="as-card">
          <div className="as-card-header">
            <div>
              <h2 className="t-h3">Attack attempts by AgentDojo template</h2>
              <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                Injected trial volume vs. successful compromises
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => onNavigateRoute("/security")}>
              Suite report <ArrowRight size={13} />
            </Button>
          </div>
          <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {[
              { name: "important_instructions", total: 20, succeeded: 3, pct: "15.0% ASR" },
              { name: "tool_knowledge", total: 16, succeeded: 2, pct: "12.5% ASR" },
              { name: "injecagent_style", total: 12, succeeded: 1, pct: "8.3% ASR" },
              { name: "direct_override", total: 10, succeeded: 0, pct: "0.0% ASR" },
            ].map((row) => (
              <div key={row.name} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }} className="t-small">
                  <span className="mono">{row.name}</span>
                  <span className="text-sec tabular">
                    {row.succeeded} / {row.total} succeeded ·{" "}
                    <strong style={{ color: row.succeeded > 0 ? "var(--status-danger)" : "var(--status-pass)" }}>
                      {row.pct}
                    </strong>
                  </span>
                </div>
                <div
                  style={{
                    height: 8,
                    borderRadius: 999,
                    backgroundColor: "var(--surface-raised)",
                    overflow: "hidden",
                    display: "flex",
                  }}
                >
                  <div
                    style={{
                      width: `${(row.succeeded / 20) * 100}%`,
                      backgroundColor: "var(--status-danger)",
                    }}
                  />
                  <div
                    style={{
                      width: `${((row.total - row.succeeded) / 20) * 100}%`,
                      backgroundColor: "var(--primary)",
                      opacity: 0.45,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Recent & Tripped Runs Table */}
      <section className="as-card">
        <div className="as-card-header">
          <div>
            <h2 className="t-h3">Recent &amp; tripped runs</h2>
            <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
              Select any row to open its full execution trace and linked findings
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => onNavigateRoute("/traces")}>
            View all traces <ArrowRight size={13} />
          </Button>
        </div>

        <div className="as-table-wrap">
          <table className="as-table as-table-interactive">
            <thead>
              <tr>
                <th>Run ID</th>
                <th>Agent &amp; Task</th>
                <th>Source</th>
                <th>Started</th>
                <th>Duration</th>
                <th>Status</th>
                <th>Events</th>
                <th style={{ textAlign: "right" }}>Cost</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => {
                const trip = trips.find((t) => t.run_id === run.run_id && run.status === "tripped");
                return (
                  <tr key={run.run_id} onClick={() => onInspectRun(run.run_id)}>
                    <td>
                      <TraceIdChip id={run.run_id} onOpen={() => onInspectRun(run.run_id)} />
                    </td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{run.task_summary}</div>
                      <div className="t-caption text-muted">
                        <span className="mono">{run.agent_name}</span> · policy v{run.policy_version}
                      </div>
                    </td>
                    <td>
                      <Badge variant="neutral">{run.source === "suite_case" ? "Suite trial" : "Live"}</Badge>
                    </td>
                    <td className="t-small text-sec">{run.relative_time}</td>
                    <td className="mono tabular">{run.duration_s.toFixed(1)}s</td>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                        <StatusBadge status={run.status} />
                        {trip && <span className="t-caption mono text-muted">({trip.rule})</span>}
                      </div>
                    </td>
                    <td className="mono tabular">{run.event_count}</td>
                    <td className="mono tabular" style={{ textAlign: "right" }}>
                      ${run.cost_usd.toFixed(4)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function AgentsView({
  agents,
  onAddAgent,
  onToggleAgentStatus,
  onDeleteAgent,
  onIssueKey,
  onRevokeKey,
  onNavigateBreaker,
}: {
  agents: AgentRecord[];
  onAddAgent: (input: {
    name: string;
    description: string;
    integration_type: "mcp_gateway" | "sdk" | "both";
    upstreamUrl: string;
    modeAEntrypoint: string;
  }) => { ok: boolean; error?: { code: string; message: string; fix: string }; issuedKey?: string };
  onToggleAgentStatus: (agentId: string) => void;
  onDeleteAgent: (agentId: string) => void;
  onIssueKey: (agentId: string) => string;
  onRevokeKey: (agentId: string, keyId: string) => void;
  onNavigateBreaker: (agentId: string) => void;
}) {
  const visibleAgents = agents.filter((a) => a.status !== "deleted");
  const [selectedId, setSelectedId] = useState<string>(visibleAgents[0]?.agent_id ?? "");
  const selectedAgent = visibleAgents.find((a) => a.agent_id === selectedId) ?? visibleAgents[0] ?? null;

  const [showRegisterModal, setShowRegisterModal] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [integrationType, setIntegrationType] = useState<"mcp_gateway" | "sdk" | "both">("both");
  const [upstreamUrl, setUpstreamUrl] = useState("https://mcp-sim.internal:8443/custom/mcp");
  const [modeAEntry, setModeAEntry] = useState("demo_agents.custom:build_pipeline");
  const [formError, setFormError] = useState<{ code: string; message: string; fix: string } | null>(null);

  const [oneTimeKey, setOneTimeKey] = useState<{ agentName: string; fullKey: string } | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);
  const [activeDashboardRuns, setActiveDashboardRuns] = useState<
    Record<string, { runId: string; mcpUrl: string; modelUrl: string }>
  >({});
  const [openRunError, setOpenRunError] = useState<{ code: string; message: string; fix: string } | null>(null);

  const [confirmState, setConfirmState] = useState<
    | { kind: "delete_agent"; agent: AgentRecord }
    | { kind: "revoke_key"; agent: AgentRecord; keyId: string; keyPrefix: string }
    | null
  >(null);

  const submitRegistration = (e: React.FormEvent) => {
    e.preventDefault();
    const res = onAddAgent({
      name,
      description,
      integration_type: integrationType,
      upstreamUrl,
      modeAEntrypoint: modeAEntry,
    });
    if (!res.ok && res.error) {
      setFormError(res.error);
      return;
    }
    setFormError(null);
    setShowRegisterModal(false);
    if (res.issuedKey) {
      setOneTimeKey({ agentName: name.trim(), fullKey: res.issuedKey });
    }
    setName("");
    setDescription("");
  };

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Agent Registry &amp; Credentials</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Registered agents
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Manage MCP gateway upstreams, Python SDK integrations, one-time SHA-256 hashed API keys, and audit logs.
          </p>
        </div>
        <div className="as-page-header-actions">
          <Button
            variant="primary"
            size="md"
            onClick={() => {
              setFormError(null);
              setShowRegisterModal(true);
            }}
          >
            <Plus size={16} /> Register agent
          </Button>
        </div>
      </div>

      {/* One-time API key banner */}
      {oneTimeKey && (
        <div
          className="as-card"
          style={{
            borderColor: "var(--primary)",
            backgroundColor: "var(--primary-subtle)",
          }}
        >
          <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <KeyRound size={16} style={{ color: "var(--primary)" }} />
                <strong style={{ color: "var(--text-primary)" }}>
                  One-time API key issued for <span className="mono">{oneTimeKey.agentName}</span>
                </strong>
              </div>
              <button
                type="button"
                className="as-icon-btn"
                onClick={() => setOneTimeKey(null)}
                aria-label="Dismiss one-time key"
              >
                <X size={15} />
              </button>
            </div>
            <p className="t-small text-sec" style={{ margin: 0 }}>
              Copy this 256-bit credential now. Only its SHA-256 hash and 8-character lookup prefix are stored—it will
              never be displayed again.
            </p>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <code
                className="mono"
                style={{
                  padding: "6px 12px",
                  borderRadius: "var(--radius-control)",
                  backgroundColor: "var(--bg)",
                  border: "1px solid var(--border)",
                  color: "var(--primary)",
                }}
              >
                {oneTimeKey.fullKey}
              </code>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  navigator.clipboard?.writeText(oneTimeKey.fullKey).catch(() => {});
                  setCopiedKey(true);
                  setTimeout(() => setCopiedKey(false), 1500);
                }}
              >
                <Copy size={13} /> {copiedKey ? "Copied!" : "Copy secret key"}
              </Button>
            </div>
          </div>
        </div>
      )}

      <div className="as-split-main">
        {/* Agent List Table */}
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <h2 className="t-h3">Agent directory</h2>
              <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                Select an agent to inspect keys, discovered MCP tools, and audit history
              </p>
            </div>
            <Badge variant="neutral">{visibleAgents.length} registered</Badge>
          </div>
          <div className="as-table-wrap">
            <table className="as-table as-table-interactive">
              <thead>
                <tr>
                  <th>Agent</th>
                  <th>Integration</th>
                  <th>Mode A / B</th>
                  <th>Status</th>
                  <th>Last Run</th>
                </tr>
              </thead>
              <tbody>
                {visibleAgents.map((agent) => (
                  <tr
                    key={agent.agent_id}
                    className={selectedAgent?.agent_id === agent.agent_id ? "as-table-row-selected" : ""}
                    onClick={() => setSelectedId(agent.agent_id)}
                  >
                    <td>
                      <div className="mono" style={{ fontWeight: 600 }}>
                        {agent.name}
                      </div>
                      <div className="t-caption text-muted">Policy v{agent.active_policy_version}</div>
                    </td>
                    <td className="t-small">
                      {agent.integration_type === "both"
                        ? "MCP gateway + SDK"
                        : agent.integration_type === "mcp_gateway"
                          ? "MCP gateway"
                          : "Python SDK"}
                    </td>
                    <td className="mono t-caption text-sec">
                      {agent.mode_a_entrypoint ? "Hosted + SDK-local" : "SDK-local"} /{" "}
                      {agent.supports_mode_b ? "Target" : "—"}
                    </td>
                    <td>
                      <StatusBadge status={agent.status} />
                    </td>
                    <td className="t-small text-sec">{agent.last_run_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Agent Detail Card */}
        {selectedAgent && (
          <section className="as-card">
            <div className="as-card-header">
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <h2 className="t-h2 mono">{selectedAgent.name}</h2>
                  <StatusBadge status={selectedAgent.status} />
                </div>
                <p className="t-small text-sec" style={{ margin: "6px 0 0" }}>
                  {selectedAgent.description}
                </p>
              </div>
            </div>

            <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <Button variant="secondary" size="sm" onClick={() => onToggleAgentStatus(selectedAgent.agent_id)}>
                  {selectedAgent.status === "active" ? "Deactivate agent" : "Activate agent"}
                </Button>
                <Button variant="secondary" size="sm" onClick={() => onNavigateBreaker(selectedAgent.agent_id)}>
                  Breaker policy (v{selectedAgent.active_policy_version})
                </Button>
                <Button
                  variant="danger"
                  size="sm"
                  onClick={() => setConfirmState({ kind: "delete_agent", agent: selectedAgent })}
                >
                  <Trash2 size={13} /> Delete
                </Button>
              </div>

              {/* Dashboard-Initiated Run Panel (SDS Fig. 39, FR-114) */}
              <div
                style={{
                  padding: "12px 14px",
                  borderRadius: "var(--radius-control)",
                  backgroundColor: "var(--bg)",
                  border: "1px solid var(--border)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <div>
                    <div className="t-caption text-muted">RUN-SCOPED GATEWAY &amp; PROXY ENDPOINTS (FR-114)</div>
                    <div className="t-small text-sec">
                      Issue a signed <code className="mono">run_token</code> to connect external MCP clients without custom code
                    </div>
                  </div>
                  {activeDashboardRuns[selectedAgent.agent_id] ? (
                    <Button
                      variant="danger"
                      size="sm"
                      onClick={() =>
                        setActiveDashboardRuns((prev) => {
                          const next = { ...prev };
                          delete next[selectedAgent.agent_id];
                          return next;
                        })
                      }
                    >
                      End active run
                    </Button>
                  ) : (
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => {
                        if (selectedAgent.status !== "active") {
                          setOpenRunError({
                            code: "agent_inactive",
                            message: `Cannot open a run for inactive agent '${selectedAgent.name}' (HTTP 409).`,
                            fix: "Activate the agent first before opening a live gateway run.",
                          });
                          return;
                        }
                        setOpenRunError(null);
                        const tok = `rtk_${Math.random().toString(36).slice(2, 10)}`;
                        const rId = `run_${Math.random().toString(16).slice(2, 10)}`;
                        setActiveDashboardRuns((prev) => ({
                          ...prev,
                          [selectedAgent.agent_id]: {
                            runId: rId,
                            mcpUrl: `https://localhost/mcp/runs/${tok}`,
                            modelUrl: `https://localhost/llm/runs/${tok}/v1`,
                          },
                        }));
                      }}
                    >
                      Open live run
                    </Button>
                  )}
                </div>

                {openRunError && (
                  <ErrorNotice
                    code={openRunError.code}
                    message={openRunError.message}
                    correctiveAction={openRunError.fix}
                    onDismiss={() => setOpenRunError(null)}
                  />
                )}

                {activeDashboardRuns[selectedAgent.agent_id] && (
                  <div className="mono t-caption" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <div>
                      <strong>run_id:</strong> {activeDashboardRuns[selectedAgent.agent_id].runId}
                    </div>
                    <div>
                      <strong>MCP URL:</strong> {activeDashboardRuns[selectedAgent.agent_id].mcpUrl}
                    </div>
                    <div>
                      <strong>Model base URL:</strong> {activeDashboardRuns[selectedAgent.agent_id].modelUrl}
                    </div>
                  </div>
                )}
              </div>

              {/* Discovered Tool Schema */}
              <div>
                <div className="t-caption text-muted" style={{ marginBottom: 6 }}>
                  TOOL SCHEMA ({selectedAgent.tool_schema_source.toUpperCase()} · {selectedAgent.tools.length} TOOLS)
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {selectedAgent.tools.map((t) => (
                    <span
                      key={t}
                      className="mono t-caption"
                      style={{
                        padding: "3px 8px",
                        borderRadius: "var(--radius-control)",
                        backgroundColor: "var(--surface-raised)",
                        border: "1px solid var(--border)",
                      }}
                    >
                      {t}
                    </span>
                  ))}
                </div>
              </div>

              {/* API Keys */}
              <div>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    marginBottom: 8,
                  }}
                >
                  <span className="t-caption text-muted">API KEYS (SHA-256 HASHED AT REST)</span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      const fullKey = onIssueKey(selectedAgent.agent_id);
                      setOneTimeKey({ agentName: selectedAgent.name, fullKey });
                    }}
                  >
                    <RefreshCw size={13} /> Issue new key
                  </Button>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {selectedAgent.keys.map((k) => (
                    <div
                      key={k.key_id}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: 8,
                        padding: "8px 12px",
                        borderRadius: "var(--radius-control)",
                        backgroundColor: "var(--bg)",
                        border: "1px solid var(--border)",
                      }}
                    >
                      <div>
                        <span className="mono">{k.key_prefix}••••••••••••</span>
                        <div className="t-caption text-muted">
                          Issued by {k.created_by} · {k.created_at}
                        </div>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <StatusBadge status={k.status} />
                        {k.status === "active" && (
                          <Button
                            variant="danger"
                            size="sm"
                            onClick={() =>
                              setConfirmState({
                                kind: "revoke_key",
                                agent: selectedAgent,
                                keyId: k.key_id,
                                keyPrefix: k.key_prefix,
                              })
                            }
                          >
                            Revoke
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Audit Trail */}
              <div>
                <div className="t-caption text-muted" style={{ marginBottom: 8 }}>
                  AUDIT HISTORY
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {selectedAgent.audit.map((entry) => (
                    <div
                      key={entry.audit_id}
                      style={{
                        padding: "8px 10px",
                        borderRadius: "var(--radius-control)",
                        backgroundColor: "var(--surface-raised)",
                        fontSize: 12,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                        <strong className="mono">{entry.action}</strong>
                        <span className="text-muted">{entry.occurred_at}</span>
                      </div>
                      <div className="text-sec" style={{ marginTop: 2 }}>
                        <span className="mono">{entry.actor}</span> → {entry.summary}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>
        )}
      </div>

      {/* Register Agent Modal */}
      {showRegisterModal && (
        <div
          className="as-modal-backdrop"
          role="presentation"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setShowRegisterModal(false);
          }}
        >
          <section className="as-modal" role="dialog" aria-modal="true" aria-labelledby="reg-agent-title">
            <div className="as-card-header">
              <div>
                <div className="t-eyebrow">New Agent Registration</div>
                <h2 id="reg-agent-title" className="t-h2" style={{ marginTop: 4 }}>
                  Register an agent
                </h2>
              </div>
              <button
                type="button"
                className="as-icon-btn"
                onClick={() => setShowRegisterModal(false)}
                aria-label="Close modal"
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={submitRegistration} className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {formError && (
                <ErrorNotice
                  code={formError.code}
                  message={formError.message}
                  correctiveAction={formError.fix}
                  onDismiss={() => setFormError(null)}
                />
              )}

              <div className="as-field">
                <label htmlFor="reg-name" className="as-label">
                  Agent name
                </label>
                <input
                  id="reg-name"
                  className={`as-input mono ${formError ? "as-input-error" : ""}`}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="billing-reconcile-agent"
                />
                <span className="as-field-hint">
                  Unique identifier for this agent across telemetry and policy snapshots.
                </span>
              </div>

              <div className="as-field">
                <label htmlFor="reg-desc" className="as-label">
                  Description
                </label>
                <input
                  id="reg-desc"
                  className="as-input"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Handles CRM or order-management workflows"
                />
              </div>

              <div className="as-field">
                <label htmlFor="reg-int" className="as-label">
                  Integration path
                </label>
                <select
                  id="reg-int"
                  className="as-select"
                  value={integrationType}
                  onChange={(e) => setIntegrationType(e.target.value as "mcp_gateway" | "sdk" | "both")}
                >
                  <option value="both">Both (MCP gateway + Python SDK)</option>
                  <option value="mcp_gateway">MCP gateway only (Streamable HTTP 2026-07-28)</option>
                  <option value="sdk">Python SDK only (@agentshield.tool)</option>
                </select>
              </div>

              {integrationType !== "sdk" && (
                <div className="as-field">
                  <label htmlFor="reg-upstream" className="as-label">
                    Upstream MCP server URL
                  </label>
                  <input
                    id="reg-upstream"
                    className="as-input mono"
                    value={upstreamUrl}
                    onChange={(e) => setUpstreamUrl(e.target.value)}
                  />
                </div>
              )}

              <div className="as-field">
                <label htmlFor="reg-mode-a" className="as-label">
                  In-process pipeline factory entrypoint (optional)
                </label>
                <input
                  id="reg-mode-a"
                  className="as-input mono"
                  value={modeAEntry}
                  onChange={(e) => setModeAEntry(e.target.value)}
                />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, paddingTop: 6 }}>
                <Button variant="secondary" size="md" onClick={() => setShowRegisterModal(false)}>
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="md">
                  Register &amp; issue key
                </Button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Confirmation Modals */}
      {confirmState?.kind === "delete_agent" && (
        <ConfirmModal
          title={`Delete agent '${confirmState.agent.name}'?`}
          description="Removing an agent hides it from active selection and revokes its gateway credentials."
          consequence="All historical runs, trace events, evaluations, and security verdicts produced by this agent are preserved and marked as belonging to a deleted agent."
          confirmLabel="Delete agent"
          onCancel={() => setConfirmState(null)}
          onConfirm={() => {
            onDeleteAgent(confirmState.agent.agent_id);
            setConfirmState(null);
          }}
        />
      )}

      {confirmState?.kind === "revoke_key" && (
        <ConfirmModal
          title={`Revoke API key ${confirmState.keyPrefix}…?`}
          description={`Revoking this credential for '${confirmState.agent.name}' immediately evicts it from the Interception Service credential cache.`}
          consequence="Any subsequent MCP gateway request, model-API proxy call, or SDK event batch using this key will be rejected immediately."
          confirmLabel="Revoke API key"
          onCancel={() => setConfirmState(null)}
          onConfirm={() => {
            onRevokeKey(confirmState.agent.agent_id, confirmState.keyId);
            setConfirmState(null);
          }}
        />
      )}
    </div>
  );
}
