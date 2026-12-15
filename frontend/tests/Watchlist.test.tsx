import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { Watchlist } from '@/components/Watchlist';
import type { WatchlistItem } from '@/lib/types';

const items: WatchlistItem[] = [
  { ticker: 'AAPL', price: 190.1, previous_price: 190, change_percent: 0.05, direction: 'up' },
  { ticker: 'TSLA', price: 250.5, previous_price: 251, change_percent: -0.2, direction: 'down' },
];

function renderList(overrides: Partial<Parameters<typeof Watchlist>[0]> = {}) {
  const props = {
    items,
    latest: {},
    history: {},
    selected: 'AAPL',
    onSelect: vi.fn(),
    onAdd: vi.fn().mockResolvedValue(undefined),
    onRemove: vi.fn().mockResolvedValue(undefined),
    error: null,
    ...overrides,
  };
  render(<Watchlist {...props} />);
  return props;
}

describe('Watchlist', () => {
  it('renders each ticker with its price', () => {
    renderList();
    expect(screen.getByText('AAPL')).toBeTruthy();
    expect(screen.getByTestId('price-TSLA').textContent).toBe('250.50');
  });

  it('prefers the live SSE price over the snapshot price', () => {
    renderList({
      latest: {
        AAPL: {
          ticker: 'AAPL', price: 191.5, previous_price: 190.1, timestamp: 0,
          change: 1.4, change_percent: 0.7, direction: 'up',
        },
      },
    });
    expect(screen.getByTestId('price-AAPL').textContent).toBe('191.50');
  });

  it('selects a ticker on click', () => {
    const props = renderList();
    fireEvent.click(screen.getByTestId('watchlist-row-TSLA'));
    expect(props.onSelect).toHaveBeenCalledWith('TSLA');
  });

  it('submits an uppercased ticker from the add form', async () => {
    const props = renderList();
    fireEvent.change(screen.getByLabelText('Add ticker to watchlist'), { target: { value: 'pypl' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    expect(props.onAdd).toHaveBeenCalledWith('PYPL');
  });
});
