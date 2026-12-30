import Link from 'next/link';

const basePath = process.env.NEXT_PUBLIC_BASE_PATH ?? '';

export default function HomePage() {
  return (
    <main className="relative isolate flex min-h-screen flex-col overflow-hidden bg-fd-background text-fd-foreground">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_50%_0%,rgba(23,102,150,0.16),transparent_48%),linear-gradient(135deg,transparent_55%,rgba(226,157,92,0.08))]" />
      <header className="mx-auto flex w-full max-w-7xl items-center justify-between px-6 py-6 lg:px-10">
        <Link href="/" aria-label="Cohors home" className="flex items-center gap-3">
          <img src={`${basePath}/brand/cohors-emblem.webp`} alt="" className="h-11 w-auto" />
          <span className="font-serif text-sm font-bold tracking-[0.2em] text-fd-foreground">COHORS</span>
        </Link>
        <a href="https://github.com/rluders/cohors-game-demo" target="_blank" rel="noreferrer" className="rounded-sm border border-fd-border px-4 py-2 text-xs font-semibold uppercase tracking-[0.14em] text-fd-muted-foreground transition-colors hover:border-fd-primary hover:text-fd-foreground">GitHub ↗</a>
      </header>

      <section className="mx-auto flex w-full max-w-7xl flex-1 flex-col justify-center px-6 pb-20 pt-12 lg:px-10 lg:pb-28">
        <div className="grid items-center gap-14 lg:grid-cols-[1.1fr_0.9fr]">
          <div className="max-w-3xl">
            <p className="mb-7 flex items-center gap-3 font-mono text-xs font-medium uppercase tracking-[0.22em] text-fd-primary">
              <span className="h-px w-8 bg-fd-primary" />
              An open-source real-time strategy game
            </p>
            <img src={`${basePath}/brand/cohors-wordmark.webp`} alt="Cohors" className="mb-8 w-full max-w-[650px]" />
            <p className="max-w-2xl text-lg leading-8 text-fd-muted-foreground sm:text-xl">
              Two powers. One awakened force. A world on the edge of transformation.
              Explore the game design, factions, world, and visual direction behind
              the first playable vertical slice.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <Link href="/docs/download" className="inline-flex h-12 items-center rounded-sm bg-fd-primary px-6 text-sm font-bold text-fd-primary-foreground transition-transform hover:-translate-y-0.5">
                Download <span aria-hidden="true" className="ml-3">↓</span>
              </Link>
              <Link href="/docs" className="inline-flex h-12 items-center rounded-sm border border-fd-border px-6 text-sm font-semibold text-fd-foreground transition-colors hover:bg-fd-accent">
                Explore the documentation <span aria-hidden="true" className="ml-3">→</span>
              </Link>
              <a href="https://github.com/rluders/cohors-game-demo" className="inline-flex h-12 items-center rounded-sm border border-fd-border px-6 text-sm font-semibold text-fd-foreground transition-colors hover:bg-fd-accent" target="_blank" rel="noreferrer">
                View source on GitHub
              </a>
            </div>
          </div>

          <div className="relative mx-auto flex w-full max-w-md items-center justify-center">
            <div aria-hidden="true" className="absolute aspect-square w-[92%] rounded-full border border-[#E29D5C]/30 shadow-[0_0_100px_rgba(23,102,150,0.18)]" />
            <div aria-hidden="true" className="absolute aspect-square w-[76%] rounded-full border border-fd-primary/20" />
            <img src={`${basePath}/brand/cohors-emblem.webp`} alt="Cohors crowned Aether crystal emblem" className="relative w-[78%] drop-shadow-[0_24px_48px_rgba(0,0,0,0.35)]" />
            <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 whitespace-nowrap font-mono text-[10px] uppercase tracking-[0.3em] text-fd-muted-foreground">The Rift is awakening</span>
          </div>
        </div>

        <div className="mt-24 grid gap-px border border-fd-border bg-fd-border sm:grid-cols-3">
          <div className="bg-fd-background p-6 sm:p-8"><p className="font-serif text-4xl text-fd-primary">02</p><p className="mt-2 font-mono text-[11px] uppercase tracking-[0.18em] text-fd-muted-foreground">Playable factions</p></div>
          <div className="bg-fd-background p-6 sm:p-8"><p className="font-serif text-4xl text-fd-primary">12</p><p className="mt-2 font-mono text-[11px] uppercase tracking-[0.18em] text-fd-muted-foreground">Playable units</p></div>
          <div className="bg-fd-background p-6 sm:p-8"><p className="font-serif text-4xl text-fd-primary">01</p><p className="mt-2 font-mono text-[11px] uppercase tracking-[0.18em] text-fd-muted-foreground">Focused skirmish map</p></div>
        </div>
      </section>
      <footer className="border-t border-fd-border px-6 py-5 text-center font-mono text-[10px] uppercase tracking-[0.18em] text-fd-muted-foreground">
        Cohors: Age of the Rift · Official project archive
      </footer>
    </main>
  );
}
