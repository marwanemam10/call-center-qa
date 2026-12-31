import type { MonthlyReport, WeeklyEmployeeReport } from '../types';
import { mockCalls } from './mockCalls';
import { mockEmployees } from './mockEmployees';

const completedCalls = mockCalls.filter((c) => c.status === 'Completed' && c.score !== null);

function computeDistribution(calls: typeof completedCalls) {
  const total = calls.length || 1;
  const buckets = [
    { label: '90–100%', min: 90, max: 100 },
    { label: '80–89%', min: 80, max: 89 },
    { label: '70–79%', min: 70, max: 79 },
    { label: '50–69%', min: 50, max: 69 },
    { label: 'Below 50%', min: 0, max: 49 },
  ];

  return buckets.map((b) => {
    const count = calls.filter((c) => (c.score ?? 0) >= b.min && (c.score ?? 0) <= b.max).length;
    return {
      bucket: b.label,
      count,
      percentage: Math.round((count / total) * 100),
    };
  });
}

function getEmployeeAggregates() {
  return mockEmployees
    .map((emp) => {
      const empCalls = completedCalls.filter((c) => c.employeeId === emp.id);
      const avg =
        empCalls.length > 0
          ? Math.round((empCalls.reduce((acc, c) => acc + (c.score ?? 0), 0) / empCalls.length) * 10) / 10
          : 0;
      return {
        employeeId: emp.id,
        employeeName: emp.name,
        department: emp.department,
        evaluatedCalls: empCalls.length,
        averageScore: avg,
      };
    })
    .sort((a, b) => b.averageScore - a.averageScore);
}

const empAggs = getEmployeeAggregates();
const overallAvg =
  completedCalls.length > 0
    ? Math.round((completedCalls.reduce((s, c) => s + (c.score ?? 0), 0) / completedCalls.length) * 10) / 10
    : 0;

export const mockMonthlyReports: MonthlyReport[] = [
  {
    id: 'MTH-2026-12',
    monthLabel: 'December 2026',
    monthKey: '2026-12',
    totalAnalyzedCalls: completedCalls.length,
    totalEmployeesEvaluated: mockEmployees.length,
    organizationAverageScore: overallAvg,
    previousMonthAverageScore: 76.4,
    scoreDistribution: computeDistribution(completedCalls),
    bestPerformingEmployees: empAggs.slice(0, 4).map((e) => ({
      employeeId: e.employeeId,
      employeeName: e.employeeName,
      evaluatedCalls: e.evaluatedCalls,
      averageScore: e.averageScore,
    })),
    employeesRequiringImprovement: empAggs
      .slice(-3)
      .reverse()
      .map((e, idx) => ({
        employeeId: e.employeeId,
        employeeName: e.employeeName,
        evaluatedCalls: e.evaluatedCalls,
        averageScore: e.averageScore,
        primaryGap:
          idx === 0
            ? 'Secondary KYC verification & ticket category accuracy'
            : idx === 1
              ? 'Mandatory fraud disclaimer & SLA quoting'
              : 'Remote deposit error-code lookup & recap',
      })),
    recurringQualityIssues: [
      {
        issue: 'Incomplete secondary KYC verification on high-risk inquiries',
        occurrences: 9,
        impact: 'High',
      },
      {
        issue: 'CRM ticket category or resolution status mismatch against call outcome',
        occurrences: 7,
        impact: 'High',
      },
      {
        issue: 'Omitted Regulation Z / provisional credit SLA verbal disclosure',
        occurrences: 6,
        impact: 'Medium',
      },
      {
        issue: 'Abrupt call closing without action-item recap',
        occurrences: 5,
        impact: 'Low',
      },
    ],
    performanceTrends: [
      { week: 'Week 47', avgScore: 75.8, callsAnalyzed: 10 },
      { week: 'Week 48', avgScore: 77.2, callsAnalyzed: 11 },
      { week: 'Week 49', avgScore: 78.6, callsAnalyzed: 13 },
      { week: 'Week 50', avgScore: overallAvg, callsAnalyzed: 14 },
    ],
    observations: [
      `Organization average quality score stands at ${overallAvg}% across ${completedCalls.length} evaluated calls, improving +${(overallAvg - 76.4).toFixed(1)} pts over the prior period.`,
      'Fraud & Security and Retail Premier Desk teams consistently exceeded 90% SOP compliance.',
      `${completedCalls.filter((c) => (c.score ?? 0) < 50).length} calls scored strictly below 50% and were routed to the Low Score Quality Control queue.`,
      'Ticket Validation Agent flagged 7 calls where CRM resolution status was marked Resolved despite open follow-up actions.',
    ],
  },
  {
    id: 'MTH-2026-11',
    monthLabel: 'November 2026',
    monthKey: '2026-11',
    totalAnalyzedCalls: 42,
    totalEmployeesEvaluated: mockEmployees.length,
    organizationAverageScore: 76.4,
    previousMonthAverageScore: 74.9,
    scoreDistribution: [
      { bucket: '90–100%', count: 11, percentage: 26 },
      { bucket: '80–89%', count: 14, percentage: 33 },
      { bucket: '70–79%', count: 7, percentage: 17 },
      { bucket: '50–69%', count: 5, percentage: 12 },
      { bucket: 'Below 50%', count: 5, percentage: 12 },
    ],
    bestPerformingEmployees: empAggs.slice(0, 4).map((e) => ({
      employeeId: e.employeeId,
      employeeName: e.employeeName,
      evaluatedCalls: Math.max(3, e.evaluatedCalls - 1),
      averageScore: Math.max(70, Math.round((e.averageScore - 1.4) * 10) / 10),
    })),
    employeesRequiringImprovement: empAggs
      .slice(-3)
      .reverse()
      .map((e) => ({
        employeeId: e.employeeId,
        employeeName: e.employeeName,
        evaluatedCalls: Math.max(3, e.evaluatedCalls - 1),
        averageScore: Math.max(42, Math.round((e.averageScore - 2.1) * 10) / 10),
        primaryGap: 'SOP checklist adherence under high call volume',
      })),
    recurringQualityIssues: [
      {
        issue: 'Delayed fraud hold placement on P2P transfer disputes',
        occurrences: 8,
        impact: 'High',
      },
      {
        issue: 'Missing callback verification notes in wire tickets',
        occurrences: 6,
        impact: 'Medium',
      },
    ],
    performanceTrends: [
      { week: 'Week 44', avgScore: 74.1, callsAnalyzed: 9 },
      { week: 'Week 45', avgScore: 75.5, callsAnalyzed: 11 },
      { week: 'Week 46', avgScore: 76.9, callsAnalyzed: 10 },
      { week: 'Week 47', avgScore: 78.2, callsAnalyzed: 12 },
    ],
    observations: [
      'November showed steady improvement in Wire Transfer callback verification compliance.',
      'Updated Banking Knowledge Base SOPs for P2P disputes reduced repeat escalations by 14%.',
    ],
  },
];

export const availableWeeks = [
  { key: '2026-W50', label: 'Week 50 (Dec 07 – Dec 13, 2026)' },
  { key: '2026-W49', label: 'Week 49 (Nov 30 – Dec 06, 2026)' },
  { key: '2026-W48', label: 'Week 48 (Nov 23 – Nov 29, 2026)' },
];

export const mockWeeklyEmployeeReports: WeeklyEmployeeReport[] = mockEmployees.flatMap((emp) => {
  const empCalls = completedCalls.filter((c) => c.employeeId === emp.id);
  const baseAvg =
    empCalls.length > 0
      ? Math.round((empCalls.reduce((s, c) => s + (c.score ?? 0), 0) / empCalls.length) * 10) / 10
      : 78;

  const isTop = baseAvg >= 88;
  const isLow = baseAvg < 65;

  return availableWeeks.map((week, wIdx) => {
    const offset = wIdx === 0 ? 0 : wIdx === 1 ? -1.8 : -3.1;
    const score = Math.min(99, Math.max(35, Math.round((baseAvg + offset) * 10) / 10));
    const prevScore = Math.min(99, Math.max(35, Math.round((score - 1.7) * 10) / 10));

    return {
      id: `WKR-${emp.id}-${week.key}`,
      employeeId: emp.id,
      employeeName: emp.name,
      department: emp.department,
      weekLabel: week.label,
      weekStart: week.key,
      evaluatedCalls: Math.max(2, empCalls.length - wIdx),
      averageScore: score,
      previousWeekScore: prevScore,
      trend: score > prevScore + 0.5 ? 'up' : score < prevScore - 0.5 ? 'down' : 'stable',
      strengths: isTop
        ? [
            'Consistent 100% primary and secondary KYC verification.',
            'Empathetic de-escalation and clear SLA explanations.',
            'Accurate CRM ticket categorization aligned with Banking Knowledge Base.',
          ]
        : [
            'Polite call opening and clear spoken pacing.',
            'Good product knowledge on standard account inquiries.',
          ],
      areasForImprovement: isLow
        ? [
            'Must complete secondary security verification before sharing account specifics.',
            'Ensure CRM ticket status matches actual unresolved follow-up state.',
            'Avoid interrupting customers during complaint intake.',
          ]
        : isTop
          ? ['Maintain concise call wrap-up notes on multi-product calls.']
          : [
              'Provide explicit timeline SLAs when opening dispute tickets.',
              'Include a structured action-item recap prior to closing.',
            ],
      relevantFindings: empCalls.slice(0, 3).map((c) => ({
        callId: c.id,
        date: c.date,
        category: c.category,
        score: c.score ?? 0,
        note:
          (c.score ?? 0) < 50
            ? 'Flagged for QC review: SOP verification gap and ticket mismatch.'
            : (c.score ?? 0) >= 90
              ? 'Exemplary SOP adherence and positive customer sentiment.'
              : 'Satisfactory handling with minor documentation improvement opportunity.',
      })),
      recommendations: isLow
        ? [
            'Assign 1-on-1 coaching session on SOP-CMP-01 & Ticket Validation checklist.',
            'Shadow senior Premier Desk specialist for 3 complaint escalations.',
          ]
        : [
            'Continue weekly calibration check-ins.',
            'Share top-scoring call examples during team huddle.',
          ],
    };
  });
});
