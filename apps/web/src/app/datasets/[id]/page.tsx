import { Suspense } from "react";
import { DatasetView } from "./dataset-view";

async function DatasetParamsBoundary({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <DatasetView datasetId={id} />;
}

export default function DatasetDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-slate-400">
          Đang tải trang Dataset...
        </div>
      }
    >
      <DatasetParamsBoundary params={params} />
    </Suspense>
  );
}
