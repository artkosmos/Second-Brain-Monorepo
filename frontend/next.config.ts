import type { NextConfig } from "next";

if (!process.env.API_BASE) {
  throw new Error("API_BASE is not set");
}

const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return {
      // After Next pages/static: unmatched paths go to the API.
      fallback: [
        { source: "/:path*", destination: `${process.env.API_BASE}/:path*` },
      ],
    };
  },
};

export default nextConfig;
