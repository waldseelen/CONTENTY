import Link from "next/link";

export type TabDef = { id: string; label: string };

export function Tabs({ base, tabs, active }: { base: string; tabs: TabDef[]; active: string }): React.JSX.Element {
  return (
    <nav aria-label="Sections" className="tabs">
      {tabs.map((t) => (
        <Link key={t.id} href={`${base}?tab=${t.id}`} className="tab" aria-current={t.id === active ? "page" : undefined} scroll={false}>
          {t.label}
        </Link>
      ))}
    </nav>
  );
}
