import type { NextConfig } from "next";

// The browser always calls /api/... on the frontend; Next.js passes it to the backend.
// Local: http://localhost:8000. On a server set BACKEND_URL (for example http://127.0.0.1:8000) before "npm run build".
const BACKEND_URL = (process.env.BACKEND_URL || "http://localhost:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
};

export default nextConfig;
