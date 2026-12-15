import { describe, expect, it } from 'vitest';
import { pnlColor } from '@/components/Heatmap';

describe('pnlColor', () => {
  it('uses green for gains and red for losses', () => {
    expect(pnlColor(3)).toContain('38, 162, 105');
    expect(pnlColor(-3)).toContain('229, 72, 77');
  });

  it('gets stronger as the move approaches 5 percent', () => {
    const alpha = (c: string) => Number(c.match(/, ([\d.]+)\)$/)?.[1]);
    expect(alpha(pnlColor(5))).toBeGreaterThan(alpha(pnlColor(1)));
    expect(alpha(pnlColor(20))).toBeCloseTo(alpha(pnlColor(5)));
  });
});
