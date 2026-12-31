import type { Metadata, Viewport } from "next";
import { Fustat } from "next/font/google";
import { Nav } from "./nav";
import "./globals.css";

const font = Fustat({ subsets: ["latin"], variable: "--font" });

export const metadata: Metadata = { title: "Análise de thumbnails e títulos" };
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR" className={font.variable}>
      <body>
        <Nav />
        <main>{children}</main>
      </body>
    </html>
  );
}
