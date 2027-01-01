import React, { useEffect, useState } from 'react';
import { fetchCallAnalysis, fetchTicket, type CallAnalysis, type Ticket } from '../../api/calls';
import type { RecordedCall } from '../../types';
import { ReviewStatusBadge } from '../../components/common/StatusBadge';
import { ListeningRoom } from '../../components/audio/ListeningRoom';
import { useEscapeKey } from '../../hooks/useEscapeKey';

interface CallReviewModalProps {
  call: RecordedCall;
  onClose: () => void;
}

type Loaded<T> = T | 'loading' | 'failed';

const Note: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <p className="mt-3 text-sm text-[var(--text-500)]">{children}</p>
);

/** Give it `key={call.id}` so details never carry over between calls. */
export const CallReviewModal: React.FC<CallReviewModalProps> = ({ call, onClose }) => {
  const [ticket, setTicket] = useState<Loaded<Ticket>>('loading');
  const [analysis, setAnalysis] = useState<Loaded<CallAnalysis>>('loading');
  useEscapeKey(true, onClose);

  useEffect(() => {
    let cancelled = false;
    fetchTicket(call.ticketId).then(
      (loaded) => !cancelled && setTicket(loaded),
      () => !cancelled && setTicket('failed')
    );
    fetchCallAnalysis(call.recordingId).then(
      (loaded) => !cancelled && setAnalysis(loaded),
      () => !cancelled && setAnalysis('failed')
    );
    return () => {
      cancelled = true;
    };
  }, [call.ticketId, call.recordingId]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="qc-modal-title"
    >
      <div
        className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-2xl bg-[var(--surface-card)]"
        style={{ boxShadow: 'var(--shadow-elevated)' }}
        onClick={(e) => e.stopPropagation()}
      >
        <ListeningRoom
          call={call}
          titleId="qc-modal-title"
          onClose={onClose}
          closeLabel="Close QC modal"
        />

        <div className="grid gap-x-10 gap-y-8 p-5 sm:p-7 md:grid-cols-2">
          <div>
            <h3 className="text-sm font-semibold text-[var(--text-950)]">
              Ticket TKT-{call.ticketId}
            </h3>
            {ticket === 'loading' && <Note>Loading ticket...</Note>}
            {ticket === 'failed' && <Note>The ticket could not be loaded.</Note>}
            {typeof ticket === 'object' && (
              <>
                {ticket.description && (
                  <p dir="auto" className="mt-3 text-sm leading-relaxed text-[var(--text-900)]">
                    {ticket.description}
                  </p>
                )}
                <dl className="mt-4 border-t-[1.5px] border-[var(--text-950)] text-sm">
                  {[
                    ['Category', ticket.category],
                    ['Type', ticket.subcategory],
                    ['Complaint', ticket.is_complaint ? 'Yes' : 'No'],
                    ['Resolution', ticket.resolution_status],
                  ].map(([label, value]) => (
                    <div
                      key={label}
                      className="grid grid-cols-[6rem_1fr] gap-3 border-b border-[var(--border-subtle)] py-2"
                    >
                      <dt className="text-[var(--text-500)]">{label}</dt>
                      <dd className="font-medium capitalize text-[var(--text-900)]">{value}</dd>
                    </div>
                  ))}
                </dl>
              </>
            )}
          </div>

          <div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-semibold text-[var(--text-950)]">Analysis</h3>
              {typeof analysis === 'object' && analysis.reviewStatus && (
                <ReviewStatusBadge status={analysis.reviewStatus} />
              )}
            </div>
            {analysis === 'loading' && <Note>Loading analysis...</Note>}
            {analysis === 'failed' && <Note>The analysis could not be loaded.</Note>}
            {typeof analysis === 'object' &&
              (analysis.findings.length === 0 ? (
                <Note>The analysis has no written findings.</Note>
              ) : (
                <dl className="mt-3 space-y-4 text-sm">
                  {analysis.findings.map(({ label, text }) => (
                    <div key={label}>
                      <dt className="font-medium text-[var(--text-900)]">{label}</dt>
                      <dd dir="auto" className="mt-1 leading-relaxed text-[var(--text-600)]">
                        {text}
                      </dd>
                    </div>
                  ))}
                </dl>
              ))}
          </div>
        </div>
      </div>
    </div>
  );
};
