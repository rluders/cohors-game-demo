import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  // A test board or a build beside the running dev server needs a folder of its own.
  distDir: process.env.BOARD_DIST_DIR ?? ".next",
  cacheComponents: true,
  partialPrefetching: true,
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
