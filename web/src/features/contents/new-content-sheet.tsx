import type { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";

import { useCreateContent } from "./queries";

export function NewContentSheet({
  day,
  onClose,
}: {
  /** The day to plan for, or null to keep the sheet closed. */
  day: string | null;
  onClose: () => void;
}) {
  const createContent = useCreateContent();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    createContent.mutate(
      { exercise: String(form.get("exercise")), scheduled_on: day },
      { onSuccess: onClose },
    );
  }

  return (
    <Sheet open={day !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>콘텐츠 추가</SheetTitle>
          <SheetDescription>{day}에 올릴 예정으로 둡니다.</SheetDescription>
        </SheetHeader>
        <form onSubmit={submit} className="space-y-3 px-4">
          <label className="block space-y-1.5">
            <span className="text-sm font-medium">운동 이름 (영어)</span>
            <Input
              name="exercise"
              placeholder="hip thrust"
              pattern="[A-Za-z][A-Za-z \-]*"
              title="영어로 적어 주세요. 대사에 그대로 들어갑니다."
              maxLength={60}
              autoFocus
              required
            />
          </label>
          {createContent.error && (
            <p role="alert" className="text-destructive text-sm">
              {createContent.error.message}
            </p>
          )}
          <Button type="submit" disabled={createContent.isPending}>
            추가
          </Button>
        </form>
      </SheetContent>
    </Sheet>
  );
}
