"use client";

import { useSearchParams } from "next/navigation";

import { PlanList } from "./plan-list";
import { PlanView } from "./plan-view";
import { usePlan, usePlans } from "./queries";
import { StartForm } from "./start-form";

/** Starts plan loops, and shows what came out of each: the script first, then how it came about. */
export function Plans() {
  const { data: plans, error } = usePlans();
  const openId = useSearchParams().get("id") ?? plans?.[0]?.id;
  const open = usePlan(openId);

  return (
    <div data-full-bleed className="flex h-svh">
      <aside className="flex w-80 shrink-0 flex-col overflow-y-auto border-r">
        <header className="border-b px-5 pt-7 pb-5">
          <h1 className="text-xl font-semibold tracking-tight">기획</h1>
          <p className="text-muted-foreground mt-1 text-sm">
            모아 둔 영상과 논문에서 주제를 찾아 대본까지 씁니다.
          </p>
          <StartForm />
        </header>
        <Problem error={error} />
        {plans?.length === 0 && (
          <p className="text-muted-foreground p-5 text-sm">
            아직 기획이 없습니다.
          </p>
        )}
        {plans && <PlanList plans={plans} openId={openId} />}
      </aside>
      <div className="min-w-0 flex-1 overflow-y-auto">
        <Problem error={open.error} />
        {/* The key starts the forms over when another plan is opened. */}
        {open.data && <PlanView key={open.data.id} plan={open.data} />}
      </div>
    </div>
  );
}

function Problem({ error }: { error: Error | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-destructive p-5 text-sm">
      불러오지 못했습니다: {error.message}
    </p>
  );
}
