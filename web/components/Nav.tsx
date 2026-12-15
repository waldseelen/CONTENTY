"use client";

import { Clapperboard, FilePlus2, Layers } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ThemeToggle } from "./ThemeToggle";

const LINKS = [
  { href: "/", label: "Studio", Icon: Clapperboard },
  { href: "/platforms", label: "Platforms", Icon: Layers },
  { href: "/new", label: "New", Icon: FilePlus2 },
] as const;

function isActive(path: string, href: string): boolean {
  if (href === "/") return path === "/" || path.startsWith("/jobs") || path.startsWith("/channels");
  return path === href || path.startsWith(`${href}/`);
}

export function Nav(): React.JSX.Element {
  const path = usePathname();
  return (
    <header className="rail">
      <Link href="/" className="brand">CONTENTY</Link>
      <nav aria-label="Main" className="rail-nav">
        {LINKS.map(({ href, label, Icon }) => (
          <Link key={href} href={href} className="rail-link" aria-current={isActive(path, href) ? "page" : undefined}>
            <Icon size={16} aria-hidden="true" />
            <span>{label}</span>
          </Link>
        ))}
      </nav>
      <div className="rail-foot">
        <span className="badge badge-neutral">Local studio</span>
        <ThemeToggle />
      </div>
    </header>
  );
}
