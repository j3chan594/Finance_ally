import { describe, expect, it } from 'vitest';
import { formatMoney, formatPercent, formatQuantity } from '@/lib/format';

describe('formatters', () => {
  it('formats money with two decimals', () => {
    expect(formatMoney(1234.5)).toBe('$1,234.50');
    expect(formatMoney(null)).toBe('--');
  });

  it('signs percentages', () => {
    expect(formatPercent(1.2345)).toBe('+1.23%');
    expect(formatPercent(-0.5)).toBe('-0.50%');
  });

  it('caps quantity decimals at four places', () => {
    expect(formatQuantity(1.123456)).toBe('1.1235');
  });
});
