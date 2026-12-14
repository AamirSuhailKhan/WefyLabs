type Commission = {
  net_commission?: number | null
  gross_commission?: number | null
}

export function receiptDraft(commission?: Commission) {
  return {
    settled_amount: commission?.net_commission ?? commission?.gross_commission ?? 0,
    payment_reference: '',
    payment_mode: 'MANUAL_BANK_TRANSFER',
    provenance: 'MANUAL_UNVERIFIED',
    settlement_evidence_url: '',
    notes: '',
  }
}

export function receiptMessage(receipt: { commission_status?: string; provenance?: string } | null) {
  if (receipt?.commission_status === 'RECORDED_UNVERIFIED') {
    return 'Receipt recorded. Verification is still pending.'
  }
  if (receipt?.commission_status === 'PAID' && receipt.provenance === 'MANUAL_REVIEWED') {
    return 'Reviewed payment recorded.'
  }
  return null
}
