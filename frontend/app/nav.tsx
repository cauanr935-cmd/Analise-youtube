"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [["/", "Avaliador"], ["/padroes", "Padrões"], ["/explorador", "Explorador"],
  ["/coleta", "Coleta"], ["/rotulagem", "Rotulagem"]];

export function Nav() {
  const path = usePathname();
  return (
    <header>
      <nav>
        <span className="brand"><i aria-hidden="true" />thumblab</span>
        {LINKS.map(([href, name]) => (
          <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>{name}</Link>
        ))}
      </nav>
    </header>
  );
}
