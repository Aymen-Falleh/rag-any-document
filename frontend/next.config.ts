import type { NextConfig } from "next";

// The browser talks to /api/*, which Next proxies to FastAPI. Same origin means the
// httpOnly auth cookie just works, with no CORS or third-party cookie issues.
const BACKEND = process.env.BACKEND_URL ?? "http://localhost:8000";

const config: NextConfig = {
  output: "standalone",
  experimental: {
    // The proxy's defaults break real use: bodies are cut at 10 MB (the API accepts 50 MB files)
    // and a stream is dropped after 30 s of silence, which a slow free-tier model can exceed.
    middlewareClientMaxBodySize: "55mb",
    proxyTimeout: 180_000,
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND}/:path*` }];
  },
};

export default config;
