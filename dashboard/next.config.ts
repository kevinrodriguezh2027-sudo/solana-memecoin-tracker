import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Static export: the dashboard is fully client-side and reads its data from the tracker API
  output: "export",
  images: { unoptimized: true },
};

export default nextConfig;
