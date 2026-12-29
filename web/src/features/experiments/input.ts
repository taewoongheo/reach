import type { StepFormat } from "./queries";

export type Input = Record<string, unknown>;

type Reading =
  { input: Input; problem: null } | { input: null; problem: string };

/** Turn what someone typed into an input, or say why it isn't one. */
export function readInput(text: string): Reading {
  try {
    const input: unknown = JSON.parse(text);
    if (typeof input === "object" && input !== null && !Array.isArray(input))
      return { input: input as Input, problem: null };
    return { input: null, problem: "{ }로 감싼 값이어야 합니다." };
  } catch (error) {
    const reason = error instanceof Error ? error.message : String(error);
    return { input: null, problem: `JSON이 아닙니다: ${reason}` };
  }
}

/** The names the step can't do without. */
function requiredFields(format: StepFormat) {
  return (format.input_schema.required ?? []) as string[];
}

export function missingFields(format: StepFormat, input: Input) {
  return requiredFields(format).filter(
    (name) => input[name] === undefined || input[name] === null,
  );
}

/** Something to start from when there is no content to take the values from. */
export function emptyInput(format: StepFormat): Input {
  return Object.fromEntries(requiredFields(format).map((name) => [name, null]));
}
