import { Platform } from 'react-native';

export const Theme = {
  colors: {
    background: '#EEF9F1',      // --color-paper (light mint paper)
    card: '#FFFFFF',            // --color-paper-2 (elevated white card)
    cardSecondary: '#E4F4EB',   // --color-paper-3 (slightly darker tint)
    text: '#15352D',            // --color-ink (dark ink)
    textSecondary: '#2C3E3A',   // --color-ink-2 (secondary text)
    textMuted: '#57706A',       // --color-muted (grey-green label text)
    border: '#E4EAE7',          // --color-rule-2 (soft gray-green divider)
    borderStrong: '#CBD5E1',    // strong input border
    accent: '#10B981',          // --color-accent (emerald green primary)
    accentStrong: '#137652',    // --color-accent-strong (active solid green)
    accentSoft: '#E6FAF0',      // --color-accent-soft (emerald tint)
    success: '#10B981',
    warning: '#F59E0B',
    warningSoft: '#FEF3C7',
    danger: '#EF4444',
    dangerSoft: '#FEE2E2',
  },
  radius: {
    sm: 8,
    md: 12,
    lg: 20,
    full: 9999,
  },
  fonts: {
    display: Platform.OS === 'ios' ? 'System' : 'sans-serif',
    body: Platform.OS === 'ios' ? 'System' : 'sans-serif',
  }
};
