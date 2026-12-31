import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import type { MonthlyReport, WeeklyEmployeeReport } from '../types';
import { formatShortDate } from './formatters';

export function exportMonthlyReportPdf(report: MonthlyReport): void {
  const doc = new jsPDF({ orientation: 'portrait', unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();

  // Header bar
  doc.setFillColor(52, 10, 14); // Burgundy #340A0E (brand primary)
  doc.rect(0, 0, pageWidth, 82, 'F');

  doc.setTextColor(255, 255, 255);
  doc.setFontSize(18);
  doc.setFont('helvetica', 'bold');
  doc.text('RAQEEB (رقيب) — Monthly Quality Control Report', 40, 36);

  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  doc.text(`Reporting Period: ${report.monthLabel}   |   Generated: ${new Date().toLocaleDateString()}`, 40, 58);

  // KPI Summary Boxes
  let y = 108;
  doc.setTextColor(25, 24, 27);
  doc.setFontSize(12);
  doc.setFont('helvetica', 'bold');
  doc.text('Executive Summary Metrics', 40, y);

  y += 14;
  autoTable(doc, {
    startY: y,
    head: [['Total Analyzed Calls', 'Employees Evaluated', 'Org Average Score', 'Prior Month Score']],
    body: [
      [
        String(report.totalAnalyzedCalls),
        String(report.totalEmployeesEvaluated),
        `${report.organizationAverageScore}%`,
        `${report.previousMonthAverageScore}%`,
      ],
    ],
    theme: 'grid',
    headStyles: { fillColor: [52, 10, 14], textColor: 255, fontSize: 9 },
    bodyStyles: { fontSize: 10, fontStyle: 'bold' },
    margin: { left: 40, right: 40 },
  });

  // Score Distribution
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 24;
  doc.setFontSize(12);
  doc.setFont('helvetica', 'bold');
  doc.text('Quality Score Distribution', 40, y);

  autoTable(doc, {
    startY: y + 10,
    head: [['Score Range', 'Call Count', 'Share (%)']],
    body: report.scoreDistribution.map((d) => [d.bucket, String(d.count), `${d.percentage}%`]),
    theme: 'striped',
    headStyles: { fillColor: [52, 10, 14], textColor: 255, fontSize: 9 },
    bodyStyles: { fontSize: 9 },
    margin: { left: 40, right: 40 },
  });

  // Best Performing Employees
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 24;
  doc.setFontSize(12);
  doc.setFont('helvetica', 'bold');
  doc.text('Top Performing Employees', 40, y);

  autoTable(doc, {
    startY: y + 10,
    head: [['Employee ID', 'Name', 'Evaluated Calls', 'Average Score']],
    body: report.bestPerformingEmployees.map((e) => [
      e.employeeId,
      e.employeeName,
      String(e.evaluatedCalls),
      `${e.averageScore}%`,
    ]),
    theme: 'striped',
    headStyles: { fillColor: [52, 10, 14], textColor: 255, fontSize: 9 },
    bodyStyles: { fontSize: 9 },
    margin: { left: 40, right: 40 },
  });

  // Recurring Quality Issues
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 24;
  doc.setFontSize(12);
  doc.setFont('helvetica', 'bold');
  doc.text('Recurring Quality Issues & Observations', 40, y);

  autoTable(doc, {
    startY: y + 10,
    head: [['Issue', 'Occurrences', 'Impact']],
    body: report.recurringQualityIssues.map((i) => [i.issue, String(i.occurrences), i.impact]),
    theme: 'striped',
    headStyles: { fillColor: [52, 10, 14], textColor: 255, fontSize: 9 },
    bodyStyles: { fontSize: 9 },
    margin: { left: 40, right: 40 },
  });

  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 20;
  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  report.observations.forEach((obs) => {
    if (y > 760) {
      doc.addPage();
      y = 40;
    }
    const lines = doc.splitTextToSize(`• ${obs}`, pageWidth - 80);
    doc.text(lines, 40, y);
    y += lines.length * 14 + 4;
  });

  doc.save(`RAQEEB-Monthly-Report-${report.monthKey}.pdf`);
}

export function exportWeeklyEmployeePdf(report: WeeklyEmployeeReport): void {
  const doc = new jsPDF({ orientation: 'portrait', unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();

  doc.setFillColor(52, 10, 14);
  doc.rect(0, 0, pageWidth, 82, 'F');

  doc.setTextColor(255, 255, 255);
  doc.setFontSize(18);
  doc.setFont('helvetica', 'bold');
  doc.text('RAQEEB (رقيب) — Weekly Employee Performance Report', 40, 36);

  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  doc.text(
    `Employee: ${report.employeeName} (${report.employeeId})   |   ${report.weekLabel}`,
    40,
    58
  );

  let y = 108;
  doc.setTextColor(25, 24, 27);
  autoTable(doc, {
    startY: y,
    head: [['Department', 'Evaluated Calls', 'Weekly Avg Score', 'Prior Week', 'Trend']],
    body: [
      [
        report.department,
        String(report.evaluatedCalls),
        `${report.averageScore}%`,
        `${report.previousWeekScore}%`,
        report.trend.toUpperCase(),
      ],
    ],
    theme: 'grid',
    headStyles: { fillColor: [52, 10, 14], textColor: 255, fontSize: 9 },
    bodyStyles: { fontSize: 9, fontStyle: 'bold' },
    margin: { left: 40, right: 40 },
  });

  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 22;
  doc.setFontSize(12);
  doc.setFont('helvetica', 'bold');
  doc.text('Strengths', 40, y);
  y += 16;
  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  report.strengths.forEach((s) => {
    const lines = doc.splitTextToSize(`• ${s}`, pageWidth - 80);
    doc.text(lines, 40, y);
    y += lines.length * 14 + 3;
  });

  y += 10;
  doc.setFontSize(12);
  doc.setFont('helvetica', 'bold');
  doc.text('Areas Requiring Improvement', 40, y);
  y += 16;
  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  report.areasForImprovement.forEach((a) => {
    const lines = doc.splitTextToSize(`• ${a}`, pageWidth - 80);
    doc.text(lines, 40, y);
    y += lines.length * 14 + 3;
  });

  y += 12;
  doc.setFontSize(12);
  doc.setFont('helvetica', 'bold');
  doc.text('Relevant Call Findings', 40, y);
  autoTable(doc, {
    startY: y + 10,
    head: [['Call ID', 'Date', 'Category', 'Score', 'Finding']],
    body: report.relevantFindings.map((f) => [
      f.callId,
      formatShortDate(f.date),
      f.category,
      `${f.score}%`,
      f.note,
    ]),
    theme: 'striped',
    headStyles: { fillColor: [52, 10, 14], textColor: 255, fontSize: 9 },
    bodyStyles: { fontSize: 8.5 },
    margin: { left: 40, right: 40 },
  });

  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 22;
  doc.setFontSize(12);
  doc.setFont('helvetica', 'bold');
  doc.text('Coaching Recommendations', 40, y);
  y += 16;
  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  report.recommendations.forEach((r) => {
    const lines = doc.splitTextToSize(`• ${r}`, pageWidth - 80);
    doc.text(lines, 40, y);
    y += lines.length * 14 + 3;
  });

  doc.save(`RAQEEB-Weekly-${report.employeeId}-${report.weekStart}.pdf`);
}
