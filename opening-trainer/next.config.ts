import type { NextConfig } from "next";

/** Unified platform API (courses, prep, coach, games, analysis). */
const platformApiOrigin =
  process.env.PLATFORM_API_URL ??
  process.env.OPENING_API_URL ??
  process.env.ANALYSIS_API_URL ??
  "http://127.0.0.1:8000";
const openingApiOrigin = platformApiOrigin;
const analysisApiOrigin = platformApiOrigin;

const nextConfig: NextConfig = {
  experimental: {
    proxyTimeout: 5 * 60 * 1000,
    externalDir: true,
  },
  async rewrites() {
    return [
      {
        source: "/opening-api/:path*",
        destination: `${openingApiOrigin.replace(/\/$/, "")}/:path*`,
      },
      {
        source: "/analysis-api/:path*",
        destination: `${analysisApiOrigin.replace(/\/$/, "")}/:path*`,
      },
    ];
  },
};

export default nextConfig;
