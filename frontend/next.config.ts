import type { NextConfig } from "next";

const config: NextConfig = {
  output: "standalone",
  // o navegador fala só com o Next; o backend não precisa ficar exposto
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${process.env.BACKEND_URL ?? "http://localhost:8000"}/api/:path*` }];
  },
  // a primeira avaliação carrega os modelos de visão
  experimental: { proxyTimeout: 180_000 },
};

export default config;
