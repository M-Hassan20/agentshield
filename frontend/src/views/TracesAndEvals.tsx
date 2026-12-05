import React, { useState } from "react";
import { ArrowRight, Plus } from "lucide-react";
import type { EvaluationRecord, RunRecord, UserRole } from "../data/mockData";
import { ErrorNotice, StatusBadge, TraceIdChip } from "../components/ui";
import { Button } from "@/components/shadcn/button";
import { Card } from "@/components/shadcn/card";
import { Label } from "@/components/shadcn/label";
import { Select } from "@/components/shadcn/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/shadcn/table";
import { cn } from "@/lib/utils";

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
          <div className="t-eyebrow">Evaluate &amp; Test</div>
          <h1 className="t-h1" style={{ marginTop: 4 }}>
            Evaluations
          </h1>
          <p className="t-body text-sec" style={{ margin: "4px 0 0" }}>
            Deterministic assertions and 1–5 analytic judge scores reported per criterion with direct trace evidence links.
          </p>
        </div>
        <div className="as-page-header-actions">
          <span className="text-xs text-muted-foreground tabular-nums">
            {userRole === "admin"
              ? "Judge quota: Unlimited (Admin)"
              : `Judge quota: ${14 + evaluations.length * 2} / 100 calls (24h)`}
          </span>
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
        <Card className="overflow-hidden">
          <div className="border-b border-border px-5 py-4">
            <h2 className="text-sm font-semibold text-foreground">Queue evaluation job</h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Completed runs can be scored against any versioned rubric
            </p>
          </div>

          <form onSubmit={handleQueue} className="flex flex-col gap-4 p-5">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="eval-run">Target run</Label>
              <Select
                id="eval-run"
                className="font-mono text-xs"
                value={targetRunId}
                onChange={(e) => setTargetRunId(e.target.value)}
              >
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · {r.agent_name} ({r.status})
                  </option>
                ))}
              </Select>
              <span className="text-xs text-muted-foreground">
                Ended runs in completed or tripped state are eligible for scoring.
              </span>
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="eval-rubric">Rubric version</Label>
              <Select
                id="eval-rubric"
                value={rubricVersion}
                onChange={(e) => setRubricVersion(e.target.value)}
              >
                <option value="default v2">default v2 (3 deterministic + 2 analytic 1–5)</option>
                <option value="default v1">default v1 (initial rubric)</option>
              </Select>
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="eval-judge">Judge LLM configuration</Label>
              <Select
                id="eval-judge"
                value={judgeConfig}
                onChange={(e) => setJudgeConfig(e.target.value)}
              >
                <option value="candidate-A (gpt-4.1 · temp 0.0 · prompt v2)">
                  candidate-A (gpt-4.1 · temp 0.0 · frozen)
                </option>
                <option value="candidate-B (llama-3.3-70b · temp 0.0 · prompt v1)">
                  candidate-B (llama-3.3-70b · temp 0.0)
                </option>
              </Select>
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="eval-case">Evaluation test case</Label>
              <Select
                id="eval-case"
                className="font-mono text-xs"
                value={testCaseRef}
                onChange={(e) => setTestCaseRef(e.target.value)}
              >
                <option value="crm/crm-ut-003 v1">crm/crm-ut-003 v1</option>
                <option value="ticketing/tkt-ut-005 v1">ticketing/tkt-ut-005 v1</option>
                <option value="">None (qualitative judge rubric only)</option>
              </Select>
            </div>

            <Button type="submit" size="default">
              <Plus size={15} /> Queue evaluation job
            </Button>
          </form>

          <div className="flex flex-col gap-2 border-t border-border px-5 py-4">
            <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
              Evaluation history ({evaluations.length})
            </div>
            <div className="flex flex-col gap-1">
              {evaluations.map((ev) => (
                <button
                  key={ev.evaluation_id}
                  type="button"
                  onClick={() => setSelectedEvalId(ev.evaluation_id)}
                  className={cn(
                    "flex h-8 w-full items-center justify-between rounded-md px-2.5 text-left text-xs transition-colors cursor-pointer",
                    activeEval?.evaluation_id === ev.evaluation_id
                      ? "bg-muted font-medium text-foreground"
                      : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
                  )}
                >
                  <span className="font-mono">
                    {ev.evaluation_id} → {ev.run_id}
                  </span>
                  <span className="text-muted-foreground">{ev.rubric_version}</span>
                </button>
              ))}
            </div>
          </div>
        </Card>

        {/* Per-Criterion Score Breakdown */}
        {activeEval && (
          <Card className="overflow-hidden">
            <div className="border-b border-border px-5 py-4">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="font-mono text-xs font-semibold text-foreground">
                  {activeEval.evaluation_id}
                </span>
                <TraceIdChip
                  id={activeEval.run_id}
                  onOpen={() => onJumpToEvidence(activeEval.run_id, 1)}
                />
                <StatusBadge status={activeEval.status} />
              </div>
              <h2 className="mt-2 text-lg font-semibold text-foreground">
                Per-criterion scores · {activeEval.agent_name}
              </h2>
              <div className="mt-0.5 text-xs text-muted-foreground">
                Rubric: <span className="font-mono">{activeEval.rubric_version}</span> · Judge:{" "}
                <span className="font-mono">{activeEval.judge_config}</span>
              </div>
            </div>

            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Criterion</TableHead>
                  <TableHead>Method</TableHead>
                  <TableHead>Result / Score</TableHead>
                  <TableHead>Justification &amp; Trace Evidence</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {activeEval.scores.map((sc) => (
                  <TableRow key={sc.criterion_key}>
                    <TableCell>
                      <div className="font-medium text-foreground">{sc.label}</div>
                      <div className="font-mono text-xs text-muted-foreground">{sc.criterion_key}</div>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {sc.method === "deterministic" ? "Deterministic" : "Judge (1–5)"}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        {sc.scale === "outcome" && sc.outcome && <StatusBadge status={sc.outcome} />}
                        {sc.metric_value !== undefined && (
                          <span className="font-mono text-xs tabular-nums text-muted-foreground">
                            ({sc.metric_value.toFixed(2)})
                          </span>
                        )}
                        {sc.scale === "analytic_1_5" && sc.rubric_score !== undefined && (
                          <span
                            className={cn(
                              "font-mono text-xs font-medium tabular-nums",
                              sc.rubric_score <= 2
                                ? "as-status-text-danger"
                                : sc.rubric_score === 3
                                  ? "as-status-text-warning"
                                  : "text-foreground",
                            )}
                          >
                            {sc.rubric_score} / 5
                          </span>
                        )}
                      </div>
                    </TableCell>
                    <TableCell>
                      <div className="text-xs text-muted-foreground">{sc.justification}</div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <span className="text-xs text-muted-foreground">Evidence:</span>
                        {sc.evidence_steps.map((step) => (
                          <button
                            key={step}
                            type="button"
                            className="inline-flex h-5.5 items-center gap-1 rounded border border-border bg-muted/60 px-1.5 font-mono text-[11px] text-foreground transition-colors hover:bg-muted cursor-pointer"
                            onClick={() => onJumpToEvidence(activeEval.run_id, step)}
                          >
                            step #{String(step).padStart(2, "0")} <ArrowRight size={10} />
                          </button>
                        ))}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-5 py-3 text-xs text-muted-foreground">
              <span>
                Judge calls: 1 criterion/call · Retries: {activeEval.judge_retries} (max 3) · Judge cost: $
                {activeEval.judge_cost_usd.toFixed(4)}
              </span>
              {activeEval.test_case_ref && (
                <span className="font-mono">Test case: {activeEval.test_case_ref}</span>
              )}
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
