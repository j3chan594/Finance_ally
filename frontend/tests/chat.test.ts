import { describe, expect, it } from 'vitest';
import { describeTrade, describeWatch } from '@/components/ChatPanel';

describe('chat action labels', () => {
  it('describes an executed trade with its fill price', () => {
    expect(
      describeTrade({ ticker: 'AAPL', side: 'buy', quantity: 10, status: 'executed', price: 190.12, error: null }),
    ).toBe('BUY 10 AAPL @ $190.12');
  });

  it('describes a failed trade', () => {
    expect(
      describeTrade({ ticker: 'AAPL', side: 'sell', quantity: 5, status: 'failed', price: null, error: 'x' }),
    ).toBe('SELL 5 AAPL failed');
  });

  it('describes a proposed trade as awaiting confirmation', () => {
    expect(
      describeTrade({ id: 't1', ticker: 'AAPL', side: 'buy', quantity: 10, status: 'pending', price: null, error: null }),
    ).toBe('BUY 10 AAPL awaiting your confirmation');
  });

  it('describes a rejected trade', () => {
    expect(
      describeTrade({ id: 't1', ticker: 'AAPL', side: 'buy', quantity: 10, status: 'rejected', price: null, error: null }),
    ).toBe('BUY 10 AAPL rejected');
  });

  it('describes watchlist changes', () => {
    expect(describeWatch({ ticker: 'PYPL', action: 'add', status: 'executed', error: null })).toBe(
      'Added PYPL to watchlist',
    );
  });
});
