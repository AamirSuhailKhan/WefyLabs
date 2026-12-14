const { receiptDraft, receiptMessage } = await import(new URL('../src/lib/commission-receipt.ts', import.meta.url).href);
export {};

describe('Commission receipt evidence', () => {
  it('keeps a zero balance and never manufactures transfer or review evidence', () => {
    const draft = receiptDraft({ net_commission: 0, gross_commission: 100 });
    expect(draft.settled_amount).toBe(0);
    expect(draft.notes).toBe('');
    expect(draft.payment_reference).toBe('');
    expect(draft.provenance).toBe('MANUAL_UNVERIFIED');
    expect(receiptDraft({ net_commission: null, gross_commission: 100 }).settled_amount).toBe(100);
  });
  it('reports unverified, reviewed and ambiguous receipts separately', () => {
    expect(receiptMessage({ commission_status: 'RECORDED_UNVERIFIED' })).toBe('Receipt recorded. Verification is still pending.');
    expect(receiptMessage({ commission_status: 'PAID', provenance: 'MANUAL_REVIEWED' })).toBe('Reviewed payment recorded.');
    expect(receiptMessage({ commission_status: 'PAID' })).toBe(null);
    expect(receiptMessage(null)).toBe(null);
  });
});
