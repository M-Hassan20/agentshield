import React, { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  Check,
  Clock3,
  Database,
  LockKeyhole,
  MailPlus,
  ShieldCheck,
  ExternalLink,
  UserCheck,
  XCircle,
} from "lucide-react";
import type {
  AdminInvitationRecord,
  AgentRecord,
  ConsentGrantRecord,
  UserRole,
  WorkspaceUserRecord,
} from "../data/mockData";
import { Badge, Button, ErrorNotice, StatusBadge } from "../components/ui";

export function AdminOnlyGate({
  featureName,
  onSwitchToAdmin,
}: {
  featureName: string;
  onSwitchToAdmin: () => void;
}) {
  return (
    <div className="as-page">
      <section className="as-card" style={{ maxWidth: 620, margin: "32px auto" }}>
        <div className="as-card-header">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <LockKeyhole size={18} style={{ color: "var(--status-warning)" }} />
            <h1 className="t-h2">Administrator access required</h1>
          </div>
          <Badge variant="warning">HTTP 403 · forbidden</Badge>
        </div>
        <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <p className="t-body text-sec" style={{ margin: 0 }}>
            <strong>{featureName}</strong> is restricted to accounts with the <code className="mono">admin</code>{" "}
            role (SRS FR-116). Standard <code className="mono">user</code> accounts manage their own isolated agents,
            traces, evaluations, SDK-local security runs, and circuit breaker policies.
          </p>
          <div style={{ display: "flex", gap: 10, paddingTop: 4 }}>
            <Button variant="primary" size="md" onClick={onSwitchToAdmin}>
              Switch to Admin role (sandbox preview)
            </Button>
          </div>
        </div>
      </section>
    </div>
  );
}

/* Screen 10: Data Sharing & Privacy (SDS Fig. 50, FR-122, FR-123, FR-124) */
export function DataSharingPrivacyView({
  agents,
  consents,
  currentUserEmail,
  userRole,
  onGrantConsent,
  onRevokeConsent,
  onOpenAgentTraces,
}: {
  agents: AgentRecord[];
  consents: ConsentGrantRecord[];
  currentUserEmail: string;
  userRole: UserRole;
  onGrantConsent: (agentId: string, purpose: "support_access" | "research_contribution", days?: number) => void;
  onRevokeConsent: (grantId: string) => void;
  onOpenAgentTraces: (agentId: string) => void;
}) {
  const activeAgents = agents.filter((a) => a.status !== "deleted");
  const [supportDays, setSupportDays] = useState<Record<string, number>>({});
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);

  const remainingTime = (expiresAt: string | null) => {
    if (!expiresAt) return "No expiry set";
    const expiry = Date.parse(expiresAt);
    if (!Number.isFinite(expiry)) return expiresAt;
    const msLeft = expiry - now;
    if (msLeft <= 0) return "Expired";
    const hours = Math.floor(msLeft / 3_600_000);
    const days = Math.floor(hours / 24);
    const leftHours = hours % 24;
    return days > 0 ? `${days}d ${leftHours}h left` : `${Math.max(1, leftHours)}h left`;
  };

  const expiryDate = (expiresAt: string | null) => {
    if (!expiresAt) return "No expiry set";
    const date = new Date(expiresAt);
    return Number.isNaN(date.getTime())
      ? expiresAt
      : `${new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }).format(date)} UTC`;
  };

  const isCurrentGrant = (grant: ConsentGrantRecord) =>
    grant.is_active && (!grant.expires_at || Date.parse(grant.expires_at) > now);

  if (userRole === "admin") {
    const grants = consents.filter((grant) => grant.purpose === "support_access");
    return <div className="as-page">
      <div className="as-page-header"><div><div className="t-eyebrow">Workspace privacy</div><h1 className="t-h1" style={{ marginTop: 4 }}>Access shared with admins</h1><p className="t-body text-sec" style={{ margin: "4px 0 0", maxWidth: 720 }}>Review which agent owners have granted trace access, what it includes, and when it ends.</p></div><Badge variant="info">{grants.filter(isCurrentGrant).length} active grant{grants.filter(isCurrentGrant).length === 1 ? "" : "s"}</Badge></div>
      <section className="as-card">
        <div className="as-card-header"><div><h2 className="t-h3">Access grants</h2><p className="t-caption text-muted" style={{ margin: "4px 0 0" }}>Trace access is read-only and ends automatically. The owner can revoke it at any time.</p></div><ShieldCheck size={17} style={{ color: "var(--primary)" }} /></div>
        {grants.length === 0 ? <div className="as-card-body t-small text-sec">No users have shared trace access with an administrator.</div> : <div className="as-table-wrap"><table className="as-table"><thead><tr><th>Granted by</th><th>Agent</th><th>Permission</th><th>Granted</th><th>Ends</th><th>Time left</th><th>Access</th></tr></thead><tbody>{grants.map((grant) => {
          const current = isCurrentGrant(grant);
          const expired = grant.is_active && !current;
          return <tr key={grant.grant_id}>
            <td className="mono t-small">{grant.owner_email}</td>
            <td className="mono t-small">{grant.agent_name}</td>
            <td><Badge variant="info">Read-only traces &amp; events</Badge></td>
            <td className="t-caption text-muted">{grant.granted_at}</td>
            <td className="t-caption text-muted">{expiryDate(grant.expires_at)}</td>
            <td>{current ? <Badge variant="pass"><Clock3 size={12} /> {remainingTime(grant.expires_at)}</Badge> : <Badge variant="neutral">{expired ? "Expired" : "Revoked"}</Badge>}</td>
            <td>{current ? <Button variant="secondary" size="sm" onClick={() => onOpenAgentTraces(grant.agent_id)}>View traces <ExternalLink size={13} /></Button> : <span className="t-caption text-muted">Unavailable</span>}</td>
          </tr>;
        })}</tbody></table></div>}
      </section>
    </div>;
  }

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Your workspace settings</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Your data &amp; privacy
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Your agents, traces, evaluations, and credentials are private to{" "}
            <span className="mono">{currentUserEmail}</span> by default. Grant or revoke explicit per-agent
            access below.
          </p>
        </div>
      </div>

      <div className="as-grid-2">
        {/* Support Access Card */}
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <ShieldCheck size={16} style={{ color: "var(--primary)" }} />
                <h2 className="t-h3">Allow temporary support access</h2>
              </div>
              <p className="t-caption text-muted" style={{ margin: "4px 0 0" }}>
                Let an administrator view this agent’s traces to help investigate an issue. Access is read-only, expires automatically, and can be revoked at any time.
              </p>
            </div>
          </div>
          <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {activeAgents.map((agent) => {
              const activeGrant = consents.find(
                (g) => g.agent_id === agent.agent_id && g.purpose === "support_access" && isCurrentGrant(g),
              );
              const days = supportDays[agent.agent_id] ?? 7;

              return (
                <div
                  key={agent.agent_id}
                  style={{
                    padding: "12px 14px",
                    borderRadius: "var(--radius-control)",
                    backgroundColor: "var(--bg)",
                    border: "1px solid var(--border)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 12,
                    flexWrap: "wrap",
                  }}
                >
                  <div>
                    <div className="mono" style={{ fontWeight: 600 }}>
                      {agent.name}
                    </div>
                    <div className="t-caption text-muted">
                      {activeGrant
                        ? `Read-only trace access · ends ${expiryDate(activeGrant.expires_at)} (${remainingTime(activeGrant.expires_at)})`
                        : "Private — no administrator access is currently granted"}
                    </div>
                  </div>

                  {activeGrant ? (
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <Badge variant="pass">Admin access active</Badge>
                      <Button variant="danger" size="sm" onClick={() => onRevokeConsent(activeGrant.grant_id)}>
                        Revoke now
                      </Button>
                    </div>
                  ) : (
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <select
                        className="as-select"
                        style={{ width: "auto", height: 32 }}
                        value={days}
                        aria-label={`Support access duration for ${agent.name}`}
                        onChange={(e) =>
                          setSupportDays((prev) => ({ ...prev, [agent.agent_id]: Number(e.target.value) }))
                        }
                      >
                        <option value={1}>1 day</option>
                        <option value={7}>7 days (default)</option>
                        <option value={14}>14 days</option>
                      </select>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => onGrantConsent(agent.agent_id, "support_access", days)}
                      >
                        Grant read-only access
                      </Button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* Research Contribution Card */}
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Database size={16} style={{ color: "var(--primary)" }} />
                <h2 className="t-h3">Share redacted traces for research</h2>
              </div>
              <p className="t-caption text-muted" style={{ margin: "4px 0 0" }}>
                Optional and off by default. If enabled, future redacted traces may be used to improve evaluation quality. You can turn sharing off at any time.
              </p>
            </div>
          </div>
          <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {activeAgents.map((agent) => {
              const activeGrant = consents.find(
                (g) => g.agent_id === agent.agent_id && g.purpose === "research_contribution" && g.is_active,
              );

              return (
                <div
                  key={agent.agent_id}
                  style={{
                    padding: "12px 14px",
                    borderRadius: "var(--radius-control)",
                    backgroundColor: "var(--bg)",
                    border: "1px solid var(--border)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 12,
                  }}
                >
                  <div>
                    <div className="mono" style={{ fontWeight: 600 }}>
                      {agent.name}
                    </div>
                    <div className="t-caption text-muted">
                      {activeGrant
                        ? "Sharing is on — new redacted traces may be included"
                        : "Not sharing — this is the default"}
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={Boolean(activeGrant)}
                    aria-label={`Toggle research contribution for ${agent.name}`}
                    className="as-switch"
                    onClick={() => {
                      if (activeGrant) {
                        onRevokeConsent(activeGrant.grant_id);
                      } else {
                        onGrantConsent(agent.agent_id, "research_contribution");
                      }
                    }}
                  >
                    <span className="as-switch-thumb" />
                  </button>
                </div>
              );
            })}
          </div>
        </section>
      </div>

      <section className="as-card">
        <div className="as-card-header">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Activity size={16} style={{ color: "var(--primary)" }} />
            <h2 className="t-h3">Storage &amp; diagnostics</h2>
          </div>
          <Badge variant="info">Automatic deletion off</Badge>
        </div>
        <div className="as-card-body t-small text-sec" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <div>
            <strong>Service health:</strong> AgentShield may record event counts and processing times to monitor service health. These diagnostics do not include prompts, tool inputs, or model responses.
          </div>
          <div>
            <strong>Trace storage:</strong> Traces are not automatically deleted in this demo. If a retention period is introduced, items saved for an evaluation or security review will be protected from automatic deletion.
          </div>
        </div>
      </section>
    </div>
  );
}

/* Screen 11: Users & Invitations [Admin] (SDS Fig. 49, FR-116, FR-121, FR-127) */
export function UsersAndInvitationsView({
  users,
  invitations,
  onInviteAdmin,
  onRevokeInvitation,
  onUpdateQuota,
}: {
  users: WorkspaceUserRecord[];
  invitations: AdminInvitationRecord[];
  onInviteAdmin: (email: string) => { ok: boolean; error?: { code: string; message: string; fix: string } };
  onRevokeInvitation: (tokenId: string) => void;
  onUpdateQuota: (userId: string, quota: number | null) => void;
}) {
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteError, setInviteError] = useState<{ code: string; message: string; fix: string } | null>(null);
  const [quotaDrafts, setQuotaDrafts] = useState<Record<string, string>>({});

  const submitInvite = (e: React.FormEvent) => {
    e.preventDefault();
    const res = onInviteAdmin(inviteEmail);
    if (!res.ok && res.error) {
      setInviteError(res.error);
      return;
    }
    setInviteError(null);
    setInviteEmail("");
  };

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Admin Workspace Governance</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Users &amp; invitations
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Issue single-use 72-hour Admin invitations (FR-121) and manage per-user 24-hour Judge LLM call quotas
            (default 100 calls / 24h; Admins unlimited, FR-127).
          </p>
        </div>
      </div>

      {inviteError && (
        <ErrorNotice
          code={inviteError.code}
          message={inviteError.message}
          correctiveAction={inviteError.fix}
          onDismiss={() => setInviteError(null)}
        />
      )}

      <div className="as-split-main">
        {/* Workspace Accounts Table */}
        <section className="as-card">
          <div className="as-card-header">
            <div>
              <h2 className="t-h3">Workspace accounts ({users.length})</h2>
              <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                Self-service sign-up creates <code className="mono">user</code> accounts; <code className="mono">admin</code>{" "}
                accounts are created only via seed or Admin invite
              </p>
            </div>
          </div>
          <div className="as-table-wrap">
            <table className="as-table">
              <thead>
                <tr>
                  <th>Email &amp; Display Name</th>
                  <th>Role</th>
                  <th>Verified</th>
                  <th>Judge Quota (24h)</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const draftVal =
                    quotaDrafts[u.user_id] ?? (u.judge_quota_limit === null ? "" : String(u.judge_quota_limit));
                  return (
                    <tr key={u.user_id}>
                      <td>
                        <div className="mono" style={{ fontWeight: 600 }}>
                          {u.email}
                        </div>
                        <div className="t-caption text-muted">{u.display_name}</div>
                      </td>
                      <td>
                        <Badge variant={u.role === "admin" ? "info" : "neutral"}>{u.role}</Badge>
                      </td>
                      <td>
                        {u.verified ? (
                          <Badge variant="pass">
                            <UserCheck size={12} /> Verified
                          </Badge>
                        ) : (
                          <Badge variant="warning">Pending verify</Badge>
                        )}
                      </td>
                      <td>
                        {u.role === "admin" ? (
                          <span className="mono t-small text-muted">Unlimited (Admin)</span>
                        ) : (
                          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                            <input
                              type="number"
                              min={0}
                              placeholder="100 (default)"
                              className="as-input mono tabular"
                              style={{ width: 120, height: 30, padding: "0 8px" }}
                              value={draftVal}
                              aria-label={`Judge quota for ${u.email}`}
                              onChange={(e) =>
                                setQuotaDrafts((prev) => ({ ...prev, [u.user_id]: e.target.value }))
                              }
                            />
                            <Button
                              variant="secondary"
                              size="sm"
                              onClick={() => {
                                const trimmed = draftVal.trim();
                                onUpdateQuota(u.user_id, trimmed === "" ? null : Math.max(0, Number(trimmed)));
                              }}
                            >
                              <Check size={12} /> Save
                            </Button>
                            <span className="t-caption text-muted tabular">
                              ({u.judge_calls_used_24h} / {u.judge_quota_limit ?? 100} used)
                            </span>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        {/* Invite Admin & Pending Invitations */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <section className="as-card">
            <div className="as-card-header">
              <div>
                <h2 className="t-h3">Invite new Administrator</h2>
                <p className="t-caption text-muted" style={{ margin: "2px 0 0" }}>
                  Sends a single-use SHA-256 hashed invite token valid for 72 hours
                </p>
              </div>
            </div>
            <form onSubmit={submitInvite} className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="as-field">
                <label htmlFor="admin-inv-email" className="as-label">
                  Invitee email address
                </label>
                <input
                  id="admin-inv-email"
                  type="email"
                  className="as-input mono"
                  placeholder="colleague@agentshield.dev"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                />
              </div>
              <Button type="submit" variant="primary" size="md">
                <MailPlus size={15} /> Send Admin invitation
              </Button>
            </form>
          </section>

          <section className="as-card">
            <div className="as-card-header">
              <h2 className="t-h3">Admin invitations ({invitations.length})</h2>
            </div>
            <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {invitations.map((inv) => (
                <div
                  key={inv.token_id}
                  style={{
                    padding: "10px 12px",
                    borderRadius: "var(--radius-control)",
                    backgroundColor: "var(--bg)",
                    border: "1px solid var(--border)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                  }}
                >
                  <div>
                    <div className="mono t-small" style={{ fontWeight: 600 }}>
                      {inv.target_email}
                    </div>
                    <div className="t-caption text-muted">Expires: {inv.expires_at}</div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <StatusBadge status={inv.status === "pending" ? "queued" : inv.status === "accepted" ? "pass" : "retired"} />
                    {inv.status === "pending" && (
                      <Button variant="ghost" size="sm" onClick={() => onRevokeInvitation(inv.token_id)}>
                        <XCircle size={13} /> Revoke
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
