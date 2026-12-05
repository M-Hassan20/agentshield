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
  RotateCcw,
  ArrowRight,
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
import { BrandLogo, Button, ThemeToggle } from "./components/ui";
import { Card } from "@/components/shadcn/card";
import { Button as ShadcnButton } from "@/components/shadcn/button";
import { cn } from "@/lib/utils";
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
import { AdminOverviewView, AgentsView, OverviewView } from "./views/OverviewAndAgents";
import { GuideView } from "./views/Guide";
import { AdminOnlyGate, DataSharingPrivacyView, UsersAndInvitationsView } from "./views/PrivacyAndAdmin";
import { EvaluationsView } from "./views/TracesAndEvals";
import { TraceDetailView, TracesIndexView } from "./views/TracesView";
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
  userOnly?: boolean;
}[] = [
  { path: "/dashboard", key: "dashboard", label: "Dashboard", icon: LayoutDashboard, group: "Observe" },
  { path: "/agents", key: "agents", label: "Agents", icon: Bot, userOnly: true },
  { path: "/traces", key: "traces", label: "Traces", icon: Activity, userOnly: true },
  { path: "/evaluations", key: "evaluations", label: "Evaluations", icon: Gauge, group: "Evaluate & Test", userOnly: true },
  { path: "/security", key: "security", label: "Security", icon: Shield, userOnly: true },
  { path: "/corpus", key: "corpus", label: "Corpus", icon: FlaskConical },
  { path: "/circuit-breaker", key: "breaker", label: "Circuit breaker", icon: LockKeyhole, group: "Govern & Privacy" },
  { path: "/privacy", key: "privacy", label: "Data sharing & privacy", icon: ShieldCheck },
  { path: "/labeling", key: "labeling", label: "Labeling", icon: Fingerprint, group: "Workspace administration", adminOnly: true },
  { path: "/calibration", key: "calibration", label: "Calibration", icon: Sparkles, adminOnly: true },
  { path: "/admin/users", key: "users", label: "Users & invitations", icon: Users, adminOnly: true },
];

function TracesRouteWrapper({
  runs,
  basePath = "/traces",
  onSelectRun,
  onNavigateRoute,
}: {
  runs: RunRecord[];
  basePath?: string;
  onSelectRun: (runId: string) => void;
  onNavigateRoute: (path: string) => void;
}) {
  const { runId } = useParams<{ runId?: string }>();
  const [searchParams] = useSearchParams();
  const stepParam = searchParams.get("step");
  const highlightedStep = stepParam ? Number(stepParam) : null;

  if (!runId) {
    return <TracesIndexView runs={runs} onSelectRun={onSelectRun} />;
  }

  return (
    <TraceDetailView
      runs={runs}
      runId={runId}
      highlightedStep={Number.isFinite(highlightedStep) ? highlightedStep : null}
      onSelectRun={onSelectRun}
      onBackToList={() => onNavigateRoute(basePath)}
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
  simulateOffline,
  onToggleOffline,
  toast,
  onDismissToast,
  showHelpModal,
  onToggleHelpModal,
  onSignOut,
  onResetDemo,
  walkthroughOpen,
  walkthroughStep,
  onStartWalkthrough,
  onCloseWalkthrough,
  onWalkthroughNext,
  onWalkthroughPrevious,
}: {
  theme: ThemeMode;
  onToggleTheme: () => void;
  currentUser: string;
  userRole: UserRole;
  onToggleRole: () => void;
  agents: AgentRecord[];
  filteredRunsCount: number;
  filteredTripsCount: number;
  simulateOffline: boolean;
  onToggleOffline: () => void;
  toast: string | null;
  onDismissToast: () => void;
  showHelpModal: boolean;
  onToggleHelpModal: (open: boolean) => void;
  onSignOut: () => void;
  onResetDemo: () => void;
  walkthroughOpen: boolean;
  walkthroughStep: number;
  onStartWalkthrough: () => void;
  onCloseWalkthrough: () => void;
  onWalkthroughNext: () => void;
  onWalkthroughPrevious: () => void;
}) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-30 flex w-[240px] flex-col border-r border-border bg-card px-3 py-3.5 transition-transform duration-200 max-md:-translate-x-full",
          mobileNavOpen && "max-md:translate-x-0 max-md:shadow-2xl",
        )}
        aria-label="Primary navigation"
      >
        <div className="flex items-center justify-between border-b border-border px-2 pb-3.5 mb-2">
          <Link to="/" title="Return to home page" onClick={() => setMobileNavOpen(false)}>
            <BrandLogo size={23} />
          </Link>
        </div>

        <nav className="flex flex-1 flex-col gap-0.5 overflow-y-auto">
          {NAV_ITEMS.filter((item) => (!item.adminOnly || userRole === "admin") && (!item.userOnly || userRole === "user")).map((item) => {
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
                {item.group && (
                  <div className="px-2.5 pb-1 pt-3 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                    {item.group}
                  </div>
                )}
                <NavLink
                  to={item.path}
                  onClick={() => setMobileNavOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      "flex h-8.5 w-full items-center gap-2.5 rounded-md px-2.5 text-[13.5px] transition-colors",
                      isActive
                        ? "bg-muted font-medium text-foreground"
                        : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
                    )
                  }
                >
                  <item.icon size={15} className="shrink-0" />
                  <span className="truncate">{item.label}</span>
                  {count !== undefined && (
                    <span className="ml-auto font-mono text-xs tabular-nums text-muted-foreground">
                      {count}
                    </span>
                  )}
                </NavLink>
              </div>
            );
          })}
        </nav>

        <div className="mt-2 flex flex-col gap-2 border-t border-border pt-3">
          <div className="flex items-center justify-between gap-2 px-1">
            <span className="truncate font-mono text-xs font-medium text-foreground" title={currentUser}>
              {currentUser}
            </span>
            <span className="text-[11px] font-medium capitalize text-muted-foreground">{userRole}</span>
          </div>

          <div className="flex items-center gap-1.5">
            <ShadcnButton
              variant="outline"
              size="sm"
              className="h-7 flex-1 text-xs"
              onClick={onToggleRole}
              title="Preview User vs Admin RBAC"
            >
              {userRole === "admin" ? "User view" : "Admin view"}
            </ShadcnButton>
            <ShadcnButton
              variant="ghost"
              size="icon"
              className="h-7 w-7"
              onClick={onResetDemo}
              title="Reset demo workspace"
              aria-label="Reset demo workspace"
            >
              <RotateCcw size={13} />
            </ShadcnButton>
            <ShadcnButton
              variant="ghost"
              size="icon"
              className="h-7 w-7"
              onClick={onSignOut}
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut size={13} />
            </ShadcnButton>
          </div>
        </div>
      </aside>

      {mobileNavOpen && (
        <button
          type="button"
          className="fixed inset-0 z-25 bg-black/50 md:hidden"
          aria-label="Close navigation"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      <div className="flex min-h-screen min-w-0 flex-1 flex-col md:ml-[240px]">
        <header className="sticky top-0 z-20 flex h-13 items-center justify-between gap-4 border-b border-border bg-card px-5">
          <div className="flex items-center gap-2">
            <ShadcnButton
              type="button"
              variant="ghost"
              size="icon"
              className="h-8 w-8 md:hidden"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
            >
              <Menu size={17} />
            </ShadcnButton>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              className="hidden items-center gap-2 rounded-md border border-border bg-background px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:text-foreground sm:inline-flex cursor-pointer"
              onClick={onToggleOffline}
              title="Toggle simulated backend connectivity state"
            >
              <span className={cn("tabular-nums", simulateOffline && "as-status-text-danger")}>
                {simulateOffline ? "Outage preview active" : "Demo workspace · sample data"}
              </span>
            </button>

            <ThemeToggle theme={theme} onToggle={onToggleTheme} />

            <ShadcnButton
              type="button"
              variant="ghost"
              size="icon"
              className="h-8 w-8"
              onClick={() => onToggleHelpModal(true)}
              aria-label="Workspace guide"
              title="AgentShield workspace guide"
            >
              <HelpCircle size={16} />
            </ShadcnButton>
          </div>
        </header>

        {simulateOffline && (
          <div className="px-6 pt-3">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-2.5 text-sm" role="status">
              <div className="flex items-center gap-2.5">
                <WifiOff size={15} style={{ color: "var(--icon-warning)" }} />
                <span className="text-muted-foreground">
                  <strong className="text-foreground">Simulated outage scenario.</strong> Cached views and out-of-band
                  enforcement continue while offline.
                </span>
              </div>
              <ShadcnButton variant="outline" size="sm" onClick={onToggleOffline}>
                End preview
              </ShadcnButton>
            </div>
          </div>
        )}

        {toast && (
          <div className="px-6 pt-3">
            <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-2.5 text-sm">
              <div className="flex items-center gap-2">
                <Check size={14} className="text-muted-foreground" />
                <span>{toast}</span>
              </div>
              <ShadcnButton
                type="button"
                variant="ghost"
                size="icon"
                className="h-7 w-7"
                onClick={onDismissToast}
                aria-label="Dismiss notice"
              >
                <X size={13} />
              </ShadcnButton>
            </div>
          </div>
        )}

        <Outlet />
      </div>

      {showHelpModal && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-5 backdrop-blur-[2px]"
          role="presentation"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) onToggleHelpModal(false);
          }}
        >
          <Card className="w-full max-w-xl overflow-hidden shadow-xl" role="dialog" aria-modal="true" aria-labelledby="help-title">
            <div className="flex items-start justify-between gap-4 border-b border-border px-5 py-4">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Workspace Guide</div>
                <h2 id="help-title" className="mt-1 text-lg font-semibold text-foreground">
                  Navigating AgentShield
                </h2>
              </div>
              <ShadcnButton
                type="button"
                variant="ghost"
                size="icon"
                className="h-8 w-8"
                onClick={() => onToggleHelpModal(false)}
                aria-label="Close help"
              >
                <X size={15} />
              </ShadcnButton>
            </div>
            <div className="flex flex-col gap-3 px-5 py-4 text-sm text-muted-foreground">
              <p className="m-0">
                AgentShield connects agent observability, structured evaluation, adversarial prompt-injection testing,
                and runtime circuit breakers across dedicated routes:
              </p>
              <ul className="m-0 flex flex-col gap-2 pl-5 text-xs leading-relaxed">
                <li>
                  <strong className="text-foreground">End-to-End Traceability:</strong> Select any{" "}
                  <code className="font-mono">run_…</code> chip from Dashboard, Evaluations, Security, or Circuit
                  Breaker to jump straight to its trace.
                </li>
                <li>
                  <strong className="text-foreground">Actionable Validation:</strong> Rejected inputs and workflow
                  guards explain the exact cause and corrective step.
                </li>
                <li>
                  <strong className="text-foreground">Out-of-Band Enforcement:</strong> Click the demo status button
                  in the top bar to preview offline resilience while breaker policies remain enforced.
                </li>
              </ul>
            </div>
            <div className="flex justify-end border-t border-border px-5 py-3">
              <ShadcnButton size="sm" onClick={() => onToggleHelpModal(false)}>
                Got it
              </ShadcnButton>
            </div>
          </Card>
        </div>
      )}

      {walkthroughOpen && (
        <WalkthroughModal
          steps={userRole === "admin" ? ADMIN_WALKTHROUGH_STEPS : WALKTHROUGH_STEPS}
          step={walkthroughStep}
          onClose={onCloseWalkthrough}
          onNext={onWalkthroughNext}
          onPrevious={onWalkthroughPrevious}
        />
      )}
    </div>
  );
}

const WALKTHROUGH_STEPS = [
  { title: "Start with the overview", path: "/dashboard", description: "See the sample workspace at a glance: agent activity, run health, and notable security events.", action: "View overview" },
  { title: "Meet the agent", path: "/agents", description: "The registry shows which agents are monitored and how they connect to their tools.", action: "Open agent registry" },
  { title: "Follow one run", path: "/traces", description: "A trace is the step-by-step record of one agent run, including model and tool activity.", action: "Inspect a trace" },
  { title: "See how it is challenged", path: "/security", description: "Security suites replay adversarial scenarios to show whether the agent resists unsafe instructions.", action: "View security results" },
  { title: "Finish with enforcement", path: "/circuit-breaker", description: "A circuit breaker applies runtime rules when a run crosses a safety or reliability threshold.", action: "View breaker policy" },
];

const ADMIN_WALKTHROUGH_STEPS = [
  { title: "Start with workspace operations", path: "/dashboard", description: "Review workspace access, test catalog readiness, and evaluation quality at a glance.", action: "Open admin overview" },
  { title: "Review the test catalog", path: "/corpus", description: "Inspect suite versions, validation results, and the tasks included in each suite.", action: "Open suite catalog" },
  { title: "Check evaluation quality", path: "/calibration", description: "Review calibration reports and see where additional labels or review are needed.", action: "Open calibration" },
  { title: "Review data access", path: "/privacy", description: "See which owners have granted temporary support access and when that access expires.", action: "Open privacy access" },
  { title: "Set workspace guardrails", path: "/circuit-breaker", description: "Configure the default policy used by agents that do not have their own policy.", action: "Open default policy" },
];

function WalkthroughModal({ steps, step, onClose, onNext, onPrevious }: { steps: { title: string; path: string; description: string; action: string }[]; step: number; onClose: () => void; onNext: () => void; onPrevious: () => void }) {
  const current = steps[step];
  const navigate = useNavigate();
  return (
    <div className="as-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="as-modal as-walkthrough-modal" role="dialog" aria-modal="true" aria-labelledby="walkthrough-title">
        <div className="as-card-header">
          <div><div className="t-eyebrow">Guided demo · Step {step + 1} of {steps.length}</div><h2 id="walkthrough-title" className="t-h2" style={{ marginTop: 5 }}>{current.title}</h2></div>
          <button type="button" className="as-icon-btn" onClick={onClose} aria-label="Close walkthrough"><X size={16} /></button>
        </div>
        <div className="as-card-body">
          <div className="as-walkthrough-progress" aria-label={`Step ${step + 1} of ${steps.length}`}>
            {steps.map((item, index) => <span key={item.path} className={index <= step ? "as-walkthrough-progress-active" : ""} />)}
          </div>
          <p className="t-body text-sec as-walkthrough-copy">{current.description}</p>
          <div className="as-demo-note"><strong>Sample workspace</strong><span>This walkthrough uses local demo data. No live agent or backend is connected.</span></div>
        </div>
        <div className="as-card-footer">
          <Button variant="ghost" size="md" onClick={onPrevious} disabled={step === 0}>Back</Button>
          <div style={{ display: "flex", gap: 8 }}>
            <Button variant="secondary" size="md" onClick={() => navigate(current.path)}>{current.action}</Button>
            <Button variant="primary" size="md" onClick={onNext}>{step === steps.length - 1 ? "Finish" : <>Next <ArrowRight size={15} /></>}</Button>
          </div>
        </div>
      </section>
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
    return "light";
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
  const [simulateOffline, setSimulateOffline] = useState<boolean>(false);
  const [walkthroughOpen, setWalkthroughOpen] = useState(false);
  const [walkthroughStep, setWalkthroughStep] = useState(0);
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

  const resetDemo = () => {
    setAgents(INITIAL_AGENTS);
    setEvaluations(INITIAL_EVALUATIONS);
    setSuiteRuns(SUITE_RUNS);
    setSuites(INITIAL_SUITES);
    setPolicies(INITIAL_POLICIES);
    setConsents(INITIAL_CONSENTS);
    setUsers(INITIAL_USERS);
    setInvitations(INITIAL_INVITATIONS);
    setUnverifiedEmails([]);
    setAdminPasswordChanged(false);
    setAuthNotice(null);
    setPendingPasswordChangeEmail("iammhassan1120@gmail.com");
    setBreakerAgentId(INITIAL_AGENTS[0].agent_id);
    setAgentFilter("all");
    setSimulateOffline(false);
    setUserRole("user");
    setCurrentUser("hassan@agentshield.dev");
    setToast("Demo reset to the original sample scenario.");
    navigate("/dashboard");
  };

  const filteredRuns = useMemo(() => {
    const allowedAgentIds = new Set(consents
      .filter((grant) => grant.purpose === "support_access" && grant.is_active && (!grant.expires_at || Date.parse(grant.expires_at) > Date.now()))
      .map((grant) => grant.agent_id));
    return runs.filter((r) => {
      if (userRole === "admin" && !allowedAgentIds.has(r.agent_id)) return false;
      if (agentFilter !== "all" && r.agent_id !== agentFilter) return false;
      return true;
    });
  }, [runs, agentFilter, userRole, consents]);

  const filteredTrips = useMemo(() => {
    return BREAKER_TRIPS.filter((t) => (agentFilter === "all" ? true : t.agent_id === agentFilter));
  }, [agentFilter]);

  const inspectRun = (runId: string, step?: number) => {
    const base = userRole === "admin" ? "/support/traces" : "/traces";
    navigate(step ? `${base}/${runId}?step=${step}` : `${base}/${runId}`);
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
    scope: "default" | "agent";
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
          message: `The per-run tool-call limit must be a whole number greater than zero (got '${input.callCap}').`,
          fix: "Enter a positive whole number for the per-run tool-call limit.",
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
    const relevantPolicies = policies.filter((p) => p.scope === input.scope && (input.scope === "default" || p.agent_id === input.agentId));
    const nextVer = Math.max(0, ...relevantPolicies.map((p) => p.version)) + 1;
    const nextRecord: PolicyVersionRecord = {
      version: nextVer,
      agent_id: input.scope === "default" ? "__default__" : input.agentId,
      scope: input.scope,
      is_active: true,
      call_cap: input.callCap,
      fail_mode: input.failMode,
      blocked_tools: input.blockedTools,
      saved_by: currentUser,
      created_at: "Just now",
      signature_preview: `ed25519:${Math.random().toString(36).slice(2, 14)}9kQ2x7L1pW4...`,
      rules: input.rules,
    };
    setPolicies((prev) => [nextRecord, ...prev.map((p) => ({ ...p, is_active: p.scope === input.scope && (input.scope === "default" || p.agent_id === input.agentId) ? false : p.is_active }))]);
    if (input.scope === "agent") {
      setAgents((prev) => prev.map((a) => (a.agent_id === input.agentId ? { ...a, active_policy_version: nextVer } : a)));
    } else {
      const customAgentIds = new Set(policies.filter((policy) => policy.scope === "agent" && policy.is_active).map((policy) => policy.agent_id));
      setAgents((prev) => prev.map((agent) => customAgentIds.has(agent.agent_id) ? agent : { ...agent, active_policy_version: nextVer }));
    }
    return { ok: true, newVersion: nextVer };
  };

  const handleRestorePolicy = (version: number, scope: "default" | "agent", agentId: string) => {
    const target = policies.find((p) => p.version === version && p.scope === scope && (scope === "default" || p.agent_id === agentId));
    if (!target) return;
    const relevantPolicies = policies.filter((p) => p.scope === scope && (scope === "default" || p.agent_id === agentId));
    const nextVer = Math.max(0, ...relevantPolicies.map((p) => p.version)) + 1;
    const restored: PolicyVersionRecord = {
      ...target,
      version: nextVer,
      agent_id: scope === "default" ? "__default__" : agentId,
      is_active: true,
      saved_by: `${currentUser} (restored v${version})`,
      created_at: "Just now",
      rules: target.rules.length
        ? target.rules
        : (relevantPolicies.find((policy) => policy.rules.length > 0)?.rules ?? policies.find((policy) => policy.scope === "default")?.rules ?? []),
    };
    setPolicies((prev) => [restored, ...prev.map((p) => ({ ...p, is_active: p.scope === scope && (scope === "default" || p.agent_id === agentId) ? false : p.is_active }))]);
    if (scope === "default") {
      const customAgentIds = new Set(policies.filter((policy) => policy.scope === "agent" && policy.is_active).map((policy) => policy.agent_id));
      setAgents((prev) => prev.map((agent) => customAgentIds.has(agent.agent_id) ? agent : { ...agent, active_policy_version: nextVer }));
    } else {
      setAgents((prev) => prev.map((agent) => agent.agent_id === agentId ? { ...agent, active_policy_version: nextVer } : agent));
    }
    setToast(`Restored Policy v${version} as new active Policy v${nextVer}.`);
  };

  const handleUseDefaultPolicy = (agentId: string) => {
    setPolicies((prev) => prev.map((policy) => policy.scope === "agent" && policy.agent_id === agentId ? { ...policy, is_active: false } : policy));
    const fallback = policies.find((policy) => policy.scope === "default" && policy.is_active);
    if (fallback) setAgents((prev) => prev.map((agent) => agent.agent_id === agentId ? { ...agent, active_policy_version: fallback.version } : agent));
    setToast("This agent now uses the workspace default policy.");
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

      <Route path="/docs" element={<GuideView onNavigate={(path) => navigate(path)} />} />
      <Route path="/guide" element={<Navigate to="/docs" replace />} />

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
            simulateOffline={simulateOffline}
            onToggleOffline={() => setSimulateOffline((v) => !v)}
            toast={toast}
            onDismissToast={() => setToast(null)}
            showHelpModal={showHelpModal}
            onToggleHelpModal={setShowHelpModal}
            onSignOut={() => navigate("/sign-in")}
            onResetDemo={resetDemo}
            walkthroughOpen={walkthroughOpen}
            walkthroughStep={walkthroughStep}
            onStartWalkthrough={() => { setWalkthroughStep(0); setWalkthroughOpen(true); }}
            onCloseWalkthrough={() => setWalkthroughOpen(false)}
            onWalkthroughNext={() => { const steps = userRole === "admin" ? ADMIN_WALKTHROUGH_STEPS : WALKTHROUGH_STEPS; if (walkthroughStep >= steps.length - 1) setWalkthroughOpen(false); else { const next = walkthroughStep + 1; setWalkthroughStep(next); navigate(steps[next].path); } }}
            onWalkthroughPrevious={() => { const steps = userRole === "admin" ? ADMIN_WALKTHROUGH_STEPS : WALKTHROUGH_STEPS; const prev = Math.max(0, walkthroughStep - 1); setWalkthroughStep(prev); navigate(steps[prev].path); }}
          />
        }
      >
        <Route
          path="/dashboard"
          element={
            userRole === "admin" ? <AdminOverviewView
              users={users}
              invitations={invitations}
              suites={suites}
              reports={CALIBRATION_REPORTS}
              onNavigateRoute={(path) => navigate(path)}
            /> : <OverviewView
              runs={filteredRuns}
              agents={agents.filter((a) => a.status !== "deleted")}
              trips={filteredTrips}
              onNavigateRoute={(path) => navigate(path)}
              onInspectRun={(id) => inspectRun(id)}
              onStartWalkthrough={() => { setWalkthroughStep(0); setWalkthroughOpen(true); }}
            />
          }
        />

        <Route
          path="/agents"
          element={
            userRole === "admin" ? <Navigate to="/dashboard" replace /> : <AgentsView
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
        path="/support/traces"
        element={userRole === "admin" ? <TracesRouteWrapper runs={filteredRuns} basePath="/support/traces" onSelectRun={(id) => navigate(`/support/traces/${id}`)} onNavigateRoute={(path) => navigate(path)} /> : <Navigate to="/dashboard" replace />}
      />
      <Route
        path="/support/traces/:runId"
        element={userRole === "admin" ? <TracesRouteWrapper runs={filteredRuns} basePath="/support/traces" onSelectRun={(id) => navigate(`/support/traces/${id}`)} onNavigateRoute={(path) => navigate(path)} /> : <Navigate to="/dashboard" replace />}
      />

      <Route
          path="/traces"
          element={
            userRole === "admin" ? <Navigate to="/dashboard" replace /> : <TracesRouteWrapper
              runs={filteredRuns}
              onSelectRun={(id) => navigate(`/traces/${id}`)}
              onNavigateRoute={(path) => navigate(path)}
            />
          }
        />

        <Route
          path="/traces/:runId"
          element={
            userRole === "admin" ? <Navigate to="/dashboard" replace /> : <TracesRouteWrapper
              runs={filteredRuns}
              onSelectRun={(id) => navigate(`/traces/${id}`)}
              onNavigateRoute={(path) => navigate(path)}
            />
          }
        />

        <Route
          path="/evaluations"
          element={
            userRole === "admin" ? <Navigate to="/dashboard" replace /> : <EvaluationsView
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
            userRole === "admin" ? <Navigate to="/dashboard" replace /> : <SecurityView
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
              consents={userRole === "admin" ? consents : consents.filter((grant) => grant.owner_email.toLowerCase() === currentUser.toLowerCase())}
              currentUserEmail={currentUser}
              userRole={userRole}
              onGrantConsent={(agentId, purpose, days) => {
                const ag = agents.find((a) => a.agent_id === agentId);
                const created: ConsentGrantRecord = {
                  grant_id: `grt_${Date.now()}`,
                  agent_id: agentId,
                  agent_name: ag?.name ?? agentId,
                  owner_email: currentUser,
                  purpose,
                  granted_at: "Just now",
                  expires_at: purpose === "support_access" ? new Date(Date.now() + (days ?? 7) * 86_400_000).toISOString() : null,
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
              onOpenAgentTraces={(agentId) => {
                setAgentFilter(agentId);
                navigate(userRole === "admin" ? "/support/traces" : "/traces");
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
              userRole={userRole}
              policies={userRole === "admin" ? policies.filter((policy) => policy.scope === "default") : policies.filter((policy) => policy.scope === "agent")}
              defaultPolicy={policies.find((policy) => policy.scope === "default" && policy.is_active) ?? policies.find((policy) => policy.scope === "default")!}
              trips={filteredTrips}
              selectedAgentId={breakerAgentId}
              onSelectAgent={setBreakerAgentId}
              onSavePolicy={handleSavePolicy}
              onRestoreVersion={handleRestorePolicy}
              onUseDefault={handleUseDefaultPolicy}
              onInspectRun={(id) => inspectRun(id)}
            />
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
