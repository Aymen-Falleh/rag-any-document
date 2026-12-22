import type { NextConfig } from "next";

// The browser talks to /api/*, which Next proxies to FastAPI. Same origin means the
// httpOnly auth cookie just works, with no CORS or third-party cookie issues.
const BACKEND = process.env.BACKEND_URL ?? "http://localhost:8000";

const config: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND}/:path*` }];
  },
};

export default config;
