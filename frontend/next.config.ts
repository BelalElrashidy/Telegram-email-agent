import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  turbopack: {
    root: "/Users/bilalabdelaal/Coding/Agentic-task/frontend",
  },
  async rewrites() {
    return [
      {
        source: "/api/chat/:path*",
        destination: "http://127.0.0.1:8000/api/chat/:path*/",
      },
      {
        source: "/api/workflows",
        destination: "http://127.0.0.1:8000/api/workflows/",
      },
      {
        source: "/api/telegram/webhook",
        destination: "http://127.0.0.1:8000/api/telegram/webhook/",
      },
    ];
  },
};

export default nextConfig;
