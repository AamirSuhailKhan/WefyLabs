// Node executes the real TypeScript module; URL import avoids extension-only
// compiler settings changes for the existing Next project.
const { formatRecordedUnitAmount } = await import(new URL('../src/lib/recorded-unit-amount.ts', import.meta.url).href);
export {};

describe('Recorded unit amount display', () => {
  it('preserves all digits above the JavaScript integer precision boundary', () => {
    expect(formatRecordedUnitAmount('9007199254740993.1200', 'USD')).toBe('USD 9,007,199,254,740,993.1200');
  });
  it('preserves explicit zero and recorded decimal places', () => {
    expect(formatRecordedUnitAmount('0.0000', 'JPY')).toBe('JPY 0.0000');
    expect(formatRecordedUnitAmount('1.2340', 'KWD')).toBe('KWD 1.2340');
  });
  it('keeps missing, non-finite, numeric and malformed amounts unavailable', () => {
    for (const amount of [null, undefined, NaN, 123, 'NaN', '-1', '1.23456', '1e5', '1,000', '10000000000000000']) {
      expect(formatRecordedUnitAmount(amount, 'USD')).toBe('Unavailable');
    }
  });
  it('never infers a missing or malformed currency', () => {
    for (const currency of [null, undefined, '', 'usd', '$', 'USDD']) {
      expect(formatRecordedUnitAmount('100.0000', currency)).toBe('Unavailable');
    }
  });
});
