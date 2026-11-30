'use client';

import React from 'react';
import { PredictionUnavailable } from './PredictionUnavailable';

interface Props {
  conversionProbability?: number;
  churnRisk?: number;
  estimatedLtv?: number;
  bestFollowupWindow?: string;
  attributions?: Array<{ feature: string; impact: number; explanation: string }>;
}

// Historical numeric props cannot revive unsupported scores after a failed refresh.
export const PredictiveScoreCard: React.FC<Props> = () => <PredictionUnavailable />;
