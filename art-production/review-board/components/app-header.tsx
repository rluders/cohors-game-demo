import Link from "next/link";

/** The bar on top of every page. */
export function AppHeader({ page, children }: { page: "review" | "factory"; children?: React.ReactNode }) {
  const tab = (id: string, href: string, label: string) => (
    <Link href={href} aria-current={page === id ? "page" : undefined}
      className={`flex h-full items-center border-b-2 px-1 text-sm font-medium transition-colors ${page === id ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground"}`}>
      {label}
    </Link>
  );
  return (
    <header className="flex h-14 shrink-0 items-center gap-6 border-b bg-card/50 px-5">
      <span className="text-sm font-semibold tracking-tight">Cohors <span className="font-normal text-muted-foreground">assets</span></span>
      <nav aria-label="Pages" className="flex h-full gap-5">{tab("review", "/", "Review")}{tab("factory", "/factory", "Factory")}</nav>
      <div className="ml-auto flex items-center gap-2">{children}</div>
    </header>
  );
}
