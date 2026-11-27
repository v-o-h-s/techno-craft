import type { NextConfig } from "next";

const API_URL = process.env.SPECTRAL_API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // The badge collides with the sidebar's user menu in one direction or the other.
  devIndicators: false,
  experimental: {
    // Batches of call recordings go through the /api and /v1 rewrites to FastAPI.
    proxyClientMaxBodySize: "500mb",
    // Assistant answers stream for minutes when the model is slow.
    proxyTimeout: 600_000,
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${API_URL}/api/:path*` },
      // Public API for companies' own systems (API-key auth), served on the same origin.
      { source: "/v1/:path*", destination: `${API_URL}/v1/:path*` },
    ];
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
