import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FLASH_MS, usePriceFlash } from '@/hooks/usePriceFlash';

describe('usePriceFlash', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('does not flash on the first value', () => {
    const { result } = renderHook(({ v }) => usePriceFlash(v), { initialProps: { v: 100 } });
    expect(result.current).toBeNull();
  });

  it('flashes up on an increase and clears after 500ms', () => {
    const { result, rerender } = renderHook(({ v }) => usePriceFlash(v), { initialProps: { v: 100 } });
    rerender({ v: 101 });
    expect(result.current).toBe('up');
    act(() => {
      vi.advanceTimersByTime(FLASH_MS);
    });
    expect(result.current).toBeNull();
  });

  it('flashes down on a decrease', () => {
    const { result, rerender } = renderHook(({ v }) => usePriceFlash(v), { initialProps: { v: 100 } });
    rerender({ v: 99 });
    expect(result.current).toBe('down');
  });
});
