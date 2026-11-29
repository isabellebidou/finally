import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";

const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  // Gzip buffers the proxied SSE stream in `next dev`; production is served by FastAPI.
  compress: false,
  // Dev-only convenience: proxy /api to a local backend. Ignored by the static export.
  ...(isDev && {
    async rewrites() {
      const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
      return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
    },
  }),
};

export default nextConfig;
