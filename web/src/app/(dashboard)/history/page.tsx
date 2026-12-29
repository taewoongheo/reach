import { PageHeader } from "@/components/page-header";
import { RunHistory } from "@/features/runs/run-history";

export default function HistoryPage() {
  return (
    <>
      <PageHeader
        title="기록"
        description="실행을 누르면 단계마다 나온 결과와 프롬프트를 다시 볼 수 있습니다."
      />
      <RunHistory />
    </>
  );
}
