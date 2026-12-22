import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import './globals.css';
import { Provider } from '@/components/provider';

export const metadata: Metadata = {
  title: {
    default: 'Cohors: Age of the Rift',
    template: '%s | Cohors: Age of the Rift',
  },
  description:
    'Official game design, worldbuilding, art direction, and production documentation for Cohors: Age of the Rift.',
  applicationName: 'Cohors: Age of the Rift',
  icons: {
    icon: [{ url: '/brand/cohors-emblem.webp', type: 'image/webp' }],
    shortcut: ['/brand/cohors-emblem.webp'],
  },
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#F4F1E9' },
    { media: '(prefers-color-scheme: dark)', color: '#0C1118' },
  ],
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="flex min-h-screen flex-col">
        <Provider>{children}</Provider>
      </body>
    </html>
  );
}
