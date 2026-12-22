import type { NextConfig } from "next";
const config: NextConfig = {
  devIndicators: false,
  turbopack: {
    root: process.cwd(),
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
  async rewrites() {
    return [
      {
        source: "/gateway/:path*",
        destination:
          (process.env.CAMPUS_API_ORIGIN || "http://127.0.0.1:8000") +
          "/api/v1/:path*",
      },
    ];
  },
};
export default config;
