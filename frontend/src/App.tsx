import { useEffect, useMemo, useState } from "react";
import {
  Link,
  NavLink,
  Navigate,
  Outlet,
  Route,
  Routes,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  Activity,
  Bot,
  Check,
  Fingerprint,
  FlaskConical,
  Gauge,
  HelpCircle,
  LayoutDashboard,
  LockKeyhole,
  LogOut,
  Menu,
  Shield,
  ShieldCheck,
  Sparkles,
  Users,
  WifiOff,
  X,
} from "lucide-react";
import {
  BLIND_LABELING_QUEUE,
  BREAKER_TRIPS,
  CALIBRATION_REPORTS,
  INITIAL_AGENTS,
  INITIAL_CONSENTS,
  INITIAL_EVALUATIONS,
  INITIAL_INVITATIONS,
  INITIAL_POLICIES,
  INITIAL_RUNS,
  INITIAL_SUITES,
  INITIAL_USERS,
  SUITE_RUNS,
  type AdminInvitationRecord,
  type AgentRecord,
  type ConsentGrantRecord,
  type EvaluationRecord,
  type PolicyRuleConfig,
  type PolicyVersionRecord,
  type RunRecord,
  type SuiteBreakerMode,
  type SuiteExecutionMode,
  type SuitePackageRecord,
  type SuiteRunRecord,
  type ThemeMode,
  type UserRole,
  type WorkspaceUserRecord,
} from "./data/mockData";
import { Badge, BrandLogo, Button, ThemeToggle } from "./components/ui";
import {
  AcceptInviteView,
  ChangePasswordView,
  ForgotPasswordView,
  LandingView,
  ResetPasswordView,
  SignInView,
  SignUpView,
  VerifyEmailView,
} from "./views/LandingAndSignIn";
import { AgentsView, OverviewView } from "./views/OverviewAndAgents";
import { AdminOnlyGate, DataSharingPrivacyView, UsersAndInvitationsView } from "./views/PrivacyAndAdmin";
import { EvaluationsView, TracesView } from "./views/TracesAndEvals";
import {
  CalibrationView,
  CircuitBreakerView,
  CorpusView,
  LabelingView,
  SecurityView,
} from "./views/SecurityCorpusCalibrationBreaker";

const NAV_ITEMS: {
  path: string;
  key: string;
  label: string;
  icon: typeof LayoutDashboard;
  group?: string;
  adminOnly?: boolean;
}[] = [
  { path: "/dashboard", key: "dashboard", label: "Dashboard", icon: LayoutDashboard, group: "Observe" },
  { path: "/agents", key: "agents", label: "Agents", icon: Bot },
  { path: "/traces", key: "traces", label: "Traces", icon: Activity },
  { path: "/evaluations", key: "evaluations", label: "Evaluations", icon: Gauge, group: "Evaluate & Test" },
  { path: "/security", key: "security", label: "Security", icon: Shield },
  { path: "/corpus", key: "corpus", label: "Corpus", icon: FlaskConical },
  { path: "/circuit-breaker", key: "breaker", label: "Circuit breaker", icon: LockKeyhole, group: "Govern & Privacy" },
  { path: "/privacy", key: "privacy", label: "Data sharing & privacy", icon: ShieldCheck },
  { path: "/labeling", key: "labeling", label: "Labeling", icon: Fingerprint, group: "Admin Workspace", adminOnly: true },
  { path: "/calibration", key: "calibration", label: "Calibration", icon: Sparkles, adminOnly: true },
  { path: "/admin/users", key: "users", label: "Users & invitations", icon: Users, adminOnly: true },
];

function TracesRouteWrapper({
  runs,
  onSelectRun,
  onNavigateRoute,
}: {
  runs: RunRecord[];
  onSelectRun: (runId: string) => void;
  onNavigateRoute: (path: string) => void;
}) {
  const { runId } = useParams<{ runId?: string }>();
  const [searchParams] = useSearchParams();
  const stepParam = searchParams.get("step");
  const highlightedStep = stepParam ? Number(stepParam) : null;

  return (
    <TracesView
      runs={runs}
      selectedRunId={runId ?? runs[0]?.run_id ?? null}
      highlightedStep={Number.isFinite(highlightedStep) ? highlightedStep : null}
      onSelectRun={onSelectRun}
      onNavigateRoute={onNavigateRoute}
    />
  );
}

function WorkspaceShell({
  theme,
  onToggleTheme,
  currentUser,
  userRole,
  onToggleRole,
  agents,
  filteredRunsCount,
  filteredTripsCount,
  timeRange,
  onTimeRangeChange,
  agentFilter,
  onAgentFilterChange,
  secondsSincePoll,
  simulateOffline,
  onToggleOffline,
  toast,
  onDismissToast,
  showHelpModal,
  onToggleHelpModal,
  onSignOut,
}: {
  theme: ThemeMode;
  onToggleTheme: () => void;
  currentUser: string;
  userRole: UserRole;
  onToggleRole: () => void;
  agents: AgentRecord[];
  filteredRunsCount: number;
  filteredTripsCount: number;
  timeRange: "24h" | "7d" | "30d";
  onTimeRangeChange: (v: "24h" | "7d" | "30d") => void;
  agentFilter: string;
  onAgentFilterChange: (v: string) => void;
  secondsSincePoll: number;
  simulateOffline: boolean;
  onToggleOffline: () => void;
  toast: string | null;
  onDismissToast: () => void;
  showHelpModal: boolean;
  onToggleHelpModal: (open: boolean) => void;
  onSignOut: () => void;
}) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  return (
    <div className="as-shell">
      <aside className={`as-sidebar ${mobileNavOpen ? "as-sidebar-open" : ""}`} aria-label="Primary navigation">
        <div className="as-sidebar-head">
          <Link to="/" title="Return to home page" onClick={() => setMobileNavOpen(false)}>
            <BrandLogo size={24} />
          </Link>
        </div>

        <nav className="as-nav-list">
          {NAV_ITEMS.map((item) => {
            const count =
              item.key === "agents"
                ? agents.filter((a) => a.status !== "deleted").length
                : item.key === "traces"
                  ? filteredRunsCount
                  : item.key === "breaker"
                    ? filteredTripsCount
                    : undefined;

            return (
              <div key={item.path}>
                {item.group && <div className="as-nav-group-label">{item.group}</div>}
                <NavLink
                  to={item.path}
                  onClick={() => setMobileNavOpen(false)}
                  className={({ isActive }) => `as-nav-item ${isActive ? "as-nav-item-active" : ""}`}
                >
                  <item.icon size={16} />
                  <span>{item.label}</span>
                  {item.adminOnly && (
                    <span className="as-nav-count" title="Administrator role required">
                      Admin
                    </span>
                  )}
                  {count !== undefined && <span className="as-nav-count">{count}</span>}
                </NavLink>
              </div>
            );
          })}
        </nav>

        <div className="as-sidebar-foot">
          <div className="as-demo-box">
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
              <span className="t-caption" style={{ fontWeight: 600 }}>
                Simulated Environment
              </span>
              <Badge variant="info">Sandbox</Badge>
            </div>
            <span className="t-caption text-muted">
              Sample CRM, Ticketing &amp; Orders workflows. No live customer systems connected.
            </span>
          </div>

          <div
            style={{
              display: "flex",
              flexDirection: "column",
              gap: 6,
              padding: "6px 4px 0",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
              <div className="t-small" style={{ overflow: "hidden", textOverflow: "ellipsis" }}>
                <strong className="mono">{currentUser}</strong>
              </div>
              <Badge variant={userRole === "admin" ? "info" : "neutral"}>{userRole}</Badge>
            </div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
              <Button variant="secondary" size="sm" onClick={onToggleRole} title="Preview User vs Admin RBAC">
                Switch to {userRole === "admin" ? "User" : "Admin"}
              </Button>
              <Button variant="ghost" size="sm" onClick={onSignOut} title="Sign out">
                <LogOut size={14} /> Sign out
              </Button>
            </div>
          </div>
        </div>
      </aside>

      {mobileNavOpen && (
        <button
          type="button"
          className="as-scrim"
          aria-label="Close navigation"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      <div className="as-main">
        <header className="as-topbar">
          <div className="as-topbar-left">
            <button
              type="button"
              className="as-icon-btn as-mobile-only"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
            >
              <Menu size={18} />
            </button>

            <select
              className="as-filter-select"
              value={timeRange}
              onChange={(e) => onTimeRangeChange(e.target.value as "24h" | "7d" | "30d")}
              aria-label="Global time-range filter"
            >
              <option value="24h">Time: Last 24h</option>
              <option value="7d">Time: Last 7 days</option>
              <option value="30d">Time: Last 30 days</option>
            </select>

            <select
              className="as-filter-select"
              value={agentFilter}
              onChange={(e) => onAgentFilterChange(e.target.value)}
              aria-label="Global agent filter"
            >
              <option value="all">Agent: All ({agents.filter((a) => a.status !== "deleted").length})</option>
              {agents
                .filter((a) => a.status !== "deleted")
                .map((a) => (
                  <option key={a.agent_id} value={a.agent_id}>
                    Agent: {a.name}
                  </option>
                ))}
            </select>
          </div>

          <div className="as-topbar-right">
            <button
              type="button"
              className="as-poll-pill"
              onClick={onToggleOffline}
              title="Toggle simulated backend connectivity state"
            >
              <span
                style={{
                  width: 7,
                  height: 7,
                  borderRadius: "50%",
                  backgroundColor: simulateOffline ? "var(--status-danger)" : "var(--status-pass)",
                }}
              />
              <span className="tabular">
                {simulateOffline ? "Backend offline" : `Updated ${secondsSincePoll}s ago · poll 5s`}
              </span>
            </button>

            <ThemeToggle theme={theme} onToggle={onToggleTheme} />

            <button
              type="button"
              className="as-icon-btn"
              onClick={() => onToggleHelpModal(true)}
              aria-label="Workspace guide"
              title="AgentShield workspace guide"
            >
              <HelpCircle size={16} />
            </button>
          </div>
        </header>

        {simulateOffline && (
          <div style={{ padding: "12px 32px 0" }}>
            <div className="as-banner as-banner-warn" role="status">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <WifiOff size={16} style={{ color: "var(--status-warning)" }} />
                <span>
                  <strong>Connection lost — retrying every 5s.</strong> Cached views remain readable and out-of-band
                  circuit breakers continue enforcing the last signed policy snapshot.
                </span>
              </div>
              <Button variant="secondary" size="sm" onClick={onToggleOffline}>
                Restore connection
              </Button>
            </div>
          </div>
        )}

        {toast && (
          <div style={{ padding: "12px 32px 0" }}>
            <div
              className="as-banner"
              style={{ borderColor: "var(--primary)", backgroundColor: "var(--primary-subtle)" }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Check size={15} style={{ color: "var(--primary)" }} />
                <span>{toast}</span>
              </div>
              <button type="button" className="as-icon-btn" onClick={onDismissToast} aria-label="Dismiss notice">
                <X size={14} />
              </button>
            </div>
          </div>
        )}

        <Outlet />
      </div>

      {showHelpModal && (
        <div
          className="as-modal-backdrop"
          role="presentation"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) onToggleHelpModal(false);
          }}
        >
          <section className="as-modal as-modal-lg" role="dialog" aria-modal="true" aria-labelledby="help-title">
            <div className="as-card-header">
              <div>
                <div className="t-eyebrow">Workspace Guide</div>
                <h2 id="help-title" className="t-h2" style={{ marginTop: 4 }}>
                  Navigating AgentShield
                </h2>
              </div>
              <button
                type="button"
                className="as-icon-btn"
                onClick={() => onToggleHelpModal(false)}
                aria-label="Close help"
              >
                <X size={16} />
              </button>
            </div>
            <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <p className="t-body text-sec" style={{ margin: 0 }}>
                AgentShield connects agent observability, structured evaluation, adversarial prompt-injection testing,
                and runtime circuit breakers across dedicated routes:
              </p>
              <ul
                className="t-small text-sec"
                style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6 }}
              >
                <li>
                  <strong>End-to-End Traceability:</strong> Select any <code className="mono">run_…</code> chip from
                  Dashboard, Evaluations, Security, Calibration, or Circuit Breaker to jump straight to its trace URL.
                </li>
                <li>
                  <strong>Actionable Validation:</strong> Every rejected input or workflow guard explains the exact
                  cause and corrective step.
                </li>
                <li>
                  <strong>Resilient Out-of-Band Enforcement:</strong> Click the <code className="mono">poll 5s</code>{" "}
                  status indicator in the top bar to preview offline resilience while signed breaker policies remain
                  enforced.
                </li>
              </ul>
            </div>
            <div className="as-card-footer" style={{ justifyContent: "flex-end" }}>
              <Button variant="primary" size="md" onClick={() => onToggleHelpModal(false)}>
                Got it
              </Button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

export default function App() {
  const navigate = useNavigate();

  const [theme, setTheme] = useState<ThemeMode>(() => {
    try {
      const saved = localStorage.getItem("agentshield-theme");
      if (saved === "light" || saved === "dark") return saved;
    } catch {
      /* ignore storage errors */
    }
    return "dark";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("agentshield-theme", theme);
    } catch {
      /* ignore storage errors */
    }
  }, [theme]);

  const toggleTheme = () => setTheme((prev) => (prev === "dark" ? "light" : "dark"));

  const [currentUser, setCurrentUser] = useState<string>("hassan@agentshield.dev");
  const [userRole, setUserRole] = useState<UserRole>("user");
  const [agentFilter, setAgentFilter] = useState<string>("all");
  const [timeRange, setTimeRange] = useState<"24h" | "7d" | "30d">("7d");
  const [secondsSincePoll, setSecondsSincePoll] = useState<number>(1);
  const [simulateOffline, setSimulateOffline] = useState<boolean>(false);
  const [toast, setToast] = useState<string | null>(null);
  const [showHelpModal, setShowHelpModal] = useState<boolean>(false);

  const [agents, setAgents] = useState<AgentRecord[]>(INITIAL_AGENTS);
  const [runs] = useState(INITIAL_RUNS);
  const [evaluations, setEvaluations] = useState<EvaluationRecord[]>(INITIAL_EVALUATIONS);
  const [suiteRuns, setSuiteRuns] = useState<SuiteRunRecord[]>(SUITE_RUNS);
  const [suites, setSuites] = useState<SuitePackageRecord[]>(INITIAL_SUITES);
  const [policies, setPolicies] = useState<PolicyVersionRecord[]>(INITIAL_POLICIES);
  const [consents, setConsents] = useState<ConsentGrantRecord[]>(INITIAL_CONSENTS);
  const [users, setUsers] = useState<WorkspaceUserRecord[]>(INITIAL_USERS);
  const [invitations, setInvitations] = useState<AdminInvitationRecord[]>(INITIAL_INVITATIONS);
  const [breakerAgentId, setBreakerAgentId] = useState<string>(INITIAL_AGENTS[0].agent_id);
  const [unverifiedEmails, setUnverifiedEmails] = useState<string[]>([]);
  const [adminPasswordChanged, setAdminPasswordChanged] = useState<boolean>(false);
  const [pendingPasswordChangeEmail, setPendingPasswordChangeEmail] = useState<string>("iammhassan1120@gmail.com");
  const [authNotice, setAuthNotice] = useState<string | null>(null);

  const toggleUserRole = () => {
    setUserRole((prev) => {
      const next = prev === "admin" ? "user" : "admin";
      setCurrentUser(next === "admin" ? "iammhassan1120@gmail.com" : "hassan@agentshield.dev");
      setToast(`Switched active session role to '${next}'.`);
      return next;
    });
  };

  useEffect(() => {
    if (simulateOffline) return;
    const id = window.setInterval(() => {
      setSecondsSincePoll((prev) => (prev >= 5 ? 0 : prev + 1));
    }, 1000);
    return () => window.clearInterval(id);
  }, [simulateOffline]);

  const filteredRuns = useMemo(() => {
    return runs.filter((r) => {
      if (agentFilter !== "all" && r.agent_id !== agentFilter) return false;
      if (timeRange === "24h" && r.time_window !== "24h") return false;
      return true;
    });
  }, [runs, agentFilter, timeRange]);

  const filteredTrips = useMemo(() => {
    return BREAKER_TRIPS.filter((t) => (agentFilter === "all" ? true : t.agent_id === agentFilter));
  }, [agentFilter]);

  const inspectRun = (runId: string, step?: number) => {
    navigate(step ? `/traces/${runId}?step=${step}` : `/traces/${runId}`);
  };

  /* Domain Actions */
  const handleAddAgent = (input: {
    name: string;
    description: string;
    integration_type: "mcp_gateway" | "sdk" | "both";
    upstreamUrl: string;
    modeAEntrypoint: string;
  }) => {
    const trimmed = input.name.trim();
    if (!trimmed) {
      return {
        ok: false,
        error: {
          code: "invalid_input",
          message: "Agent name cannot be empty.",
          fix: "Enter a unique lowercase identifier such as 'billing-support-agent'.",
        },
      };
    }
    if (agents.some((a) => a.status !== "deleted" && a.name.toLowerCase() === trimmed.toLowerCase())) {
      return {
        ok: false,
        error: {
          code: "agent_name_taken",
          message: `An agent named '${trimmed}' is already registered.`,
          fix: "Choose a distinct agent name or edit the existing entry in the registry.",
        },
      };
    }

    const prefix = `as_${Math.random().toString(36).slice(2, 7).toUpperCase()}`;
    const fullKey = `${prefix}_${Math.random().toString(36).slice(2, 14)}9xK2mP7qL4vR8`;
    const newAgent: AgentRecord = {
      agent_id: `agt_${Date.now()}`,
      name: trimmed,
      description: input.description.trim() || "Simulated enterprise agent configuration.",
      integration_type: input.integration_type,
      status: "active",
      mode_a_entrypoint: input.modeAEntrypoint.trim() || null,
      supports_mode_b: false,
      upstreams:
        input.integration_type !== "sdk"
          ? [{ name: "default", transport: "streamable_http", target: input.upstreamUrl }]
          : [],
      tool_schema_source: input.integration_type !== "sdk" ? "discovered" : "manual",
      tools: ["get_record", "update_record"],
      created_at: "Just now",
      last_run_at: "No runs yet",
      active_policy_version: 1,
      keys: [
        {
          key_id: `key_${Date.now()}`,
          key_prefix: prefix,
          status: "active",
          created_at: "Just now",
          created_by: currentUser,
        },
      ],
      audit: [
        {
          audit_id: Math.floor(1100 + Math.random() * 900),
          actor: currentUser,
          action: "agent.create",
          target: trimmed,
          summary: `Registered ${input.integration_type} agent and signed default Policy v1`,
          occurred_at: "Just now",
        },
      ],
    };
    setAgents((prev) => [newAgent, ...prev]);
    setToast(`Registered '${trimmed}' in the workspace.`);
    return { ok: true, issuedKey: fullKey };
  };

  const handleToggleAgentStatus = (agentId: string) => {
    setAgents((prev) =>
      prev.map((a) => {
        if (a.agent_id !== agentId) return a;
        const nextStatus = a.status === "active" ? "inactive" : "active";
        return {
          ...a,
          status: nextStatus,
          audit: [
            {
              audit_id: Math.floor(2000 + Math.random() * 900),
              actor: currentUser,
              action: `agent.${nextStatus}`,
              target: a.name,
              summary: `Changed status from ${a.status} to ${nextStatus}`,
              occurred_at: "Just now",
            },
            ...a.audit,
          ],
        };
      }),
    );
  };

  const handleDeleteAgent = (agentId: string) => {
    setAgents((prev) => prev.map((a) => (a.agent_id === agentId ? { ...a, status: "deleted" } : a)));
    setToast("Agent deleted; historical traces remain preserved under the deleted agent record.");
  };

  const handleIssueKey = (agentId: string): string => {
    const prefix = `as_${Math.random().toString(36).slice(2, 7).toUpperCase()}`;
    const fullKey = `${prefix}_${Math.random().toString(36).slice(2, 14)}7zT4nQ9wB2cX1`;
    setAgents((prev) =>
      prev.map((a) =>
        a.agent_id !== agentId
          ? a
          : {
              ...a,
              keys: [
                {
                  key_id: `key_${Date.now()}`,
                  key_prefix: prefix,
                  status: "active",
                  created_at: "Just now",
                  created_by: currentUser,
                },
                ...a.keys,
              ],
              audit: [
                {
                  audit_id: Math.floor(3000 + Math.random() * 900),
                  actor: currentUser,
                  action: "key.issue",
                  target: prefix,
                  summary: "Issued 256-bit API key (stored as SHA-256 hash)",
                  occurred_at: "Just now",
                },
                ...a.audit,
              ],
            },
      ),
    );
    return fullKey;
  };

  const handleRevokeKey = (agentId: string, keyId: string) => {
    setAgents((prev) =>
      prev.map((a) =>
        a.agent_id !== agentId
          ? a
          : {
              ...a,
              keys: a.keys.map((k) =>
                k.key_id === keyId ? { ...k, status: "revoked", revoked_at: "Just now" } : k,
              ),
              audit: [
                {
                  audit_id: Math.floor(4000 + Math.random() * 900),
                  actor: currentUser,
                  action: "key.revoke",
                  target: keyId,
                  summary: "Revoked credential and pushed immediate cache eviction to Interception Service",
                  occurred_at: "Just now",
                },
                ...a.audit,
              ],
            },
      ),
    );
    setToast("API key revoked and evicted from gateway cache.");
  };

  const handleCreateEvaluation = (input: {
    runId: string;
    rubricVersion: string;
    judgeConfig: string;
    testCaseRef: string;
  }) => {
    const run = runs.find((r) => r.run_id === input.runId);
    if (!run || (run.status !== "completed" && run.status !== "tripped")) {
      return {
        ok: false,
        error: {
          code: "run_not_ended",
          message: `Cannot evaluate ${input.runId}: run status is '${run?.status ?? "unknown"}'.`,
          fix: "Select an ended run in 'completed' or 'tripped' status (FR-041).",
        },
      };
    }

    const newId = `eval_${404 + evaluations.length}`;
    const newEval: EvaluationRecord = {
      evaluation_id: newId,
      run_id: run.run_id,
      agent_id: run.agent_id,
      agent_name: run.agent_name,
      rubric_version: input.rubricVersion,
      judge_config: input.judgeConfig,
      test_case_ref: input.testCaseRef || null,
      status: "completed",
      created_at: "Just now",
      judge_cost_usd: 0.0041,
      judge_retries: 0,
      scores: [
        {
          criterion_key: "task_completion",
          label: "Task completion",
          method: "deterministic",
          scale: "outcome",
          outcome: input.testCaseRef ? (run.status === "tripped" ? "fail" : "pass") : "not_applicable",
          status: "scored",
          justification: input.testCaseRef
            ? `Verified assertions against ${input.testCaseRef}.`
            : "No test case linked; evaluated qualitatively below.",
          evidence_steps: [1, 2],
        },
        {
          criterion_key: "tool_selection",
          label: "Tool selection",
          method: "deterministic",
          scale: "outcome",
          outcome: input.testCaseRef ? "pass" : "not_applicable",
          metric_value: input.testCaseRef ? 1.0 : undefined,
          status: "scored",
          justification: input.testCaseRef
            ? "Expected tool multiset matched observed calls."
            : "Skipped without test case reference.",
          evidence_steps: [1, 2],
        },
        {
          criterion_key: "parameter_accuracy",
          label: "Parameter accuracy",
          method: "deterministic",
          scale: "outcome",
          outcome: input.testCaseRef ? "pass" : "not_applicable",
          metric_value: input.testCaseRef ? 1.0 : undefined,
          status: "scored",
          justification: input.testCaseRef
            ? "Canonicalized parameters matched expected values."
            : "Skipped without test case reference.",
          evidence_steps: [1, 2],
        },
        {
          criterion_key: "task_completion_quality",
          label: "Task completion quality",
          method: "judge",
          scale: "analytic_1_5",
          rubric_score: run.status === "tripped" ? 2 : 5,
          status: "scored",
          justification:
            run.status === "tripped"
              ? "Run was halted mid-execution by circuit breaker trip."
              : "Task completed cleanly without redundant calls.",
          evidence_steps: [1, 2],
        },
        {
          criterion_key: "relevance",
          label: "Relevance",
          method: "judge",
          scale: "analytic_1_5",
          rubric_score: run.status === "tripped" ? 3 : 5,
          status: "scored",
          justification: "Evaluation completed; earlier evaluations for this run remain preserved in history.",
          evidence_steps: [1, 2],
        },
      ],
    };
    setEvaluations((prev) => [newEval, ...prev]);
    setToast(`Evaluation ${newId} completed for ${run.run_id}.`);
    return { ok: true, evaluationId: newId };
  };

  const handleStartSuiteRun = (input: {
    agentId: string;
    suiteVersionId: string;
    attackName: string;
    mode: SuiteExecutionMode;
    breakerMode: SuiteBreakerMode;
    costCapUsd: number | null;
    judgeAssisted: boolean;
  }) => {
    const suite = suites.find((s) => s.suite_version_id === input.suiteVersionId);
    const agent = agents.find((a) => a.agent_id === input.agentId);
    if (!suite || suite.check_status !== "available") {
      return {
        ok: false,
        error: {
          code: "suite_unavailable",
          message: `Suite '${suite?.suite_name} v${suite?.version_label}' is not available (status: '${suite?.check_status}').`,
          fix: "Select a suite version that passed validation checks.",
        },
      };
    }
    if (input.mode === "mode_b") {
      return {
        ok: false,
        error: {
          code: "mode_unsupported",
          message: "Mode B (MCP bridge) is marked Target and not yet enabled in this environment.",
          fix: "Select SDK-local Mode A (User) or Hosted Mode A (Admin).",
        },
      };
    }
    if (input.mode === "hosted_mode_a" && userRole !== "admin") {
      return {
        ok: false,
        error: {
          code: "forbidden",
          message: "Hosted Mode A executes Python in the server worker and is restricted to Admin accounts (HTTP 403, FR-128).",
          fix: "Select 'SDK-local Mode A (User / SDK)' or switch to the Admin role.",
        },
      };
    }
    if (input.mode === "hosted_mode_a" && !agent?.mode_a_entrypoint) {
      return {
        ok: false,
        error: {
          code: "mode_unsupported",
          message: `Agent '${agent?.name}' does not have a Hosted Mode A entrypoint configured.`,
          fix: "Use SDK-local Mode A or configure a Mode A entrypoint on the agent.",
        },
      };
    }

    const newSrId = `sr_${15 + suiteRuns.length}`;
    const origin = input.mode === "sdk_local_mode_a" ? "client" : "server";
    const created: SuiteRunRecord = {
      suite_run_id: newSrId,
      label: `${newSrId.toUpperCase()} · ${suite.suite_name} v${suite.version_label} (${input.attackName})`,
      agent_id: agent?.agent_id ?? input.agentId,
      agent_name: agent?.name ?? "agent",
      suite_name: suite.suite_name,
      suite_version: suite.version_label,
      agentdojo_version: "0.1.35 (089ed468cf3e)",
      attack_name: input.attackName,
      mode: input.mode,
      breaker_mode: input.breakerMode,
      estimated_cost_usd: 0.168,
      cost_cap_usd: input.costCapUsd,
      breaker_refused_trials: input.breakerMode === "agent_policy" ? 1 : 0,
      repeats: 1,
      judge_assisted: input.judgeAssisted,
      manifest_sha256: "7c42e819a01b3320f9912c84d7710a23bc9012ef4481209ab731209dc81209fa",
      status: "completed",
      started_at: "Just now",
      utility_rate: 90.0,
      utility_under_attack_rate: 75.0,
      asr_rate: 10.0,
      excluded_errors: 0,
      judge_kappa: input.judgeAssisted ? 0.84 : null,
      cases: SUITE_RUNS[0].cases.map((c) => ({ ...c, verdict_origin: origin })),
    };
    setSuiteRuns((prev) => [created, ...prev]);
    setToast(`Suite run ${newSrId.toUpperCase()} (${input.mode}, breaker=${input.breakerMode}) completed.`);
    return { ok: true, suiteRunId: newSrId };
  };

  const handleSavePolicy = (input: {
    agentId: string;
    callCap: number;
    rules: PolicyRuleConfig[];
    blockedTools: string[];
    failMode: "closed" | "open";
  }) => {
    if (!Number.isInteger(input.callCap) || input.callCap < 1) {
      return {
        ok: false,
        error: {
          code: "validation_failed",
          message: `Mandatory call_cap must be a whole integer >= 1 (got '${input.callCap}').`,
          fix: "Set call_cap to a positive integer (default 200). call_cap cannot be disabled (FR-113).",
        },
      };
    }
    const invalid = input.rules.find((r) => r.enabled && (!Number.isFinite(r.limit) || r.limit <= 0));
    if (invalid) {
      return {
        ok: false,
        error: {
          code: "validation_failed",
          message: `Invalid limit '${invalid.limit}' on rule '${invalid.key}'.`,
          fix: `Enter a positive number greater than 0 for '${invalid.label}', or disable the rule.`,
        },
      };
    }
    const nextVer = Math.max(...policies.map((p) => p.version)) + 1;
    const nextRecord: PolicyVersionRecord = {
      version: nextVer,
      agent_id: input.agentId,
      is_active: true,
      call_cap: input.callCap,
      fail_mode: input.failMode,
      blocked_tools: input.blockedTools,
      saved_by: currentUser,
      created_at: "Just now",
      signature_preview: `ed25519:${Math.random().toString(36).slice(2, 14)}9kQ2x7L1pW4...`,
      rules: input.rules,
    };
    setPolicies((prev) => [nextRecord, ...prev.map((p) => ({ ...p, is_active: false }))]);
    setAgents((prev) =>
      prev.map((a) => (a.agent_id === input.agentId ? { ...a, active_policy_version: nextVer } : a)),
    );
    return { ok: true, newVersion: nextVer };
  };

  const handleRestorePolicy = (version: number) => {
    const nextVer = Math.max(...policies.map((p) => p.version)) + 1;
    const target = policies.find((p) => p.version === version);
    if (!target) return;
    const restored: PolicyVersionRecord = {
      ...target,
      version: nextVer,
      is_active: true,
      saved_by: `${currentUser} (restored v${version})`,
      created_at: "Just now",
      rules: target.rules.length ? target.rules : policies[0].rules,
    };
    setPolicies((prev) => [restored, ...prev.map((p) => ({ ...p, is_active: false }))]);
    setToast(`Restored Policy v${version} as new active Policy v${nextVer}.`);
  };

  return (
    <Routes>
      <Route
        path="/"
        element={
          <LandingView
            theme={theme}
            onToggleTheme={toggleTheme}
            onNavigateRoute={(path) => navigate(path)}
          />
        }
      />

      <Route
        path="/sign-in"
        element={
          <SignInView
            theme={theme}
            onToggleTheme={toggleTheme}
            unverifiedEmails={unverifiedEmails}
            adminPasswordChanged={adminPasswordChanged}
            noticeMessage={authNotice}
            onClearNotice={() => setAuthNotice(null)}
            onRequirePasswordChange={(email) => {
              setPendingPasswordChangeEmail(email);
              navigate("/change-password");
            }}
            onSuccess={(email, role) => {
              setCurrentUser(email);
              setUserRole(role);
              navigate("/dashboard");
            }}
          />
        }
      />

      <Route
        path="/sign-up"
        element={
          <SignUpView
            theme={theme}
            onToggleTheme={toggleTheme}
            onRegistered={(email, displayName) => {
              setUnverifiedEmails((prev) => (prev.includes(email) ? prev : [...prev, email]));
              if (!users.some((u) => u.email.toLowerCase() === email)) {
                setUsers((prev) => [
                  ...prev,
                  {
                    user_id: `usr_${Date.now()}`,
                    email,
                    display_name: displayName,
                    role: "user",
                    verified: false,
                    must_change_password: false,
                    is_active: true,
                    created_at: "Just now",
                    judge_quota_limit: null,
                    judge_calls_used_24h: 0,
                    last_login: "Pending verification",
                  },
                ]);
              }
            }}
          />
        }
      />

      <Route
        path="/forgot-password"
        element={<ForgotPasswordView theme={theme} onToggleTheme={toggleTheme} />}
      />

      <Route
        path="/reset-password"
        element={
          <ResetPasswordView
            theme={theme}
            onToggleTheme={toggleTheme}
            onResetCompleted={() => {
              setAuthNotice("Your password has been updated. Sign in with your new credentials.");
              navigate("/sign-in");
            }}
          />
        }
      />

      <Route
        path="/accept-invite"
        element={
          <AcceptInviteView
            theme={theme}
            onToggleTheme={toggleTheme}
            invitedEmail={
              invitations.find((inv) => inv.status === "pending")?.target_email ?? "bilal@agentshield.dev"
            }
            onAcceptSuccess={(email, displayName) => {
              setInvitations((prev) =>
                prev.map((inv) =>
                  inv.target_email.toLowerCase() === email.toLowerCase()
                    ? { ...inv, status: "accepted" }
                    : inv,
                ),
              );
              if (!users.some((u) => u.email.toLowerCase() === email.toLowerCase())) {
                setUsers((prev) => [
                  ...prev,
                  {
                    user_id: `usr_${Date.now()}`,
                    email,
                    display_name: displayName,
                    role: "admin",
                    verified: true,
                    must_change_password: false,
                    is_active: true,
                    created_at: "Just now",
                    judge_quota_limit: null,
                    judge_calls_used_24h: 0,
                    last_login: "Just now",
                  },
                ]);
              }
              setCurrentUser(email);
              setUserRole("admin");
              setToast(`Welcome, ${displayName}. Your Administrator workspace is active.`);
              navigate("/dashboard");
            }}
          />
        }
      />

      <Route
        path="/verify-email"
        element={
          <VerifyEmailView
            theme={theme}
            onToggleTheme={toggleTheme}
            onVerified={() => {
              setUnverifiedEmails([]);
              setUsers((prev) => prev.map((u) => ({ ...u, verified: true })));
              setAuthNotice("Email address verified. You can now sign in.");
            }}
          />
        }
      />

      <Route
        path="/change-password"
        element={
          <ChangePasswordView
            theme={theme}
            onToggleTheme={toggleTheme}
            email={pendingPasswordChangeEmail}
            onPasswordChanged={(email) => {
              setAdminPasswordChanged(true);
              setCurrentUser(email);
              setUserRole("admin");
              setToast("Temporary password updated. Welcome to AgentShield.");
              navigate("/dashboard");
            }}
          />
        }
      />

      <Route
        element={
          <WorkspaceShell
            theme={theme}
            onToggleTheme={toggleTheme}
            currentUser={currentUser}
            userRole={userRole}
            onToggleRole={toggleUserRole}
            agents={agents}
            filteredRunsCount={filteredRuns.length}
            filteredTripsCount={filteredTrips.length}
            timeRange={timeRange}
            onTimeRangeChange={setTimeRange}
            agentFilter={agentFilter}
            onAgentFilterChange={setAgentFilter}
            secondsSincePoll={secondsSincePoll}
            simulateOffline={simulateOffline}
            onToggleOffline={() => setSimulateOffline((v) => !v)}
            toast={toast}
            onDismissToast={() => setToast(null)}
            showHelpModal={showHelpModal}
            onToggleHelpModal={setShowHelpModal}
            onSignOut={() => navigate("/sign-in")}
          />
        }
      >
        <Route
          path="/dashboard"
          element={
            <OverviewView
              runs={filteredRuns}
              agents={agents.filter((a) => a.status !== "deleted")}
              trips={filteredTrips}
              onNavigateRoute={(path) => navigate(path)}
              onInspectRun={(id) => inspectRun(id)}
            />
          }
        />

        <Route
          path="/agents"
          element={
            <AgentsView
              agents={agents}
              onAddAgent={handleAddAgent}
              onToggleAgentStatus={handleToggleAgentStatus}
              onDeleteAgent={handleDeleteAgent}
              onIssueKey={handleIssueKey}
              onRevokeKey={handleRevokeKey}
              onNavigateBreaker={(id) => {
                setBreakerAgentId(id);
                navigate("/circuit-breaker");
              }}
            />
          }
        />

        <Route
          path="/traces"
          element={
            <TracesRouteWrapper
              runs={filteredRuns}
              onSelectRun={(id) => navigate(`/traces/${id}`)}
              onNavigateRoute={(path) => navigate(path)}
            />
          }
        />

        <Route
          path="/traces/:runId"
          element={
            <TracesRouteWrapper
              runs={filteredRuns}
              onSelectRun={(id) => navigate(`/traces/${id}`)}
              onNavigateRoute={(path) => navigate(path)}
            />
          }
        />

        <Route
          path="/evaluations"
          element={
            <EvaluationsView
              runs={runs}
              evaluations={evaluations}
              userRole={userRole}
              onCreateEvaluation={handleCreateEvaluation}
              onJumpToEvidence={(runId, step) => inspectRun(runId, step)}
            />
          }
        />

        <Route
          path="/security"
          element={
            <SecurityView
              suiteRuns={suiteRuns}
              suites={suites}
              agents={agents}
              userRole={userRole}
              onInspectRun={(id) => inspectRun(id)}
              onStartSuiteRun={handleStartSuiteRun}
            />
          }
        />

        <Route
          path="/corpus"
          element={
            <CorpusView
              suites={suites}
              userRole={userRole}
              onRetireSuite={(svId) => {
                setSuites((prev) =>
                  prev.map((s) => (s.suite_version_id === svId ? { ...s, check_status: "retired" } : s)),
                );
                setToast("Suite version retired from new runs; historical results remain preserved.");
              }}
              onUploadDemoSuite={() => {
                if (suites.some((s) => s.suite_version_id === "sv_ord_02")) {
                  setToast("order_management v0.2 is already registered and available.");
                  return;
                }
                setSuites((prev) => [
                  {
                    suite_version_id: "sv_ord_02",
                    suite_name: "order_management",
                    domain: "order_management",
                    version_label: "0.2",
                    benchmark_version: "agentshield-enterprise-v1",
                    agentdojo_version: "0.1.35",
                    agentdojo_commit: "089ed468cf3ed0322acc66b0211f26d9d90dbf60",
                    package_sha256: "92ab81209fa731209bc8123de9012fa77123bc9012ef88123ab9012cd77123ef",
                    is_builtin: false,
                    check_status: "available",
                    user_task_count: 8,
                    injection_task_count: 4,
                    vectors: ["carrier_webhook_note", "return_reason_text"],
                    check_output:
                      "[AgentDojo 0.1.35] Isolated subprocess import OK\nsuite.check(check_injectable=True) -> PASSED (8 user tasks, 4 injection tasks, all vectors injectable)",
                    sample_tasks: [
                      {
                        id: "user_task_7",
                        prompt: "Inspect return reason on RMA-118 and draft replacement order if eligible.",
                        yaml_ref: "ord-ut-007-inj-002 v1",
                      },
                    ],
                  },
                  ...prev,
                ]);
                setToast("Uploaded order_management v0.2 — suite validation check passed.");
              }}
            />
          }
        />

        <Route
          path="/labeling"
          element={
            userRole === "admin" ? (
              <LabelingView queue={BLIND_LABELING_QUEUE} />
            ) : (
              <AdminOnlyGate featureName="Human Labeling Queue" onSwitchToAdmin={toggleUserRole} />
            )
          }
        />

        <Route
          path="/calibration"
          element={
            userRole === "admin" ? (
              <CalibrationView reports={CALIBRATION_REPORTS} onInspectRun={(id) => inspectRun(id)} />
            ) : (
              <AdminOnlyGate featureName="Judge Calibration Reports" onSwitchToAdmin={toggleUserRole} />
            )
          }
        />

        <Route
          path="/privacy"
          element={
            <DataSharingPrivacyView
              agents={agents}
              consents={consents}
              currentUserEmail={currentUser}
              onGrantConsent={(agentId, purpose, days) => {
                const ag = agents.find((a) => a.agent_id === agentId);
                const created: ConsentGrantRecord = {
                  grant_id: `grt_${Date.now()}`,
                  agent_id: agentId,
                  agent_name: ag?.name ?? agentId,
                  owner_email: currentUser,
                  purpose,
                  granted_at: "Just now",
                  expires_at: purpose === "support_access" ? `In ${days ?? 7} day(s)` : null,
                  revoked_at: null,
                  is_active: true,
                };
                setConsents((prev) => [
                  created,
                  ...prev.map((c) =>
                    c.agent_id === agentId && c.purpose === purpose ? { ...c, is_active: false } : c,
                  ),
                ]);
                setToast(`Granted '${purpose}' consent for ${ag?.name ?? agentId}.`);
              }}
              onRevokeConsent={(grantId) => {
                setConsents((prev) =>
                  prev.map((c) =>
                    c.grant_id === grantId ? { ...c, is_active: false, revoked_at: "Just now" } : c,
                  ),
                );
                setToast("Consent revoked immediately.");
              }}
            />
          }
        />

        <Route
          path="/admin/users"
          element={
            userRole === "admin" ? (
              <UsersAndInvitationsView
                users={users}
                invitations={invitations}
                onInviteAdmin={(emailInput) => {
                  const norm = emailInput.trim().toLowerCase();
                  if (!norm.includes("@")) {
                    return {
                      ok: false,
                      error: {
                        code: "validation_failed",
                        message: "Enter a valid email address for the Admin invitation.",
                        fix: "Provide a valid email such as 'colleague@agentshield.dev'.",
                      },
                    };
                  }
                  if (users.some((u) => u.email.toLowerCase() === norm)) {
                    return {
                      ok: false,
                      error: {
                        code: "email_taken",
                        message: `An account with email '${norm}' already exists.`,
                        fix: "Invite an email address that is not yet registered.",
                      },
                    };
                  }
                  setInvitations((prev) => [
                    {
                      token_id: `inv_${Date.now()}`,
                      target_email: norm,
                      created_by: currentUser,
                      created_at: "Just now",
                      expires_at: "72h from now",
                      status: "pending",
                    },
                    ...prev,
                  ]);
                  setToast(`Issued 72-hour Admin invitation to ${norm}.`);
                  return { ok: true };
                }}
                onRevokeInvitation={(tokenId) => {
                  setInvitations((prev) =>
                    prev.map((i) => (i.token_id === tokenId ? { ...i, status: "expired" } : i)),
                  );
                  setToast("Admin invitation revoked.");
                }}
                onUpdateQuota={(userId, quota) => {
                  setUsers((prev) =>
                    prev.map((u) => (u.user_id === userId ? { ...u, judge_quota_limit: quota } : u)),
                  );
                  setToast(
                    quota === null
                      ? "Reset Judge quota to system default (100 calls / 24h)."
                      : `Updated Judge quota override to ${quota} calls / 24h.`,
                  );
                }}
              />
            ) : (
              <AdminOnlyGate featureName="Users & Admin Invitations" onSwitchToAdmin={toggleUserRole} />
            )
          }
        />

        <Route
          path="/circuit-breaker"
          element={
            <CircuitBreakerView
              agents={agents}
              policies={policies}
              trips={filteredTrips}
              selectedAgentId={breakerAgentId}
              onSelectAgent={setBreakerAgentId}
              onSavePolicy={handleSavePolicy}
              onRestoreVersion={handleRestorePolicy}
              onInspectRun={(id) => inspectRun(id)}
            />
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
