import type { BaseLayoutProps } from 'fumadocs-ui/layouts/shared';

const basePath = process.env.NEXT_PUBLIC_BASE_PATH ?? '';

export function baseOptions(): BaseLayoutProps {
  return {
    nav: {
      title: (
        <span className="flex items-center gap-2">
          <img src={`${basePath}/brand/cohors-emblem.webp`} alt="" className="h-9 w-auto" />
          <span className="font-serif text-xs font-bold tracking-[0.12em]">COHORS</span>
        </span>
      ),
    },
    githubUrl: 'https://github.com/rluders/cohors-game-demo',
  };
}
