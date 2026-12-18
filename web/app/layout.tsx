import type { Metadata } from "next";
import localFont from "next/font/local";
import { type ReactNode } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { RouteTransition } from "@/components/layout/RouteTransition";
import { StoreShellProvider } from "@/components/layout/StoreShellContext";
import { QueryProvider } from "@/components/providers/QueryProvider";
import { TooltipProvider } from "@/components/ui/Tooltip";
import { DataSourceProvider } from "@/lib/data/DataSourceContext";
import { Stage } from "@/three/Stage";
import "./globals.css";

const bricolage = localFont({
  src: "../node_modules/@fontsource-variable/bricolage-grotesque/files/bricolage-grotesque-latin-wght-normal.woff2",
  variable: "--font-bricolage",
  display: "swap",
  weight: "200 800",
});

const dmSans = localFont({
  src: "../node_modules/@fontsource-variable/dm-sans/files/dm-sans-latin-wght-normal.woff2",
  variable: "--font-dm-sans",
  display: "swap",
  weight: "100 1000",
});

const jetbrainsMono = localFont({
  src: "../node_modules/@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2",
  variable: "--font-jetbrains-mono",
  display: "swap",
  weight: "100 800",
});

export const metadata: Metadata = {
  title: "Phantom Radar — Shadow Shelf Dispatch",
  description:
    "Daily top-20 phantom stock-out shelf check preview on a swappable typed data layer.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      className={`${bricolage.variable} ${dmSans.variable} ${jetbrainsMono.variable} h-full antialiased`}
    >
      <body className="min-h-full">
        <QueryProvider>
          <DataSourceProvider>
            <TooltipProvider>
              <StoreShellProvider>
                <Stage>
                  <RouteTransition>
                    <AppShell>{children}</AppShell>
                  </RouteTransition>
                </Stage>
              </StoreShellProvider>
            </TooltipProvider>
          </DataSourceProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
