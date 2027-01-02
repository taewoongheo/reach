import { Suspense } from "react";

import { Page } from "@/components/page";
import { Calendar } from "@/features/contents/calendar";

export default function CalendarPage() {
  return (
    <Page
      title="캘린더"
      description="올릴 날을 정하고, 올린 뒤에는 주소와 성과를 적습니다."
    >
      {/* Today is known only at request time. */}
      <Suspense>
        <Calendar />
      </Suspense>
    </Page>
  );
}
