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
    icon: [{ url: '/favicon.svg', type: 'image/svg+xml' }],
    shortcut: ['/favicon.svg'],
  },
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#f4f1e9' },
    { media: '(prefers-color-scheme: dark)', color: '#0b1118' },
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
