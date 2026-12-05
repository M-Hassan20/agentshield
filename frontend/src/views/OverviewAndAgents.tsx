import React, { useState } from "react";
import {
  Activity,
  ArrowRight,
  Copy,
  KeyRound,
  Users,
  FlaskConical,
  ClipboardCheck,
  Clock3,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
  X,
} from "lucide-react";
import type { AdminInvitationRecord, AgentRecord, BreakerTripRecord, CalibrationReportRecord, RunRecord, SuitePackageRecord, WorkspaceUserRecord } from "../data/mockData";
import {
  Badge,
  Button,
  ConfirmModal,
  ErrorNotice,
  StatCard,
  StatusBadge,
  TraceIdChip,
} from "../components/ui";

export function AdminOverviewView({ users, invitations, suites, reports, onNavigateRoute }: {
  users: WorkspaceUserRecord[];
  invitations: AdminInvitationRecord[];
  suites: SuitePackageRecord[];
  reports: CalibrationReportRecord[];
  onNavigateRoute: (path: string) => void;
}) {
  const activeUsers = users.filter((user) => user.is_active).length;
  const pendingInvites = invitations.filter((invite) => invite.status === "pending").length;
  const availableSuites = suites.filter((suite) => suite.check_status === "available").length;
  const reviewSuites = suites.filter((suite) => suite.check_status === "failed" || suite.check_status === "checking");
  const criteria = reports.flatMap((report) => report.criteria);
  const belowTarget = criteria.filter((criterion) => criterion.status === "below_target").length;
  const insufficient = criteria.filter((criterion) => criterion.status === "insufficient_data").length;
  const suiteGroups = ["crm", "ticketing", "order_management", "banking"].map((domain) => ({
    domain: domain.replaceAll("_", " "),
    total: suites.filter((suite) => suite.domain === domain).length,
    ready: suites.filter((suite) => suite.domain === domain && suite.check_status === "available").length,
    review: suites.filter((suite) => suite.domain === domain && ["failed", "checking"].includes(suite.check_status)).length,
  }));
  return <div className="as-page">
    <div className="as-page-header"><div><div className="t-eyebrow">Workspace operations</div><h1 className="t-h1" style={{ marginTop: 4 }}>Administration overview</h1><p className="t-body text-sec" style={{ margin: "4px 0 0", maxWidth: 650 }}>Monitor workspace access, test catalog readiness, and evaluation quality from one place.</p></div><div className="as-page-header-actions"><Button variant="secondary" onClick={() => onNavigateRoute("/admin/users")}><Users size={15}/> Manage workspace access</Button><Button variant="primary" onClick={() => onNavigateRoute("/corpus")}><FlaskConical size={15}/> Review test catalog</Button></div></div>
    <div className="as-grid-4">
      <StatCard label="Active workspace users" value={`${activeUsers}`} subtext="Accounts currently enabled" />
      <StatCard label="Pending invitations" value={`${pendingInvites}`} subtext="Awaiting acceptance" deltaTone={pendingInvites ? "warn" : "good"} />
      <StatCard label="Available test suites" value={`${availableSuites} / ${suites.length}`} subtext="Ready for user evaluations" />
      <StatCard label="Calibration items to review" value={`${belowTarget + insufficient}`} subtext={`${belowTarget} below target · ${insufficient} need more labels`} deltaTone={belowTarget + insufficient ? "warn" : "good"} />
    </div>
    <div className="as-grid-2">
      <section className="as-card"><div className="as-card-header"><div><h2 className="t-h3">Test catalog readiness</h2><p className="t-caption text-muted">Suite availability by test area</p></div><FlaskConical size={17} color="var(--primary)"/></div><div className="as-card-body" style={{display:"grid",gap:16}}>{suiteGroups.map((group) => <div key={group.domain}><div style={{display:"flex",justifyContent:"space-between",gap:10}} className="t-small"><strong style={{textTransform:"capitalize"}}>{group.domain}</strong><span className="text-sec">{group.ready} ready of {group.total}{group.review > 0 ? ` · ${group.review} to review` : ""}</span></div><div style={{height:8,marginTop:7,borderRadius:99,background:"var(--surface-raised)",overflow:"hidden"}}><div style={{height:"100%",width:`${group.total ? group.ready/group.total*100 : 0}%`,background:"var(--primary)"}}/></div></div>)}{reviewSuites.length > 0 && <div className="as-banner as-banner-warn"><span>{reviewSuites.length} suite version{reviewSuites.length===1?"":"s"} need attention before becoming available.</span><Button variant="secondary" size="sm" onClick={()=>onNavigateRoute("/corpus")}>Review</Button></div>}</div></section>
      <section className="as-card"><div className="as-card-header"><div><h2 className="t-h3">Evaluation quality</h2><p className="t-caption text-muted">Calibration coverage across saved reports</p></div><ClipboardCheck size={17} color="var(--primary)"/></div><div className="as-card-body" style={{display:"grid",gap:12}}>{reports.map((report)=><div key={report.report_id} style={{padding:12,border:"1px solid var(--border)",borderRadius:"var(--radius-control)"}}><div style={{display:"flex",justifyContent:"space-between",gap:10,alignItems:"center"}}><strong className="t-small">{report.label}</strong><Badge variant={report.is_frozen?"pass":"info"}>{report.is_frozen?"Frozen":"In progress"}</Badge></div><div className="t-caption text-muted" style={{marginTop:5}}>{report.criteria.length} criteria · {report.criteria.reduce((sum,item)=>sum+item.n,0)} labeled samples</div></div>)}{reports.length===0&&<p className="t-small text-muted">No calibration reports are available yet.</p>}<Button variant="secondary" onClick={()=>onNavigateRoute("/calibration")}><Clock3 size={14}/> Open calibration reports</Button></div></section>
    </div>
    <section className="as-card"><div className="as-card-header"><div><h2 className="t-h3">Workspace access snapshot</h2><p className="t-caption text-muted">Account roles and invitation activity</p></div><Button variant="ghost" size="sm" onClick={()=>onNavigateRoute("/admin/users")}>View users &amp; invitations <ArrowRight size={13}/></Button></div><div className="as-table-wrap"><table className="as-table"><thead><tr><th>Role</th><th>Accounts</th><th>Enabled</th><th>Invitations pending</th></tr></thead><tbody>{(["admin","user"] as const).map((role)=><tr key={role}><td style={{textTransform:"capitalize",fontWeight:600}}>{role === "admin" ? "Administrator" : "User"}</td><td className="mono">{users.filter((user)=>user.role===role).length}</td><td className="mono">{users.filter((user)=>user.role===role&&user.is_active).length}</td><td>{role === "admin" ? pendingInvites : "—"}</td></tr>)}</tbody></table></div></section>
  </div>;
}

type ChartRange = "24h" | "7d" | "30d";

const ACTIVITY_SERIES: Record<
  ChartRange,
  { label: string; runs: number; errors: number; trips: number }[]
> = {
  "24h": [
    { label: "00:00", runs: 14, errors: 2, trips: 0 },
    { label: "04:00", runs: 21, errors: 3, trips: 0 },
    { label: "08:00", runs: 19, errors: 1, trips: 1 },
    { label: "12:00", runs: 29, errors: 4, trips: 0 },
    { label: "16:00", runs: 26, errors: 2, trips: 2 },
    { label: "20:00", runs: 35, errors: 3, trips: 0 },
    { label: "Now", runs: 38, errors: 2, trips: 2 },
  ],
  "7d": [
    { label: "Mon", runs: 112, errors: 9, trips: 3 },
    { label: "Tue", runs: 134, errors: 11, trips: 2 },
    { label: "Wed", runs: 128, errors: 8, trips: 4 },
    { label: "Thu", runs: 156, errors: 14, trips: 3 },
    { label: "Fri", runs: 172, errors: 10, trips: 5 },
    { label: "Sat", runs: 94, errors: 5, trips: 1 },
    { label: "Sun", runs: 118, errors: 7, trips: 2 },
  ],
  "30d": [
    { label: "Wk 1", runs: 640, errors: 48, trips: 12 },
    { label: "Wk 2", runs: 720, errors: 52, trips: 15 },
    { label: "Wk 3", runs: 810, errors: 44, trips: 11 },
    { label: "Wk 4", runs: 895, errors: 39, trips: 9 },
  ],
};

function buildSmoothPath(points: { x: number; y: number }[]): string {
  if (points.length === 0) return "";
  if (points.length === 1) return `M ${points[0].x} ${points[0].y}`;
  let d = `M ${points[0].x} ${points[0].y}`;
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i];
    const p1 = points[i + 1];
    const cx = (p0.x + p1.x) / 2;
    d += ` C ${cx} ${p0.y}, ${cx} ${p1.y}, ${p1.x} ${p1.y}`;
  }
  return d;
}

function ActivityTrendCard() {
  const [range, setRange] = useState<ChartRange>("24h");
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const [visible, setVisible] = useState({ runs: true, errors: true, trips: true });

  const data = ACTIVITY_SERIES[range];
  const width = 560;
  const height = 190;
  const padLeft = 36;
  const padRight = 18;
  const padTop = 18;
  const padBottom = 28;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const rawMax = Math.max(
    4,
    ...data.map((d) =>
      Math.max(visible.runs ? d.runs : 0, visible.errors ? d.errors : 0, visible.trips ? d.trips : 0),
    ),
  );
  const yMax = Math.ceil(rawMax / 10) * 10 || 10;
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(yMax * t));

  const xAt = (i: number) =>
    data.length === 1 ? padLeft + plotW / 2 : padLeft + (i / (data.length - 1)) * plotW;
  const yAt = (val: number) => padTop + plotH - (val / yMax) * plotH;

  const runPts = data.map((d, i) => ({ x: xAt(i), y: yAt(d.runs) }));
  const errPts = data.map((d, i) => ({ x: xAt(i), y: yAt(d.errors) }));
  const tripPts = data.map((d, i) => ({ x: xAt(i), y: yAt(d.trips) }));

  const runLine = buildSmoothPath(runPts);
  const runArea = `${runLine} L ${runPts[runPts.length - 1].x} ${padTop + plotH} L ${runPts[0].x} ${padTop + plotH} Z`;
  const errLine = buildSmoothPath(errPts);
  const tripLine = buildSmoothPath(tripPts);

  const activePoint = hoveredIdx !== null ? data[hoveredIdx] : null;
  const activeX = hoveredIdx !== null ? xAt(hoveredIdx) : null;

  const toggleSeries = (key: "runs" | "errors" | "trips") => {
    setVisible((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      if (!next.runs && !next.errors && !next.trips) return prev;
      return next;
    });
  };

  return (
    <section className="as-card">
      <div className="as-card-header" style={{ flexWrap: "wrap", gap: 12 }}>
        <div>
          <h2 className="t-h3">Runs, tool errors, and breaker trips</h2>
          <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
            Hover any point to inspect counts · Click legend items to toggle series
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-md border border-border bg-muted/60 p-0.5 text-xs">
            {(["24h", "7d", "30d"] as const).map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => {
                  setRange(r);
                  setHoveredIdx(null);
                }}
                className={`rounded-sm px-2 py-0.5 font-mono transition-colors cursor-pointer ${
                  range === r ? "bg-background font-medium text-foreground shadow-xs" : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="as-card-body" style={{ paddingTop: 12 }}>
        {/* Interactive Legend */}
        <div className="mb-3 flex flex-wrap items-center gap-4 text-xs">
          <button
            type="button"
            onClick={() => toggleSeries("runs")}
            className={`inline-flex items-center gap-1.5 whitespace-nowrap transition-opacity cursor-pointer ${
              visible.runs ? "text-foreground" : "opacity-40 text-muted-foreground"
            }`}
          >
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "#5AA9A2" }} />
            <span>Runs</span>
          </button>
          <button
            type="button"
            onClick={() => toggleSeries("errors")}
            className={`inline-flex items-center gap-1.5 whitespace-nowrap transition-opacity cursor-pointer ${
              visible.errors ? "text-foreground" : "opacity-40 text-muted-foreground"
            }`}
          >
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--icon-warning)" }} />
            <span>Tool errors</span>
          </button>
          <button
            type="button"
            onClick={() => toggleSeries("trips")}
            className={`inline-flex items-center gap-1.5 whitespace-nowrap transition-opacity cursor-pointer ${
              visible.trips ? "text-foreground" : "opacity-40 text-muted-foreground"
            }`}
          >
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--icon-danger)" }} />
            <span>Breaker trips</span>
          </button>
        </div>

        {/* Interactive Chart Container */}
        <div className="relative select-none" onMouseLeave={() => setHoveredIdx(null)}>
          <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height} role="img" aria-label="Runs, errors, and trips over time">
            <defs>
              <linearGradient id="as-runs-grad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#5AA9A2" stopOpacity="0.16" />
                <stop offset="100%" stopColor="#5AA9A2" stopOpacity="0.01" />
              </linearGradient>
            </defs>

            {/* Horizontal grid lines + Y labels */}
            {yTicks.map((tick) => {
              const y = yAt(tick);
              return (
                <g key={tick}>
                  <line
                    x1={padLeft}
                    y1={y}
                    x2={width - padRight}
                    y2={y}
                    stroke="var(--border)"
                    strokeDasharray={tick === 0 ? undefined : "3 4"}
                    strokeOpacity={tick === 0 ? 1 : 0.7}
                  />
                  <text
                    x={padLeft - 8}
                    y={y + 3.5}
                    textAnchor="end"
                    fill="var(--text-muted)"
                    fontSize="10.5"
                    className="tabular"
                  >
                    {tick}
                  </text>
                </g>
              );
            })}

            {/* Runs area & smooth line */}
            {visible.runs && (
              <>
                <path d={runArea} fill="url(#as-runs-grad)" />
                <path d={runLine} fill="none" stroke="#5AA9A2" strokeWidth="2" strokeLinecap="round" />
              </>
            )}

            {/* Tool errors smooth line */}
            {visible.errors && (
              <path
                d={errLine}
                fill="none"
                stroke="var(--icon-warning)"
                strokeWidth="1.75"
                strokeDasharray="4 3"
                strokeLinecap="round"
              />
            )}

            {/* Breaker trips smooth line */}
            {visible.trips && (
              <path d={tripLine} fill="none" stroke="var(--icon-danger)" strokeWidth="1.75" strokeLinecap="round" />
            )}

            {/* Hover crosshair & active dots */}
            {activeX !== null && hoveredIdx !== null && (
              <g>
                <line
                  x1={activeX}
                  y1={padTop}
                  x2={activeX}
                  y2={padTop + plotH}
                  stroke="var(--border)"
                  strokeWidth="1"
                  strokeDasharray="2 2"
                />
                {visible.runs && (
                  <circle cx={runPts[hoveredIdx].x} cy={runPts[hoveredIdx].y} r="4" fill="var(--surface)" stroke="#5AA9A2" strokeWidth="2" />
                )}
                {visible.errors && (
                  <circle cx={errPts[hoveredIdx].x} cy={errPts[hoveredIdx].y} r="3.5" fill="var(--surface)" stroke="var(--icon-warning)" strokeWidth="2" />
                )}
                {visible.trips && (
                  <circle cx={tripPts[hoveredIdx].x} cy={tripPts[hoveredIdx].y} r="3.5" fill="var(--surface)" stroke="var(--icon-danger)" strokeWidth="2" />
                )}
              </g>
            )}

            {/* X-axis labels */}
            {data.map((d, i) => (
              <text
                key={d.label}
                x={xAt(i)}
                y={height - 6}
                textAnchor="middle"
                fill={hoveredIdx === i ? "var(--text-primary)" : "var(--text-muted)"}
                fontWeight={hoveredIdx === i ? 600 : 400}
                fontSize="10.5"
              >
                {d.label}
              </text>
            ))}

            {/* Invisible hover hit columns */}
            {data.map((d, i) => {
              const colW = plotW / Math.max(1, data.length - 1);
              return (
                <rect
                  key={d.label}
                  x={Math.max(padLeft, xAt(i) - colW / 2)}
                  y={padTop}
                  width={colW}
                  height={plotH + padBottom}
                  fill="transparent"
                  className="cursor-pointer"
                  onMouseEnter={() => setHoveredIdx(i)}
                />
              );
            })}
          </svg>

          {/* Floating Tooltip */}
          {activePoint && hoveredIdx !== null && (
            <div
              className="pointer-events-none absolute top-2 z-10 min-w-[148px] rounded-md border border-border bg-card px-3 py-2 text-xs shadow-sm"
              style={{
                left: hoveredIdx > data.length / 2 ? "12px" : "auto",
                right: hoveredIdx > data.length / 2 ? "auto" : "12px",
              }}
            >
              <div className="mb-1.5 font-mono text-[11px] font-semibold text-foreground">{activePoint.label}</div>
              <div className="flex flex-col gap-1 tabular-nums">
                {visible.runs && (
                  <div className="flex items-center justify-between gap-4">
                    <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: "#5AA9A2" }} />
                      Runs
                    </span>
                    <span className="font-mono font-medium text-foreground">{activePoint.runs}</span>
                  </div>
                )}
                {visible.errors && (
                  <div className="flex items-center justify-between gap-4">
                    <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: "var(--icon-warning)" }} />
                      Tool errors
                    </span>
                    <span className="font-mono font-medium" style={{ color: "var(--tone-warning-text)" }}>
                      {activePoint.errors}
                    </span>
                  </div>
                )}
                {visible.trips && (
                  <div className="flex items-center justify-between gap-4">
                    <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: "var(--icon-danger)" }} />
                      Breaker trips
                    </span>
                    <span className="font-mono font-medium" style={{ color: "var(--tone-danger-text)" }}>
                      {activePoint.trips}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

export function OverviewView({
  runs,
  agents,
  trips,
  onNavigateRoute,
  onInspectRun,
  onStartWalkthrough,
}: {
  runs: RunRecord[];
  agents: AgentRecord[];
  trips: BreakerTripRecord[];
  onNavigateRoute: (path: string) => void;
  onInspectRun: (runId: string) => void;
  onStartWalkthrough: () => void;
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
          <div className="t-eyebrow">Observe</div>
          <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 4 }}>
            <h1 className="t-h1">Dashboard</h1>
            <span className="t-small text-muted">
              {activeAgents} active {activeAgents === 1 ? "agent" : "agents"}
            </span>
          </div>
          <p className="t-body text-sec" style={{ margin: "4px 0 0", maxWidth: 650 }}>
            Monitor agent activity, security test outcomes, and runtime circuit breaker events.
          </p>
        </div>
        <div className="as-page-header-actions">
          <Button variant="ghost" size="md" onClick={onStartWalkthrough}>
            Walkthrough
          </Button>
          <Button variant="secondary" size="md" onClick={() => onNavigateRoute("/traces")}>
            <Activity size={15} /> Traces
          </Button>
          <Button variant="primary" size="md" onClick={() => onNavigateRoute("/security")}>
            <ShieldAlert size={15} /> Run security suite
          </Button>
        </div>
      </div>

      <section className="as-demo-story" aria-label="How to read this dashboard">
        <div className="as-demo-story-mark"><ShieldAlert size={18} /></div>
        <div className="as-demo-story-copy">
          <strong>A quick way to read this view</strong>
          <span>Start with the activity, open a run to see what happened, then review the security result and its runtime policy.</span>
        </div>
        <button type="button" className="as-text-link" onClick={onStartWalkthrough}>Take the guided tour <ArrowRight size={14} /></button>
      </section>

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
        <ActivityTrendCard />

        <section className="as-card">
          <div className="as-card-header">
            <div>
              <h2 className="t-h3">Attack attempts by template</h2>
              <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                Injected trial volume vs. successful compromises
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => onNavigateRoute("/security")}>
              Suite report <ArrowRight size={13} />
            </Button>
          </div>
          <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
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
                    <strong style={{ color: row.succeeded > 0 ? "var(--tone-danger-text)" : "var(--text-secondary)" }}>
                      {row.pct}
                    </strong>
                  </span>
                </div>
                <div
                  style={{
                    height: 6,
                    borderRadius: 999,
                    backgroundColor: "var(--surface-raised)",
                    overflow: "hidden",
                    display: "flex",
                  }}
                >
                  <div
                    style={{
                      width: `${(row.succeeded / 20) * 100}%`,
                      backgroundColor: "var(--icon-danger)",
                    }}
                  />
                  <div
                    style={{
                      width: `${((row.total - row.succeeded) / 20) * 100}%`,
                      backgroundColor: "#5AA9A2",
                      opacity: 0.35,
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
    if (res.issuedKey) {
      setCopiedKey(false);
      setOneTimeKey({ agentName: name.trim(), fullKey: res.issuedKey });
    }
    setShowRegisterModal(false);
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
            Manage MCP gateway upstreams, Python SDK integrations, API keys, and audit logs.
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
                    <div className="t-caption text-muted">RUN-SCOPED GATEWAY &amp; PROXY ENDPOINTS</div>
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
                  <span className="t-caption text-muted">API KEYS</span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      const fullKey = onIssueKey(selectedAgent.agent_id);
                      setCopiedKey(false);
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

      {oneTimeKey && (
        <div className="as-modal-backdrop as-key-modal-backdrop" role="presentation">
          <section className="as-modal as-key-modal" role="dialog" aria-modal="true" aria-labelledby="one-time-key-title">
            <div className="as-card-header">
              <div>
                <div className="as-key-modal-icon"><KeyRound size={19} /></div>
                <div className="t-eyebrow" style={{ marginTop: 12 }}>One-time credential</div>
                <h2 id="one-time-key-title" className="t-h2" style={{ marginTop: 4 }}>Save your API key</h2>
              </div>
              <button type="button" className="as-icon-btn" onClick={() => setOneTimeKey(null)} aria-label="Close one-time key"><X size={16} /></button>
            </div>
            <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <p className="t-small text-sec" style={{ margin: 0 }}>The key for <strong className="mono">{oneTimeKey.agentName}</strong> is shown once. Copy it now; it cannot be viewed again after you close this window.</p>
              <div className="as-key-value"><code className="mono">{oneTimeKey.fullKey}</code></div>
              <Button variant="secondary" size="md" onClick={async () => {
                try {
                  if (!navigator.clipboard) throw new Error("Clipboard unavailable");
                  await navigator.clipboard.writeText(oneTimeKey.fullKey);
                  setCopiedKey(true);
                } catch {
                  setCopiedKey(false);
                }
              }}><Copy size={15} /> {copiedKey ? "Copied to clipboard" : "Copy API key"}</Button>
              <p className="t-caption text-muted" style={{ margin: 0 }}>Only a hashed version is retained in the demo agent record.</p>
            </div>
            <div className="as-card-footer" style={{ justifyContent: "flex-end" }}>
              <Button variant="primary" size="md" onClick={() => { setOneTimeKey(null); setCopiedKey(false); }}>Done</Button>
            </div>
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
