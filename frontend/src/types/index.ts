export type ThemeMode = 'light' | 'dark';

export type CallCategory =
  | 'Card Dispute'
  | 'Account Inquiry'
  | 'Loan Servicing'
  | 'Fraud Alert'
  | 'Wire Transfer'
  | 'Complaint Escalation'
  | 'Mobile Banking';

export type AnalysisStatus = 'Completed' | 'Processing' | 'Pending' | 'Failed';

export type LowScoreReviewStatus = 'Pending Review' | 'Under Review' | 'Reviewed';

export type PerformanceTrend = 'up' | 'down' | 'stable';

export interface Employee {
  id: string;
  name: string;
  department: string;
  team: string;
  hireDate: string;
  avatarInitials: string;
  status: 'Active' | 'On Leave';
}

export interface Ticket {
  id: string;
  callId: string;
  category: CallCategory;
  priority: 'Low' | 'Medium' | 'High' | 'Critical';
  subject: string;
  summary: string;
  customerSegment: 'Retail' | 'Premier' | 'Business';
  createdAt: string;
  resolutionStatus: 'Open' | 'Escalated' | 'Resolved';
  sopReference: string;
}

export interface AnalysisResult {
  callId: string;
  complianceScore: number;
  sentimentScore: number;
  ticketValidationScore: number;
  overallScore: number;
  followedSteps: string[];
  missedSteps: string[];
  customerSentiment: 'Positive' | 'Neutral' | 'Negative';
  ticketMatchStatus: 'Matched' | 'Partial Mismatch' | 'Mismatch';
  analyzedAt: string;
}

export interface Call {
  id: string;
  employeeId: string;
  employeeName: string;
  ticketId: string;
  category: CallCategory;
  samplingType: 'Complaint' | 'Long Call' | 'Random';
  date: string; // ISO string
  durationSeconds: number;
  status: AnalysisStatus;
  score: number | null; // 0-100 when Completed, null otherwise
  reviewStatus?: LowScoreReviewStatus; // used for calls < 50%
  reviewComment?: string;
  processingDurationSeconds?: number;
}

export type RecordedCallStatus = AnalysisStatus | 'Not Sampled';

/** What the calls table and the listening room show; the mock `Call` satisfies it too. */
export interface RecordedCall {
  id: string;
  /** Database id of a real call; absent on mock calls, which play a generated tone. */
  recordingId?: number;
  employeeId: string;
  employeeName: string;
  category: string;
  date: string; // ISO string
  durationSeconds: number;
  status: RecordedCallStatus;
  score: number | null;
}

export type WorkflowStageStatus = 'Completed' | 'Currently Running' | 'Waiting' | 'Failed';

export interface WorkflowStage {
  id: string;
  stepNumber: number;
  name: string;
  shortName: string;
  group: 'Ingestion' | 'Context' | 'AI Agents' | 'Scoring' | 'Reporting';
  description: string;
  status: WorkflowStageStatus;
  durationMs?: number;
}

export interface AgentStatus {
  id: string;
  name: string;
  stageId: string;
  role: string;
  state: 'Running' | 'Idle' | 'Queued' | 'Error';
  processedToday: number;
  avgLatencySec: number;
}

export interface PendingQueueItem {
  queuePosition: number;
  callId: string;
  employeeName: string;
  employeeId: string;
  category: CallCategory;
  waitingSeconds: number;
  status: 'Queued' | 'Sampling Ready';
}

export interface ActivityLog {
  id: string;
  timestamp: string;
  callId: string;
  stage: string;
  message: string;
  level: 'info' | 'success' | 'warning' | 'error';
}

export interface WeeklyEmployeeReport {
  id: string;
  employeeId: string;
  employeeName: string;
  department: string;
  weekLabel: string; // e.g., "2026-W50 (Dec 07 - Dec 13)"
  weekStart: string;
  evaluatedCalls: number;
  averageScore: number;
  previousWeekScore: number;
  trend: PerformanceTrend;
  strengths: string[];
  areasForImprovement: string[];
  relevantFindings: {
    callId: string;
    date: string;
    category: CallCategory;
    score: number;
    note: string;
  }[];
  recommendations: string[];
}

export interface MonthlyReport {
  id: string;
  monthLabel: string; // e.g., "December 2026"
  monthKey: string; // e.g., "2026-12"
  totalAnalyzedCalls: number;
  totalEmployeesEvaluated: number;
  organizationAverageScore: number;
  previousMonthAverageScore: number;
  scoreDistribution: {
    bucket: string;
    count: number;
    percentage: number;
  }[];
  bestPerformingEmployees: {
    employeeId: string;
    employeeName: string;
    evaluatedCalls: number;
    averageScore: number;
  }[];
  employeesRequiringImprovement: {
    employeeId: string;
    employeeName: string;
    evaluatedCalls: number;
    averageScore: number;
    primaryGap: string;
  }[];
  recurringQualityIssues: {
    issue: string;
    occurrences: number;
    impact: 'High' | 'Medium' | 'Low';
  }[];
  performanceTrends: {
    week: string;
    avgScore: number;
    callsAnalyzed: number;
  }[];
  observations: string[];
}

export interface Report {
  type: 'monthly' | 'weekly';
  monthly?: MonthlyReport;
  weekly?: WeeklyEmployeeReport;
}

export interface NotificationItem {
  id: string;
  title: string;
  description: string;
  timeAgo: string;
  read: boolean;
  type: 'alert' | 'info' | 'success';
  link?: string;
}

export interface ToastMessage {
  id: string;
  title: string;
  description?: string;
  type: 'success' | 'error' | 'info' | 'warning';
}
