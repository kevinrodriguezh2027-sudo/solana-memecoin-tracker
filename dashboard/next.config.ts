import type { NextConfig } from "next";

const isStaticExport = process.env.NEXT_STATIC_EXPORT === "1";

const nextConfig: NextConfig = {
  ...(isStaticExport ? { output: "export" } : {}),
  images: { unoptimized: true },
  ...(!isStaticExport
    ? {
        async rewrites() {
          const target = (process.env.TRADING_API_INTERNAL || "http://127.0.0.1:8787").replace(/\/+$/, "");
          return [{ source: "/bot-api/:path*", destination: `${target}/api/:path*` }];
        },
      }
    : {}),
};

export default nextConfig;
