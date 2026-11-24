/** Display the API's exact recorded decimal without inferring currency or FX. */
export function formatRecordedUnitAmount(amount: unknown, currency: unknown): string {
  if (typeof amount !== 'string' || !/^\d{1,16}(?:\.\d{1,4})?$/.test(amount)
    || typeof currency !== 'string' || !/^[A-Z]{3}$/.test(currency)) return 'Unavailable';
  const [whole, fraction] = amount.split('.');
  return `${currency} ${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}${fraction === undefined ? '' : `.${fraction}`}`;
}
