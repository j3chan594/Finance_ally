'use client';

import { useEffect, useRef, useState } from 'react';

export const FLASH_MS = 500;

export type Flash = 'up' | 'down' | null;

/**
 * Returns 'up' or 'down' for FLASH_MS after the value changes, then null.
 * The first value seen does not flash.
 */
export function usePriceFlash(value: number | null | undefined): Flash {
  const [flash, setFlash] = useState<Flash>(null);
  const previous = useRef<number | null | undefined>(undefined);

  useEffect(() => {
    const before = previous.current;
    previous.current = value;
    if (value === null || value === undefined || before === undefined || before === null) {
      return;
    }
    if (value === before) return;

    setFlash(value > before ? 'up' : 'down');
    const timer = setTimeout(() => setFlash(null), FLASH_MS);
    return () => clearTimeout(timer);
  }, [value]);

  return flash;
}
