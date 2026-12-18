import { Suspense } from "react";
import { DailyListSkeleton } from "@/components/retail/DailyListSkeleton";
import { GuidedTourWorkspace } from "@/components/retail/GuidedTourWorkspace";

export default function GuidedTourPage() {
  return (
    <Suspense fallback={<DailyListSkeleton rows={6} />}>
      <GuidedTourWorkspace />
    </Suspense>
  );
}
