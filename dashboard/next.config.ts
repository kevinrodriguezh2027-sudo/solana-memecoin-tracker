import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";

const nextConfig: NextConfig = {
  // Production builds use static export (`out/`) for Vercel; dev mode proxies `/bot-api/*` to the local Python engine.
  ...(isDev ? {} : { output: "export" }),
  images: { unoptimized: true },
  ...(isDev
    ? {
        async rewrites() {
          const target = (process.env.TRADING_API_INTERNAL || "http://127.0.0.1:8787").replace(/\/+$/, "");
          return [
            { source: "/bot-api/:path*", destination: `${target}/api/:path*` },
            { source: "/api/:path*", destination: `${target}/api/:path*` },
          ];
        },
      }
    : {}),
};

export default nextConfig;
