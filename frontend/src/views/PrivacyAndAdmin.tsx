import React, { useState } from "react";
import {
  Activity,
  Check,
  Database,
  LockKeyhole,
  MailPlus,
  ShieldCheck,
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
  onGrantConsent,
  onRevokeConsent,
}: {
  agents: AgentRecord[];
  consents: ConsentGrantRecord[];
  currentUserEmail: string;
  onGrantConsent: (agentId: string, purpose: "support_access" | "research_contribution", days?: number) => void;
  onRevokeConsent: (grantId: string) => void;
}) {
  const activeAgents = agents.filter((a) => a.status !== "deleted");
  const [supportDays, setSupportDays] = useState<Record<string, number>>({});

  return (
    <div className="as-page">
      <div className="as-page-header">
        <div>
          <div className="t-eyebrow">Tenant Isolation &amp; Explicit Consents</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Data sharing &amp; privacy
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Your agents, traces, evaluations, and credentials are private to{" "}
            <span className="mono">{currentUserEmail}</span> by default (BR-09). Grant or revoke explicit per-agent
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
                <h2 className="t-h3">Temporary Admin support access</h2>
              </div>
              <p className="t-caption text-muted" style={{ margin: "4px 0 0" }}>
                Grants read-only trace inspection to Admins (default 7 days). Every Admin view is recorded in your
                agent&apos;s audit log; revocation takes effect immediately (FR-122).
              </p>
            </div>
          </div>
          <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {activeAgents.map((agent) => {
              const activeGrant = consents.find(
                (g) => g.agent_id === agent.agent_id && g.purpose === "support_access" && g.is_active,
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
                        ? `Active until ${activeGrant.expires_at ?? "revoked"}`
                        : "Private — Admins cannot view runs or payloads (HTTP 404)"}
                    </div>
                  </div>

                  {activeGrant ? (
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <Badge variant="pass">Support granted</Badge>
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
                <h2 className="t-h3">Research &amp; calibration contribution</h2>
              </div>
              <p className="t-caption text-muted" style={{ margin: "4px 0 0" }}>
                Off by default. When enabled, newly ingested redacted runs are copied to the isolated{" "}
                <code className="mono">research.*</code> PostgreSQL schema for judge calibration (FR-123).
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
                        ? "Contributing redacted traces (revoking stops future copies; prior copies remain)"
                        : "Opted out (default)"}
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

      {/* Pipeline Diagnostics & Retention Disclosure */}
      <section className="as-card">
        <div className="as-card-header">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Activity size={16} style={{ color: "var(--primary)" }} />
            <h2 className="t-h3">Operational telemetry &amp; retention disclosure</h2>
          </div>
          <Badge variant="info">RETENTION_DAYS = 0 (disabled by default)</Badge>
        </div>
        <div className="as-card-body t-small text-sec" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <div>
            <strong>Pipeline diagnostics (FR-124):</strong> AgentShield records aggregate batch counts (
            <code className="mono">batch_size</code>, <code className="mono">stored_count</code>,{" "}
            <code className="mono">duplicate_count</code>, <code className="mono">invalid_count</code>,{" "}
            <code className="mono">dropped_count</code>, and <code className="mono">latency_ms</code>) for operational
            health monitoring. Diagnostic records never store prompts, tool arguments, or model responses.
          </div>
          <div>
            <strong>Retention &amp; pinning (FR-038):</strong> Automatic trace deletion is disabled by default (
            <code className="mono">RETENTION_DAYS=0</code>). When an operator configures a retention window, pinned runs
            and runs referenced by evaluations, security suite cases, or calibration sets are never deleted.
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
