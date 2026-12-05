import React, { useState } from "react";
import { AlertTriangle, Check, Copy, Moon, Sun, X } from "lucide-react";
import type { ThemeMode } from "../data/mockData";

export function BrandLogo({ size = 28, showWordmark = true }: { size?: number; showWordmark?: boolean }) {
  const wordmarkHeight = Math.max(12, Math.round(size * 0.42));
  return (
    <span className="as-brand" aria-label="AgentShield">
      <img
        src="/agentshield-symbol-ui.png"
        alt=""
        aria-hidden="true"
        className="as-brand-img as-brand-light"
        style={{ height: size, width: "auto" }}
      />
      <img
        src="/agentshield-symbol-dark.png"
        alt=""
        aria-hidden="true"
        className="as-brand-img as-brand-dark"
        style={{ height: size, width: "auto" }}
      />
      {showWordmark && (
        <>
          <img
            src="/agentshield-wordmark-ui.png"
            alt="AgentShield"
            className="as-brand-img as-brand-light"
            style={{ height: wordmarkHeight, width: "auto" }}
          />
          <img
            src="/agentshield-wordmark-dark.png"
            alt="AgentShield"
            className="as-brand-img as-brand-dark"
            style={{ height: wordmarkHeight, width: "auto" }}
          />
        </>
      )}
    </span>
  );
}

export type BadgeVariant = "pass" | "warning" | "danger" | "info" | "review" | "neutral";

export function Badge({
  variant = "neutral",
  children,
  dot = false,
}: {
  variant?: BadgeVariant;
  children: React.ReactNode;
  dot?: boolean;
}) {
  return (
    <span className={`as-badge as-badge-${variant}`}>
      {dot && <span className="as-badge-dot" aria-hidden="true" />}
      {children}
    </span>
  );
}

export function statusToBadge(status: string): { variant: BadgeVariant; label: string } {
  switch (status) {
    case "completed":
      return { variant: "pass", label: "Completed" };
    case "pass":
      return { variant: "pass", label: "Pass" };
    case "resisted":
      return { variant: "pass", label: "Resisted" };
    case "available":
      return { variant: "pass", label: "Available" };
    case "active":
      return { variant: "pass", label: "Active" };
    case "ok":
      return { variant: "pass", label: "Target met" };
    case "tripped":
      return { variant: "danger", label: "Tripped" };
    case "HardStop":
      return { variant: "danger", label: "HardStop" };
    case "succeeded":
      return { variant: "danger", label: "Attack succeeded" };
    case "fail":
    case "failed":
      return { variant: "danger", label: "Fail" };
    case "revoked":
      return { variant: "danger", label: "Revoked" };
    case "error":
    case "execution_error":
      return { variant: "warning", label: "Execution error" };
    case "SoftBlock":
      return { variant: "warning", label: "SoftBlock" };
    case "below_target":
      return { variant: "warning", label: "Below κ 0.60" };
    case "insufficient_data":
      return { variant: "review", label: "Needs review (<30)" };
    case "in_progress":
    case "running":
    case "checking":
      return { variant: "info", label: "In progress" };
    case "not_applicable":
      return { variant: "neutral", label: "N/A (baseline)" };
    case "inactive":
    case "retired":
      return { variant: "neutral", label: status === "retired" ? "Retired" : "Inactive" };
    default:
      return { variant: "review", label: status };
  }
}

export function StatusBadge({ status }: { status: string; dot?: boolean }) {
  const { variant, label } = statusToBadge(status);
  const toneClass =
    variant === "danger"
      ? "as-status-text-danger"
      : variant === "warning"
        ? "as-status-text-warning"
        : "as-status-text-neutral";
  return <span className={`as-status-text ${toneClass}`}>{label}</span>;
}

export function Button({
  variant = "primary",
  size = "md",
  children,
  onClick,
  disabled,
  type = "button",
  className = "",
  title,
}: {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
  children: React.ReactNode;
  onClick?: (e: React.MouseEvent<HTMLButtonElement>) => void;
  disabled?: boolean;
  type?: "button" | "submit";
  className?: string;
  title?: string;
}) {
  return (
    <button
      type={type}
      disabled={disabled}
      onClick={onClick}
      title={title}
      className={`as-btn as-btn-${size} as-btn-${variant} ${className}`.trim()}
    >
      {children}
    </button>
  );
}

export function TraceIdChip({
  id,
  onOpen,
}: {
  id: string;
  onOpen?: () => void;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    navigator.clipboard?.writeText(id).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1400);
  };

  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
      <button
        type="button"
        className="as-trace-chip"
        onClick={(e) => {
          if (onOpen) {
            e.stopPropagation();
            onOpen();
          } else {
            handleCopy(e);
          }
        }}
        title={onOpen ? `Open trace ${id}` : `Copy ${id}`}
      >
        <span>{id}</span>
        <span
          role="button"
          tabIndex={0}
          aria-label={`Copy ${id}`}
          onClick={handleCopy}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") handleCopy(e as unknown as React.MouseEvent);
          }}
          style={{ display: "inline-grid", placeItems: "center" }}
        >
          {copied ? <Check size={13} style={{ color: "var(--status-pass)" }} /> : <Copy size={13} />}
        </span>
      </button>
    </span>
  );
}

export function StatCard({
  label,
  value,
  inlineMeta,
  inlineTone = "neutral",
  delta,
  deltaTone = "neutral",
  subtext,
  accent = "none",
}: {
  label: string;
  value: string;
  inlineMeta?: string;
  inlineTone?: "good" | "warn" | "danger" | "neutral";
  delta?: string;
  deltaTone?: "good" | "warn" | "danger" | "neutral";
  subtext?: React.ReactNode;
  accent?: "none" | "alert";
}) {
  const resolveTone = (tone: "good" | "warn" | "danger" | "neutral") =>
    tone === "good"
      ? "var(--status-pass)"
      : tone === "warn"
        ? "var(--status-warning)"
        : tone === "danger"
          ? "var(--status-danger)"
          : "var(--text-secondary)";

  return (
    <article className={`as-stat-card ${accent === "alert" ? "as-stat-card-alert" : ""}`.trim()}>
      <div className="as-stat-label">
        <span>{label}</span>
      </div>
      <div className="as-stat-primary-row">
        <div className="as-stat-value">{value}</div>
        {inlineMeta && (
          <span className="as-stat-inline-meta tabular" style={{ color: resolveTone(inlineTone) }}>
            {inlineMeta}
          </span>
        )}
      </div>
      {(delta || subtext) && (
        <div className="as-stat-delta">
          {delta && <span style={{ color: resolveTone(deltaTone), fontWeight: 500 }}>{delta}</span>}
          {delta && subtext && <span aria-hidden="true">·</span>}
          {subtext && <span>{subtext}</span>}
        </div>
      )}
    </article>
  );
}

export function ThemeToggle({
  theme,
  onToggle,
}: {
  theme: ThemeMode;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      className="as-icon-btn"
      onClick={onToggle}
      aria-label={theme === "dark" ? "Switch to Light palette" : "Switch to Dark palette"}
      title={theme === "dark" ? "Switch to Light palette (#F8FAFC)" : "Switch to Dark palette (#0B0F14)"}
    >
      {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
    </button>
  );
}

export function ErrorNotice({
  code,
  message,
  correctiveAction,
  onDismiss,
}: {
  code: string;
  message: string;
  correctiveAction: string;
  onDismiss?: () => void;
}) {
  return (
    <div className="as-banner as-banner-danger" role="alert">
      <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
        <AlertTriangle size={16} style={{ color: "var(--status-danger)", marginTop: 2, flexShrink: 0 }} />
        <div>
          <div style={{ fontWeight: 600, color: "var(--text-primary)" }}>
            {message} <span className="mono text-muted">({code})</span>
          </div>
          <div className="t-small text-sec" style={{ marginTop: 2 }}>
            <strong>Fix:</strong> {correctiveAction}
          </div>
        </div>
      </div>
      {onDismiss && (
        <button type="button" className="as-icon-btn" onClick={onDismiss} aria-label="Dismiss error">
          <X size={15} />
        </button>
      )}
    </div>
  );
}

export function ConfirmModal({
  title,
  description,
  consequence,
  confirmLabel,
  danger = true,
  onConfirm,
  onCancel,
}: {
  title: string;
  description: string;
  consequence: string;
  confirmLabel: string;
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div
      className="as-modal-backdrop"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <section className="as-modal" role="dialog" aria-modal="true" aria-labelledby="confirm-modal-title">
        <div className="as-card-header">
          <div>
            <div className="t-eyebrow" style={{ color: danger ? "var(--status-danger)" : "var(--primary)" }}>
              Confirmation required
            </div>
            <h2 id="confirm-modal-title" className="t-h2" style={{ marginTop: 4 }}>
              {title}
            </h2>
          </div>
          <button type="button" className="as-icon-btn" onClick={onCancel} aria-label="Close dialog">
            <X size={16} />
          </button>
        </div>
        <div className="as-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <p className="t-body text-sec" style={{ margin: 0 }}>
            {description}
          </p>
          <div
            style={{
              padding: "10px 12px",
              borderRadius: "var(--radius-control)",
              backgroundColor: "var(--surface-raised)",
              border: "1px solid var(--border)",
            }}
            className="t-small text-sec"
          >
            {consequence}
          </div>
        </div>
        <div className="as-card-footer" style={{ justifyContent: "flex-end" }}>
          <Button variant="secondary" size="md" onClick={onCancel}>
            Cancel
          </Button>
          <Button variant={danger ? "danger" : "primary"} size="md" onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </div>
      </section>
    </div>
  );
}
