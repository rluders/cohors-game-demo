import Link from 'next/link';

export default function HomePage() {
  return (
    <main className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden px-6 py-24">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-cyan-950/10 via-background to-background"
      />
      <div className="mx-auto flex w-full max-w-4xl flex-col items-start gap-8">
        <p className="text-sm font-semibold uppercase tracking-[0.32em] text-fd-muted-foreground">
          An open-source real-time strategy game
        </p>
        <div className="space-y-5">
          <h1 className="max-w-3xl text-5xl font-bold tracking-tight sm:text-7xl">
            COHORS
            <span className="mt-2 block text-2xl font-medium tracking-[0.18em] text-fd-muted-foreground sm:text-3xl">
              AGE OF THE RIFT
            </span>
          </h1>
          <p className="max-w-2xl text-lg leading-8 text-fd-muted-foreground">
            Two powers. One awakened force. A world on the edge of transformation.
            Explore the game design, factions, world, and visual direction behind
            the first playable vertical slice.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Link
            href="/docs"
            className="inline-flex h-11 items-center rounded-lg bg-fd-primary px-5 text-sm font-semibold text-fd-primary-foreground transition-opacity hover:opacity-90"
          >
            Explore the documentation
          </Link>
          <a
            href="https://github.com/rluders/cohors-game-demo"
            className="inline-flex h-11 items-center rounded-lg border border-fd-border px-5 text-sm font-semibold transition-colors hover:bg-fd-accent"
            target="_blank"
            rel="noreferrer"
          >
            View on GitHub
          </a>
        </div>
        <div className="mt-12 grid w-full gap-4 border-t border-fd-border pt-8 sm:grid-cols-3">
          <div>
            <p className="text-2xl font-semibold">02</p>
            <p className="mt-1 text-sm text-fd-muted-foreground">Playable factions</p>
          </div>
          <div>
            <p className="text-2xl font-semibold">08</p>
            <p className="mt-1 text-sm text-fd-muted-foreground">Initial units</p>
          </div>
          <div>
            <p className="text-2xl font-semibold">01</p>
            <p className="mt-1 text-sm text-fd-muted-foreground">Focused skirmish map</p>
          </div>
        </div>
      </div>
    </main>
  );
}
