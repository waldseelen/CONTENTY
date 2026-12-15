import type { Metadata } from "next";
import { cookies } from "next/headers";
import { LiveRefresh } from "@/components/LiveRefresh";
import { Nav } from "@/components/Nav";
import "./globals.css";
import "./components.css";
import "./job.css";

export const metadata: Metadata = {
  title: { default: "CONTENTY", template: "%s - CONTENTY" },
  description: "Review local CONTENTY jobs and leave editorial feedback",
};

export default async function RootLayout({ children }: { children: React.ReactNode }): Promise<React.JSX.Element> {
  const theme = (await cookies()).get("theme")?.value;
  return (
    <html lang="en" data-theme={theme === "light" || theme === "dark" ? theme : undefined}>
      <body>
        <a href="#main" className="skip">Skip to content</a>
        <div className="shell">
          <Nav />
          <main id="main" className="main">{children}</main>
        </div>
        <LiveRefresh />
      </body>
    </html>
  );
}
