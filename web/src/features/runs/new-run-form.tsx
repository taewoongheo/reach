"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import { useCreateRun } from "./queries";

export function NewRunForm() {
  const router = useRouter();
  const [exercise, setExercise] = useState("");
  const createRun = useCreateRun();

  function submit(event: FormEvent) {
    event.preventDefault();
    createRun.mutate(exercise, {
      onSuccess: (run) => router.push(`/runs/${run.id}`),
    });
  }

  return (
    <form onSubmit={submit} className="mb-8 rounded-xl border p-5">
      <label htmlFor="exercise" className="text-sm font-medium">
        What happens after 10{" "}
        <span className="underline">{exercise || "…"}</span> days?
      </label>
      <div className="mt-3 flex max-w-md gap-2">
        <Input
          id="exercise"
          value={exercise}
          onChange={(event) => setExercise(event.target.value)}
          placeholder="운동 이름 (영어). 예: hip thrust"
          // The same as in server/app/planning/schema.py
          pattern="[A-Za-z][A-Za-z\-]*( +[A-Za-z\-]+){0,7} *"
          title="영어로 여덟 단어까지. 대사에 그대로 들어갑니다."
          maxLength={60}
          required
        />
        <Button type="submit" disabled={createRun.isPending}>
          기획 시작
        </Button>
      </div>
      {createRun.error && (
        <p role="alert" className="text-destructive mt-2 text-sm">
          {createRun.error.message}
        </p>
      )}
    </form>
  );
}
