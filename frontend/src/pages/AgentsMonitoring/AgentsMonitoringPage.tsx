import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  ArrowDown,
  ArrowRight,
  Cpu,
  Database,
  FileText,
  Pause,
  Play,
  RotateCcw,
  Terminal,
  Radio,
} from 'lucide-react';
import { useAppData } from '../../context/AppDataContext';
import { initialActivityLogs, initialWorkflowStages } from '../../data/mockAgents';
import type { ActivityLog, WorkflowStage, WorkflowStageStatus } from '../../types';
import { formatDuration } from '../../utils/formatters';

function getStageStatusStyles(status: WorkflowStageStatus) {
  switch (status) {
    case 'Completed':
      return {
        border: 'border-[var(--success-border)] bg-[var(--success-bg)]',
        badge: 'bg-[var(--success-bg)] text-[var(--success-fg)]',
        dot: 'bg-[var(--success-solid)]',
      };
    case 'Currently Running':
      return {
        border: 'border-[var(--info-solid)] bg-[var(--info-bg)] ring-2 ring-[var(--info-solid)]/20',
        badge: 'bg-[var(--primary-500)] text-white',
        dot: 'bg-[var(--info-border)] animate-pulse',
      };
    case 'Failed':
      return {
        border: 'border-[var(--danger-border)] bg-[var(--danger-bg)]',
        badge: 'bg-[var(--danger-bg)] text-[var(--danger-fg)]',
        dot: 'bg-[var(--danger-solid)]',
      };
    default:
      return {
        border: 'border-[var(--border-subtle)] bg-[var(--surface-page)]',
        badge: 'bg-[var(--surface-muted)] text-[var(--text-600)]',
        dot: 'bg-[var(--text-400)]',
      };
  }
}

export const AgentsMonitoringPage: React.FC = () => {
  const { calls } = useAppData();

  const [stages, setStages] = useState<WorkflowStage[]>(initialWorkflowStages);
  const [logs, setLogs] = useState<ActivityLog[]>(initialActivityLogs);
  const [simRunning, setSimRunning] = useState(true);
  const [elapsedSec, setElapsedSec] = useState(18);
  const [selectedStageId, setSelectedStageId] = useState<string>('stage-8');

  // Consistent counts from centralized dataset
  const stats = useMemo(() => {
    const processingCalls = calls.filter((c) => c.status === 'Processing');
    const pendingCalls = calls.filter((c) => c.status === 'Pending');
    const completedCalls = calls.filter((c) => c.status === 'Completed');
    const failedCalls = calls.filter((c) => c.status === 'Failed');

    const withDuration = completedCalls.filter((c) => c.processingDurationSeconds);
    const avgProcSec =
      withDuration.length > 0
        ? Math.round(
            (withDuration.reduce((s, c) => s + (c.processingDurationSeconds ?? 0), 0) /
              withDuration.length) *
              10
          ) / 10
        : 18.4;

    return {
      inQueueTotal: pendingCalls.length + processingCalls.length,
      pendingCount: pendingCalls.length,
      processingCount: processingCalls.length,
      completedCount: completedCalls.length,
      failedCount: failedCalls.length,
      avgProcSec,
      activeCall: processingCalls[0] ?? null,
      pendingCalls,
    };
  }, [calls]);

  // Progress calculation from stages
  const progressPercent = useMemo(() => {
    const completed = stages.filter((s) => s.status === 'Completed').length;
    const running = stages.filter((s) => s.status === 'Currently Running').length;
    return Math.min(100, Math.round(((completed + running * 0.5) / stages.length) * 100));
  }, [stages]);

  const currentStageLabel = useMemo(() => {
    const running = stages.filter((s) => s.status === 'Currently Running');
    if (running.length > 0) return running.map((r) => r.name).join(' & ');
    return 'All Stages Completed';
  }, [stages]);

  // Controlled simulation timer
  useEffect(() => {
    if (!simRunning) return;

    const timer = setInterval(() => {
      setElapsedSec((prev) => prev + 1);

      setStages((prevStages) => {
        const runningIndices = prevStages
          .map((s, idx) => (s.status === 'Currently Running' ? idx : -1))
          .filter((idx) => idx !== -1);

        // Advance every 4 seconds of elapsed time
        if (runningIndices.length === 0) {
          return initialWorkflowStages;
        }

        return prevStages;
      });
    }, 1000);

    return () => clearInterval(timer);
  }, [simRunning]);

  // Step-by-step stage advancement every 4.5s when simulation is active
  useEffect(() => {
    if (!simRunning) return;
    const stepTimer = setInterval(() => {
      setStages((prev) => {
        const next = prev.map((s) => ({ ...s }));
        const s8 = next.find((s) => s.id === 'stage-8');
        const s9 = next.find((s) => s.id === 'stage-9');
        const s10 = next.find((s) => s.id === 'stage-10');
        const s11 = next.find((s) => s.id === 'stage-11');
        const s12 = next.find((s) => s.id === 'stage-12');
        const s13 = next.find((s) => s.id === 'stage-13');
        const s14 = next.find((s) => s.id === 'stage-14');

        const nowTime = new Date().toTimeString().slice(0, 8);
        const activeId = stats.activeCall?.id ?? 'CALL-9064';

        if (s8?.status === 'Currently Running' || s9?.status === 'Currently Running') {
          if (s8) s8.status = 'Completed';
          if (s9) s9.status = 'Completed';
          if (s10) s10.status = 'Currently Running';
          setLogs((l) => [
            {
              id: `LOG-${Date.now()}`,
              timestamp: nowTime,
              callId: activeId,
              stage: 'Deterministic Score Engine',
              message: 'Sentiment & Ticket Validation completed. Running Python rule weights.',
              level: 'info',
            },
            ...l.slice(0, 14),
          ]);
        } else if (s10?.status === 'Currently Running') {
          s10.status = 'Completed';
          if (s11) s11.status = 'Currently Running';
          setLogs((l) => [
            {
              id: `LOG-${Date.now()}`,
              timestamp: nowTime,
              callId: activeId,
              stage: 'Evaluation Results Store',
              message: 'Score computed (88%). Persisting findings and evidence to store.',
              level: 'success',
            },
            ...l.slice(0, 14),
          ]);
        } else if (s11?.status === 'Currently Running') {
          s11.status = 'Completed';
          if (s12) s12.status = 'Currently Running';
        } else if (s12?.status === 'Currently Running') {
          s12.status = 'Completed';
          if (s13) s13.status = 'Currently Running';
        } else if (s13?.status === 'Currently Running') {
          s13.status = 'Completed';
          if (s14) s14.status = 'Currently Running';
          setLogs((l) => [
            {
              id: `LOG-${Date.now()}`,
              timestamp: nowTime,
              callId: activeId,
              stage: 'Final Outputs',
              message: 'Supervisor Reporting Agent updated Weekly & Dashboard summaries.',
              level: 'success',
            },
            ...l.slice(0, 14),
          ]);
        } else if (s14?.status === 'Currently Running') {
          s14.status = 'Completed';
        } else {
          // Loop demo back to parallel agent stage
          setElapsedSec(12);
          return initialWorkflowStages;
        }
        return next;
      });
    }, 4500);

    return () => clearInterval(stepTimer);
  }, [simRunning, stats.activeCall?.id]);

  const handleResetSimulation = () => {
    setStages(initialWorkflowStages);
    setLogs(initialActivityLogs);
    setElapsedSec(18);
  };

  const selectedStage = stages.find((s) => s.id === selectedStageId) ?? stages[0];

  const StageCard: React.FC<{ stage: WorkflowStage }> = ({ stage }) => {
    const styles = getStageStatusStyles(stage.status);
    const isSelected = selectedStageId === stage.id;
    return (
      <button
        type="button"
        onClick={() => setSelectedStageId(stage.id)}
        className={`w-full text-left rounded-xl border p-3 transition-all ${styles.border} ${
          isSelected ? 'ring-2 ring-[var(--accent-400)]/40' : 'hover:border-[var(--primary-300)]'
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-[10px] font-bold text-[var(--text-500)]">
            Step {stage.stepNumber}
          </span>
          <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${styles.badge}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${styles.dot}`} />
            {stage.status}
          </span>
        </div>
        <p className="mt-1.5 text-xs font-semibold text-[var(--text-950)] leading-snug">
          {stage.name}
        </p>
        <p className="mt-0.5 text-[11px] text-[var(--text-600)] line-clamp-2">
          {stage.shortName}
        </p>
      </button>
    );
  };

  return (
    <div className="space-y-6">
      {/* Demo Notice Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--primary-300)]/50 bg-[var(--primary-50)] px-4 py-3">
        <div className="flex items-center gap-2.5 text-xs text-[var(--primary-800)]">
          <Radio className="h-4 w-4 shrink-0 text-[var(--primary-600)] animate-pulse" />
          <span>
            <strong>Simulated Demo Activity:</strong> Workflow progression and live stage timings
            are simulated using local mock data and controlled timers (not a production backend).
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setSimRunning((r) => !r)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--primary-300)] bg-[var(--surface-card)] px-3 py-1.5 text-xs font-semibold text-[var(--primary-700)] hover:bg-[var(--primary-100)]"
          >
            {simRunning ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {simRunning ? 'Pause Simulation' : 'Resume Simulation'}
          </button>
          <button
            onClick={handleResetSimulation}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-default)] bg-[var(--surface-card)] px-3 py-1.5 text-xs font-medium text-[var(--text-700)] hover:bg-[var(--surface-muted)]"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </button>
        </div>
      </div>

      {/* A. Main Processing Overview */}
      <section className="grid grid-cols-2 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-2 lg:grid-cols-5">
        <div
          className="rounded-xl bg-[var(--surface-card)] p-4"
        >
          <div className="flex items-center justify-between text-xs font-medium text-[var(--text-600)]">
            <span>Total Calls in Queue</span>
          </div>
          <p className="mt-2 text-2xl font-bold text-[var(--text-950)]">{stats.inQueueTotal}</p>
          <p className="mt-1 text-[11px] text-[var(--text-500)]">
            {stats.pendingCount} pending + {stats.processingCount} active
          </p>
        </div>

        <div
          className="rounded-xl bg-[var(--surface-card)] p-4"
        >
          <div className="flex items-center justify-between text-xs font-medium text-[var(--text-600)]">
            <span>Currently Processing</span>
          </div>
          <p className="mt-2 text-2xl font-bold text-[var(--info-fg)]">
            {stats.processingCount}
          </p>
          <p className="mt-1 text-[11px] text-[var(--text-500)]">
            {stats.activeCall?.id ?? 'None'}
          </p>
        </div>

        <div
          className="rounded-xl bg-[var(--surface-card)] p-4"
        >
          <div className="flex items-center justify-between text-xs font-medium text-[var(--text-600)]">
            <span>Completed Calls</span>
          </div>
          <p className="mt-2 text-2xl font-bold text-[var(--text-950)]">{stats.completedCount}</p>
          <p className="mt-1 text-[11px] text-[var(--text-500)]">Evaluated & scored</p>
        </div>

        <div
          className="rounded-xl bg-[var(--surface-card)] p-4"
        >
          <div className="flex items-center justify-between text-xs font-medium text-[var(--text-600)]">
            <span>Failed Calls</span>
          </div>
          <p className="mt-2 text-2xl font-bold text-[var(--danger-fg)]">
            {stats.failedCount}
          </p>
          <p className="mt-1 text-[11px] text-[var(--text-500)]">ASR / SOP / Timeout errors</p>
        </div>

        <div
          className="rounded-xl bg-[var(--surface-card)] p-4"
        >
          <div className="flex items-center justify-between text-xs font-medium text-[var(--text-600)]">
            <span>Avg Processing Time</span>
          </div>
          <p className="mt-2 text-2xl font-bold text-[var(--text-950)]">{stats.avgProcSec}s</p>
          <p className="mt-1 text-[11px] text-[var(--text-500)]">End-to-end per call</p>
        </div>
      </section>

      {/* C. Live Call Tracking Panel */}
      {stats.activeCall && (
        <section
          className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
          style={{ boxShadow: 'var(--shadow-card)' }}
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--primary-100)] text-[var(--primary-600)]">
                <Activity className="h-5 w-5 animate-pulse" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-semibold text-[var(--text-950)]">
                    Live Call Tracking — {stats.activeCall.id}
                  </h2>
                  <span className="rounded-full bg-[var(--primary-500)] px-2.5 py-0.5 text-[11px] font-semibold text-white">
                    Processing
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-[var(--text-600)]">
                  Employee: <strong>{stats.activeCall.employeeName}</strong> (
                  {stats.activeCall.employeeId}) • Category: {stats.activeCall.category} • Sample:{' '}
                  {stats.activeCall.samplingType}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-6 text-right">
              <div>
                <span className="block text-[11px] text-[var(--text-500)]">Current Stage</span>
                <span className="text-xs font-semibold text-[var(--primary-700)]">
                  {currentStageLabel}
                </span>
              </div>
              <div>
                <span className="block text-[11px] text-[var(--text-500)]">Elapsed</span>
                <span className="font-mono text-sm font-bold text-[var(--text-950)]">
                  {elapsedSec}s
                </span>
              </div>
              <div>
                <span className="block text-[11px] text-[var(--text-500)]">Progress</span>
                <span className="font-mono text-sm font-bold text-[var(--primary-600)]">
                  {progressPercent}%
                </span>
              </div>
            </div>
          </div>

          <div className="mt-4 h-2 w-full overflow-hidden rounded-full bg-[var(--surface-muted)]">
            <div
              className="h-full rounded-full bg-[var(--primary-500)] transition-all duration-500"
              style={{ width: `${progressPercent}%` }}
            />
          </div>
        </section>
      )}

      {/* B. Agent Workflow Visualization (14-step Lucid Architecture) */}
      <section
        className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
        style={{ boxShadow: 'var(--shadow-card)' }}
      >
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-950)]">
              AI Processing Pipeline Architecture (14-Stage Workflow)
            </h2>
            <p className="text-xs text-[var(--text-500)]">
              Click any stage to inspect its role, inputs, and current execution state.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[11px]">
            <span className="inline-flex items-center gap-1.5 text-[var(--text-600)]">
              <span className="h-2 w-2 rounded-full bg-[var(--success-solid)]" /> Completed
            </span>
            <span className="inline-flex items-center gap-1.5 text-[var(--text-600)]">
              <span className="h-2 w-2 rounded-full bg-[var(--info-solid)]" /> Currently Running
            </span>
            <span className="inline-flex items-center gap-1.5 text-[var(--text-600)]">
              <span className="h-2 w-2 rounded-full bg-[var(--text-400)]" /> Waiting
            </span>
            <span className="inline-flex items-center gap-1.5 text-[var(--text-600)]">
              <span className="h-2 w-2 rounded-full bg-[var(--danger-solid)]" /> Failed
            </span>
          </div>
        </div>

        {/* Connected Pipeline Grid */}
        <div className="space-y-4">
          {/* Row 1: Ingestion & Sampling (Steps 1 -> 2 -> 3) */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)]/60 p-3.5">
            <div className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold text-[var(--text-500)]">
              <Database className="h-3.5 w-3.5 text-[var(--primary-500)]" />
              1. Data Ingestion & Daily Sampling
            </div>
            <div className="grid grid-cols-1 items-center gap-2 md:grid-cols-5">
              <StageCard stage={stages[0]} />
              <div className="hidden md:flex justify-center text-[var(--text-400)]">
                <ArrowRight className="h-4 w-4" />
              </div>
              <StageCard stage={stages[1]} />
              <div className="hidden md:flex justify-center text-[var(--text-400)]">
                <ArrowRight className="h-4 w-4" />
              </div>
              <StageCard stage={stages[2]} />
            </div>
          </div>

          <div className="flex justify-center text-[var(--text-400)]">
            <ArrowDown className="h-4 w-4" />
          </div>

          {/* Row 2: SOP Retrieval & Context Assembly (Steps 4, 5 -> 6) */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)]/60 p-3.5">
            <div className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold text-[var(--text-500)]">
              <FileText className="h-3.5 w-3.5 text-[var(--primary-500)]" />
              2. Knowledge Retrieval & Analysis Context
            </div>
            <div className="grid grid-cols-1 items-center gap-2 md:grid-cols-5">
              <StageCard stage={stages[4]} />
              <div className="hidden md:flex justify-center text-[var(--text-400)]">
                <ArrowRight className="h-4 w-4" />
              </div>
              <StageCard stage={stages[3]} />
              <div className="hidden md:flex justify-center text-[var(--text-400)]">
                <ArrowRight className="h-4 w-4" />
              </div>
              <StageCard stage={stages[5]} />
            </div>
          </div>

          <div className="flex justify-center text-[var(--text-400)]">
            <ArrowDown className="h-4 w-4" />
          </div>

          {/* Row 3: 3 Parallel AI Agents (Steps 7, 8, 9) -> Deterministic Score Engine (10) -> Store (11) */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="rounded-xl border border-[var(--primary-300)]/40 bg-[var(--primary-50)]/40 p-3.5 lg:col-span-7">
              <div className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold text-[var(--primary-700)]">
                <Cpu className="h-3.5 w-3.5" />
                3. Parallel AI Evaluation Agents
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <StageCard stage={stages[6]} />
                <StageCard stage={stages[7]} />
                <StageCard stage={stages[8]} />
              </div>
            </div>

            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)]/60 p-3.5 lg:col-span-5">
              <div className="mb-2.5 text-[11px] font-semibold text-[var(--text-500)]">
                4. Deterministic Scoring & Persistence
              </div>
              <div className="grid grid-cols-1 items-center gap-2 sm:grid-cols-2">
                <StageCard stage={stages[9]} />
                <StageCard stage={stages[10]} />
              </div>
            </div>
          </div>

          <div className="flex justify-center text-[var(--text-400)]">
            <ArrowDown className="h-4 w-4" />
          </div>

          {/* Row 4: Reporting & Final Outputs (Steps 12 -> 13 -> 14) */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)]/60 p-3.5">
            <div className="mb-2.5 text-[11px] font-semibold text-[var(--text-500)]">
              5. Scheduled Aggregation & Reporting Outputs
            </div>
            <div className="grid grid-cols-1 items-center gap-2 md:grid-cols-5">
              <StageCard stage={stages[11]} />
              <div className="hidden md:flex justify-center text-[var(--text-400)]">
                <ArrowRight className="h-4 w-4" />
              </div>
              <StageCard stage={stages[12]} />
              <div className="hidden md:flex justify-center text-[var(--text-400)]">
                <ArrowRight className="h-4 w-4" />
              </div>
              <StageCard stage={stages[13]} />
            </div>
          </div>
        </div>

        {/* Selected Stage Inspector */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-muted)] px-4 py-3 text-xs">
          <div>
            <span className="font-semibold text-[var(--text-950)]">
              Step {selectedStage.stepNumber}: {selectedStage.name}
            </span>
            <p className="mt-0.5 text-[var(--text-600)]">{selectedStage.description}</p>
          </div>
          <span className="rounded-lg bg-[var(--surface-card)] px-2.5 py-1 font-medium text-[var(--text-700)] border border-[var(--border-subtle)]">
            Group: {selectedStage.group}
          </span>
        </div>
      </section>

      {/* D. Pending Queue & E. Agent Activity Logs */}
      <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Pending Queue */}
        <div
          className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 xl:col-span-7"
          style={{ boxShadow: 'var(--shadow-card)' }}
        >
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-[var(--text-950)]">
                Pending Queue ({stats.pendingCount})
              </h2>
              <p className="text-xs text-[var(--text-500)]">
                Sampled calls awaiting AI agent pipeline execution
              </p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-500)]">
                  <th className="pb-2.5 font-semibold">Pos</th>
                  <th className="pb-2.5 font-semibold">Call ID</th>
                  <th className="pb-2.5 font-semibold">Employee</th>
                  <th className="pb-2.5 font-semibold">Category</th>
                  <th className="pb-2.5 font-semibold text-right">Waiting Time</th>
                  <th className="pb-2.5 font-semibold text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {stats.pendingCalls.map((call, idx) => (
                  <tr key={call.id} className="hover:bg-[var(--surface-muted)]/50">
                    <td className="py-2.5 font-mono text-[var(--text-500)]">#{idx + 1}</td>
                    <td className="py-2.5 font-mono font-semibold text-[var(--text-900)]">
                      {call.id}
                    </td>
                    <td className="py-2.5 text-[var(--text-800)]">{call.employeeName}</td>
                    <td className="py-2.5 text-[var(--text-600)]">{call.category}</td>
                    <td className="py-2.5 text-right font-mono text-[var(--text-600)]">
                      {formatDuration((idx + 1) * 42)}
                    </td>
                    <td className="py-2.5 text-right">
                      <span className="inline-flex items-center rounded-full border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--warning-fg)]">
                        Pending
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Agent Activity Logs */}
        <div
          className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 xl:col-span-5"
          style={{ boxShadow: 'var(--shadow-card)' }}
        >
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Terminal className="h-4 w-4 text-[var(--primary-500)]" />
              <div>
                <h2 className="text-base font-semibold text-[var(--text-950)]">
                  Agent Activity Logs
                </h2>
                <p className="text-xs text-[var(--text-500)]">
                  Chronological stage start, completion, and error events
                </p>
              </div>
            </div>
          </div>

          <div className="max-h-[420px] space-y-2.5 overflow-y-auto pr-1">
            {logs.map((log) => {
              const badgeColor =
                log.level === 'success'
                  ? 'border-[var(--success-border)] bg-[var(--success-bg)]'
                  : log.level === 'error'
                    ? 'border-[var(--danger-border)] bg-[var(--danger-bg)]'
                    : log.level === 'warning'
                      ? 'border-[var(--warning-border)] bg-[var(--warning-bg)]'
                      : 'border-[var(--border-subtle)] bg-[var(--surface-page)]';

              return (
                <div key={log.id} className={`rounded-xl border p-3 text-xs ${badgeColor}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[var(--text-900)]">
                      {log.callId} • {log.stage}
                    </span>
                    <span className="font-mono text-[11px] text-[var(--text-500)]">
                      {log.timestamp}
                    </span>
                  </div>
                  <p className="mt-1 text-[var(--text-700)]">{log.message}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>
    </div>
  );
};
