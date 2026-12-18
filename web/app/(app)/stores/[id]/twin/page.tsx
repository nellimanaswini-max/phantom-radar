import { Suspense } from "react";
import { DailyListSkeleton } from "@/components/retail/DailyListSkeleton";
import { StoreTwinWorkspace } from "@/components/retail/StoreTwinWorkspace";

async function StoreTwinContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <StoreTwinWorkspace routeStoreId={decodeURIComponent(id)} />;
}

export default function StoreTwinPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<DailyListSkeleton rows={6} />}>
      <StoreTwinContent params={params} />
    </Suspense>
  );
}
