"use client";

import {
  DndContext,
  PointerSensor,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { ContentChip } from "./content-chip";
import { ContentSheet } from "./content-sheet";
import { dayOf, daysOfPage } from "./days";
import { NewContentSheet } from "./new-content-sheet";
import {
  useChangeContent,
  useContents,
  useUndatedContents,
  type Content,
} from "./queries";

const WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"];
const UNDATED = "undated";

export function Calendar() {
  const [shown, setShown] = useState(thisMonth);
  const [openId, setOpenId] = useState<string | null>(null);
  const [newDay, setNewDay] = useState<string | null>(null);
  const changeContent = useChangeContent();

  const days = daysOfPage(shown.year, shown.month);
  const { data: contents = [], error } = useContents(
    days[0],
    days[days.length - 1],
  );
  const { data: undated = [] } = useUndatedContents();
  // Looked up again on every render, so the sheet always shows the saved state.
  const open = [...contents, ...undated].find(({ id }) => id === openId);

  // A short press is a click. Only a pointer that moves starts a drag.
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
  );

  function plan({ active, over }: DragEndEvent) {
    if (!over) return;
    const scheduled_on = over.id === UNDATED ? null : String(over.id);
    changeContent.mutate({ id: String(active.id), changes: { scheduled_on } });
  }

  const problem = error ?? changeContent.error;
  return (
    // The id is fixed because the one dnd-kit makes up differs between server and browser.
    <DndContext id="calendar" sensors={sensors} onDragEnd={plan}>
      <MonthControls shown={shown} onShow={setShown} />
      {problem && (
        <p role="alert" className="text-destructive mb-3 text-sm">
          {problem.message}
        </p>
      )}
      <div className="flex items-start gap-5">
        <div className="min-w-0 flex-1 rounded-xl border">
          <div className="text-muted-foreground grid grid-cols-7 border-b text-xs">
            {WEEKDAYS.map((weekday) => (
              <span key={weekday} className="px-2 py-2">
                {weekday}
              </span>
            ))}
          </div>
          <div className="grid grid-cols-7">
            {days.map((day) => (
              <Day
                key={day}
                day={day}
                inMonth={Number(day.slice(5, 7)) === shown.month + 1}
                contents={contents.filter(
                  (content) => shownOn(content) === day,
                )}
                onOpen={setOpenId}
                onAdd={() => setNewDay(day)}
              />
            ))}
          </div>
        </div>
        <Undated contents={undated} onOpen={setOpenId} />
      </div>
      <ContentSheet content={open} onClose={() => setOpenId(null)} />
      <NewContentSheet day={newDay} onClose={() => setNewDay(null)} />
    </DndContext>
  );
}

function thisMonth() {
  const now = new Date();
  return { year: now.getFullYear(), month: now.getMonth() };
}

function shownOn(content: Content) {
  return content.published_on ?? content.scheduled_on;
}

function MonthControls({
  shown,
  onShow,
}: {
  shown: { year: number; month: number };
  onShow: (month: { year: number; month: number }) => void;
}) {
  function move(months: number) {
    const date = new Date(shown.year, shown.month + months, 1);
    onShow({ year: date.getFullYear(), month: date.getMonth() });
  }

  return (
    <div className="mb-3 flex items-center gap-1">
      <h2 className="mr-2 w-28 font-medium tabular-nums">
        {shown.year}년 {shown.month + 1}월
      </h2>
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="지난달"
        onClick={() => move(-1)}
      >
        <ChevronLeft />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="다음 달"
        onClick={() => move(1)}
      >
        <ChevronRight />
      </Button>
      <Button variant="outline" size="sm" onClick={() => onShow(thisMonth())}>
        이번 달
      </Button>
    </div>
  );
}

function Day({
  day,
  inMonth,
  contents,
  onOpen,
  onAdd,
}: {
  day: string;
  inMonth: boolean;
  contents: Content[];
  onOpen: (id: string) => void;
  onAdd: () => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: day });
  const isToday = day === dayOf(new Date());

  return (
    <section
      ref={setNodeRef}
      aria-label={day}
      className={cn(
        "group min-h-28 min-w-0 space-y-1 border-r border-b p-1.5 nth-[7n]:border-r-0 nth-last-[-n+7]:border-b-0 nth-last-7:rounded-bl-xl last:rounded-br-xl",
        !inMonth && "bg-surface-subtle",
        isOver && "bg-accent",
      )}
    >
      <div className="flex h-6 items-center justify-between">
        <time
          dateTime={day}
          className={cn(
            "grid h-5 min-w-5 place-items-center rounded-full px-1 text-xs tabular-nums",
            !inMonth && "text-muted-foreground",
            isToday && "bg-foreground text-background font-medium",
          )}
        >
          {Number(day.slice(8))}
        </time>
        <Button
          variant="ghost"
          size="icon-xs"
          aria-label={`${day}에 콘텐츠 추가`}
          className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
          onClick={onAdd}
        >
          <Plus />
        </Button>
      </div>
      {contents.map((content) => (
        <ContentChip key={content.id} content={content} onOpen={onOpen} />
      ))}
    </section>
  );
}

function Undated({
  contents,
  onOpen,
}: {
  contents: Content[];
  onOpen: (id: string) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: UNDATED });
  return (
    <aside
      ref={setNodeRef}
      aria-label="날짜 없는 콘텐츠"
      className={cn(
        "w-52 shrink-0 space-y-1.5 rounded-xl border p-3",
        isOver && "bg-accent",
      )}
    >
      <h2 className="text-sm font-medium">날짜 없음</h2>
      <p className="text-muted-foreground pb-1 text-xs">
        끌어서 날짜에 놓으세요.
      </p>
      {contents.map((content) => (
        <ContentChip key={content.id} content={content} onOpen={onOpen} />
      ))}
    </aside>
  );
}
