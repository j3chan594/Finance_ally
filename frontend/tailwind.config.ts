import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        terminal: {
          bg: '#0d1117',
          panel: '#161b22',
          raised: '#1c2330',
          border: '#30363d',
          text: '#c9d1d9',
          muted: '#8b949e',
          accent: '#ecad0a',
          blue: '#209dd7',
          purple: '#753991',
          up: '#26a269',
          down: '#e5484d',
        },
      },
      fontFamily: {
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
};

export default config;
