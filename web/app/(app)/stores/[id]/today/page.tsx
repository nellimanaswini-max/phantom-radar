import { Suspense } from "react";
import { DailyListSkeleton } from "@/components/retail/DailyListSkeleton";
import { TodayWorkspace } from "@/components/retail/TodayWorkspace";

async function StoreTodayContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <TodayWorkspace routeStoreId={decodeURIComponent(id)} />;
}

export default function StoreTodayPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<DailyListSkeleton rows={6} />}>
      <StoreTodayContent params={params} />
    </Suspense>
  );
}
