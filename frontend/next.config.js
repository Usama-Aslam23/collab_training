/** @type {import('next').NextConfig} */
const path = require("path");

const openingApiOrigin = process.env.OPENING_API_URL ?? "http://127.0.0.1:8000";
const analysisApiOrigin = process.env.ANALYSIS_API_URL ?? "http://127.0.0.1:8001";

const nextConfig = {
  transpilePackages: ["@chessapp/board"],
  outputFileTracingRoot: path.join(__dirname, ".."),
  experimental: {
    externalDir: true,
  },
  webpack: (config) => {
    config.resolve.alias["@chessapp/board"] = path.join(__dirname, "../shared/chess-board/src");
    return config;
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

module.exports = nextConfig;
