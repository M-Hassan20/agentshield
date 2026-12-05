import React, { useState } from "react";
import { AlertTriangle, Check, Copy, Moon, Sun, X } from "lucide-react";
import type { ThemeMode } from "../data/mockData";
import { Button as ShadcnButton } from "@/components/shadcn/button";
import { Card } from "@/components/shadcn/card";
import { cn } from "@/lib/utils";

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

/**
 * Restrained inline label (no colorful pills):
 * - danger -> light red text
 * - warning -> very light orange text
 * - pass / info / review / neutral -> normal neutral text
 */
export function Badge({
  variant = "neutral",
  children,
}: {
  variant?: BadgeVariant;
  children: React.ReactNode;
  dot?: boolean;
}) {
  const toneClass =
    variant === "danger"
      ? "as-status-text-danger"
      : variant === "warning"
        ? "as-status-text-warning"
        : "as-status-text-neutral";
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap", toneClass)}>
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
  const mappedVariant =
    variant === "primary"
      ? "default"
      : variant === "secondary"
        ? "outline"
        : variant === "danger"
          ? "destructive"
          : "ghost";
  const mappedSize = size === "sm" ? "sm" : "default";

  return (
    <ShadcnButton
      type={type}
      variant={mappedVariant}
      size={mappedSize}
      disabled={disabled}
      onClick={onClick}
      title={title}
      className={cn(className.includes("as-btn-block") && "w-full h-10", className)}
    >
      {children}
    </ShadcnButton>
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
    <span className="inline-flex items-center">
      <button
        type="button"
        className="inline-flex h-6.5 items-center gap-1.5 rounded-md border border-border bg-muted/60 px-2 font-mono text-xs text-foreground transition-colors hover:bg-muted cursor-pointer"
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
          className="inline-grid place-items-center text-muted-foreground hover:text-foreground"
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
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
    tone === "danger"
      ? "var(--tone-danger-text)"
      : tone === "warn"
        ? "var(--tone-warning-text)"
        : "var(--text-secondary)";

  return (
    <Card className="flex flex-col gap-1.5 p-4">
      <div className="text-xs font-medium text-muted-foreground">{label}</div>
      <div className="flex items-baseline gap-2">
        <div className="text-2xl font-semibold tracking-tight tabular-nums text-foreground">{value}</div>
        {inlineMeta && (
          <span className="text-xs font-medium tabular-nums" style={{ color: resolveTone(inlineTone) }}>
            {inlineMeta}
          </span>
        )}
      </div>
      {(delta || subtext) && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
          {delta && (
            <span className="font-medium" style={{ color: resolveTone(deltaTone) }}>
              {delta}
            </span>
          )}
          {delta && subtext && <span aria-hidden="true">·</span>}
          {subtext && <span>{subtext}</span>}
        </div>
      )}
    </Card>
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
    <ShadcnButton
      type="button"
      variant="ghost"
      size="icon"
      className="h-8 w-8"
      onClick={onToggle}
      aria-label={theme === "dark" ? "Switch to Light palette" : "Switch to Dark palette"}
      title={theme === "dark" ? "Switch to Light theme" : "Switch to Dark theme"}
    >
      {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
    </ShadcnButton>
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
    <div
      className="flex items-start justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3 text-sm"
      role="alert"
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle size={16} className="mt-0.5 shrink-0" style={{ color: "var(--icon-danger)" }} />
        <div>
          <div className="font-medium" style={{ color: "var(--tone-danger-text)" }}>
            {message} <span className="font-mono text-xs text-muted-foreground">({code})</span>
          </div>
          <div className="mt-0.5 text-xs text-muted-foreground">
            <strong className="text-foreground">Fix:</strong> {correctiveAction}
          </div>
        </div>
      </div>
      {onDismiss && (
        <ShadcnButton type="button" variant="ghost" size="icon" className="h-7 w-7" onClick={onDismiss} aria-label="Dismiss error">
          <X size={14} />
        </ShadcnButton>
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
      className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-5 backdrop-blur-[2px]"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <Card className="w-full max-w-lg overflow-hidden shadow-xl" role="dialog" aria-modal="true" aria-labelledby="confirm-modal-title">
        <div className="flex items-start justify-between gap-4 border-b border-border px-5 py-4">
          <div>
            <div
              className="text-xs font-semibold uppercase tracking-wider"
              style={{ color: danger ? "var(--tone-danger-text)" : "var(--text-muted)" }}
            >
              Confirmation required
            </div>
            <h2 id="confirm-modal-title" className="mt-1 text-lg font-semibold text-foreground">
              {title}
            </h2>
          </div>
          <ShadcnButton type="button" variant="ghost" size="icon" className="h-8 w-8" onClick={onCancel} aria-label="Close dialog">
            <X size={15} />
          </ShadcnButton>
        </div>
        <div className="flex flex-col gap-3 px-5 py-4">
          <p className="text-sm text-muted-foreground">{description}</p>
          <div className="rounded-md border border-border bg-muted/50 px-3 py-2.5 text-xs text-muted-foreground">
            {consequence}
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 border-t border-border px-5 py-3">
          <ShadcnButton variant="outline" size="sm" onClick={onCancel}>
            Cancel
          </ShadcnButton>
          <ShadcnButton variant={danger ? "destructive" : "default"} size="sm" onClick={onConfirm}>
            {confirmLabel}
          </ShadcnButton>
        </div>
      </Card>
    </div>
  );
}
