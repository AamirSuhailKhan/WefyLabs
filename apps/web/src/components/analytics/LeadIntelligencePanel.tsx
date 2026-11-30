'use client';

import React from 'react';
import { PredictionUnavailable } from './PredictionUnavailable';

interface LeadIntelligencePanelProps {
  leadId: string;
  className?: string;
}

// Keep callers compatible while unvalidated estimates remain unavailable.
export function LeadIntelligencePanel({ className = '' }: LeadIntelligencePanelProps) {
  return <PredictionUnavailable className={className} />;
}

export default LeadIntelligencePanel;
