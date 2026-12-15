'use client';

import { formatMoney } from '@/lib/format';
import type { ConnectionStatus } from '@/lib/types';

interface HeaderProps {
  totalValue: number;
  cash: number;
  status: ConnectionStatus;
}

const STATUS_STYLE: Record<ConnectionStatus, { color: string; label: string }> = {
  connected: { color: 'bg-terminal-up', label: 'Live' },
  reconnecting: { color: 'bg-terminal-accent', label: 'Reconnecting' },
  disconnected: { color: 'bg-terminal-down', label: 'Disconnected' },
};

export function Header({ totalValue, cash, status }: HeaderProps) {
  const style = STATUS_STYLE[status];
  return (
    <header className="flex items-center justify-between border-b border-terminal-border bg-terminal-panel px-4 py-2">
      <div className="flex items-baseline gap-2">
        <span className="font-mono text-lg font-bold text-terminal-accent">FinAlly</span>
        <span className="hidden text-xs text-terminal-muted sm:inline">AI trading workstation</span>
      </div>
      <div className="flex items-center gap-6 font-mono text-sm">
        <Stat label="Portfolio" value={formatMoney(totalValue)} testId="total-value" />
        <Stat label="Cash" value={formatMoney(cash)} testId="cash-balance" />
        <div className="flex items-center gap-2" title={style.label} data-testid="connection-status" data-status={status}>
          <span className={`inline-block h-2.5 w-2.5 rounded-full ${style.color}`} />
          <span className="text-xs text-terminal-muted">{style.label}</span>
        </div>
      </div>
    </header>
  );
}

function Stat({ label, value, testId }: { label: string; value: string; testId: string }) {
  return (
    <div className="flex items-baseline gap-2">
      <span className="text-xs uppercase tracking-wider text-terminal-muted">{label}</span>
      <span className="text-terminal-text" data-testid={testId}>
        {value}
      </span>
    </div>
  );
}
