import type { NextConfig } from "next";

const API_URL = process.env.SPECTRAL_API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // The badge collides with the sidebar's user menu in one direction or the other.
  devIndicators: false,
  experimental: {
    // Batches of call recordings go through the /api rewrite to FastAPI.
    proxyClientMaxBodySize: "500mb",
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
