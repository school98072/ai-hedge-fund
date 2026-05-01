export const fmt = {
  currency: (num) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      maximumFractionDigits: 0,
    }).format(num),
  currencyDec: (num) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
    }).format(num),
  money: (num, currency = 'USD') => {
    const ccy = String(currency || 'USD').toUpperCase() === 'NTD' ? 'TWD' : String(currency || 'USD').toUpperCase();
    try {
      return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: ccy,
      }).format(Number(num) || 0);
    } catch (_) {
      return `${(Number(num) || 0).toFixed(2)} ${String(currency || 'USD').toUpperCase()}`;
    }
  },
  pct: (num) => (num > 0 ? '+' : '') + num.toFixed(2) + '%',
  num: (num) => new Intl.NumberFormat('en-US').format(num),
};
