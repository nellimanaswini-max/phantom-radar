import type { Metadata } from "next";
import { StageLabClient } from "@/components/stage/StageLabClient";

export const metadata: Metadata = {
  title: "Stage Lab — Phantom Radar Internal 3D Verification",
  robots: {
    index: false,
    follow: false,
  },
};

export default function StageLabPage() {
  return <StageLabClient />;
}
