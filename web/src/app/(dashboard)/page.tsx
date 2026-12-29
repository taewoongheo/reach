import { PageHeader } from "@/components/page-header";
import { NewRunForm } from "@/features/runs/new-run-form";
import { RunList } from "@/features/runs/run-list";

export default function ProductionPage() {
  return (
    <>
      <PageHeader
        title="제작"
        description="운동을 넣으면 기획안이 나오고, 승인하면 영상이 만들어집니다."
      />
      <NewRunForm />
      <RunList />
    </>
  );
}
