import { useId, useState, type ReactNode } from "react";

import { Input } from "@/components/ui/input";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";

import { clamp } from "./edits";

export function Field({
  label,
  children,
}: {
  label: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="grid min-w-0 gap-1">
      <label htmlFor={id} className="text-muted-foreground text-xs">
        {label}
      </label>
      {children(id)}
    </div>
  );
}

export function NumberField({
  label,
  value,
  onChange,
  min,
  max,
  step = 1,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
  step?: number;
}) {
  // While typing, the text may not be a number yet, such as "" or "-".
  const [draft, setDraft] = useState<string | null>(null);

  function change(text: string) {
    setDraft(text);
    if (text !== "" && Number.isFinite(Number(text)))
      onChange(clamp(Number(text), min, max));
  }

  return (
    <Field label={label}>
      {(id) => (
        <Input
          id={id}
          type="number"
          className="h-8 tabular-nums"
          value={draft ?? Number(value.toFixed(2))}
          min={min}
          max={max}
          step={step}
          onChange={(event) => change(event.target.value)}
          onBlur={() => setDraft(null)}
        />
      )}
    </Field>
  );
}

export function ColorField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Field label={label}>
      {(id) => (
        <div className="flex items-center gap-2">
          <input
            id={id}
            type="color"
            value={value}
            onChange={(event) => onChange(event.target.value)}
            className="size-8 shrink-0 cursor-pointer rounded border"
          />
          <span className="font-mono text-xs">{value}</span>
        </div>
      )}
    </Field>
  );
}

export function SelectField<Value extends string | number>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: Value;
  options: [value: Value, label: string][];
  onChange: (value: Value) => void;
}) {
  return (
    <Field label={label}>
      {(id) => (
        <NativeSelect
          id={id}
          className="w-full"
          value={value}
          onChange={(event) => onChange(options[event.target.selectedIndex][0])}
        >
          {options.map(([value, label]) => (
            <NativeSelectOption key={value} value={value}>
              {label}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      )}
    </Field>
  );
}
