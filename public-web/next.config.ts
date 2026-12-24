import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  // Set explicitly; true changes prefetch behaviour.
  partialPrefetching: false,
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
