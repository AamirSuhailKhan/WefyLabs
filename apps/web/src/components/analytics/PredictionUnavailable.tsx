import React from 'react';
import { Info } from 'lucide-react';

export function PredictionUnavailable({ className = '' }: { className?: string }) {
  return (
    <section aria-label="Prediction estimates" className={`rounded-2xl border border-[#D4D0C8] bg-[#FAF7F2] p-5 ${className}`}>
      <div className="flex items-start gap-3">
        <Info aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-[#6B6B6B]" />
        <div className="space-y-2">
          <h2 className="text-base font-semibold text-[#1A1A1A]">Prediction estimates unavailable</h2>
          <p className="text-sm leading-relaxed text-[#6B6B6B]">
            Conversion, revenue and timing estimates have not been validated. Use recorded activity and source evidence when reviewing this contact.
          </p>
        </div>
      </div>
    </section>
  );
}
