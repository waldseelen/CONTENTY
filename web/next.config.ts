import path from "node:path";
import type { NextConfig } from "next";

const config: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // The repo root has its own lockfile; pin the app root so Next does not guess.
  turbopack: { root: path.resolve(import.meta.dirname) },
};

export default config;
