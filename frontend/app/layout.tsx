import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'FinAlly - AI Trading Workstation',
  description: 'Simulated trading workstation with an AI trading assistant.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-terminal-bg font-sans antialiased">{children}</body>
    </html>
  );
}
