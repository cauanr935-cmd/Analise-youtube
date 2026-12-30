import type { Metadata, Viewport } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = { title: "Análise de thumbnails e títulos" };
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <body>
        <nav>
          <Link href="/">Avaliador</Link>
          <Link href="/padroes">Padrões</Link>
          <Link href="/explorador">Explorador</Link>
          <Link href="/coleta">Coleta</Link>
          <Link href="/rotulagem">Rotulagem</Link>
        </nav>
        <main>{children}</main>
      </body>
    </html>
  );
}
