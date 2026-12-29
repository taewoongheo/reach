import type { Schemas } from "@/lib/api-client";

import type { RunStatus, StepStatus } from "./queries";

type Scene = Schemas["Scene"];

export const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  queued: "대기 중",
  running: "진행 중",
  waiting: "승인 필요",
  paused: "일시 정지",
  succeeded: "완료",
  failed: "실패",
  cancelled: "취소됨",
};

export const STEP_STATUS_LABELS: Record<StepStatus, string> = {
  running: "진행 중",
  waiting: "승인 필요",
  succeeded: "완료",
  failed: "실패",
  cancelled: "취소됨",
};

const STEP_LABELS: Record<string, string> = {
  suggest_stuck_points: "막힘 후보",
  write_plan: "대본과 장면",
  check_rules: "규칙 검사",
  approve_plan: "사람 승인",
  make_voice: "음성",
  write_shots: "생성 프롬프트",
  make_assets: "이미지와 영상",
  assemble_video: "편집본 조립",
  render_video: "영상 만들기",
  publish: "게시",
};

/** A step that is new on the server still shows up, under its own name. */
export function stepLabel(name: string) {
  return STEP_LABELS[name] ?? name;
}

export const SLOT_LABELS: Record<Scene["slot"], string> = {
  hook: "훅",
  day1_problem: "Day 1-1",
  day1_cue: "Day 1-2",
  day3_calm: "Day 3-1",
  day3_motion: "Day 3-2",
  day6_muscle: "Day 6-1",
  day6_learning: "Day 6-2",
  day10_feeling: "Day 10-1",
  day10_payoff: "Day 10-2",
  cta_follow: "CTA-1",
  cta_start: "CTA-2",
};

export const FORM_LABELS: Record<Scene["form"], string> = {
  image: "이미지",
  video: "영상",
};

const SHOT_LABELS: Record<Scene["shot"], string> = {
  full: "전신",
  partial: "부분",
  close_up: "클로즈업",
};

const ANGLE_LABELS: Record<Scene["camera_angle"], string> = {
  front: "정면",
  front_three_quarter: "3/4 앞",
  side: "정옆",
  back_three_quarter: "3/4 뒤",
  back: "정뒤",
};

const HEIGHT_LABELS: Record<Scene["camera_height"], string> = {
  from_above: "위에서",
  eye: "눈높이",
  chest: "가슴 높이",
  hip: "엉덩이 높이",
  knee: "무릎 높이",
  from_below: "아래에서",
};

export function describeCamera(scene: Scene) {
  return [
    SHOT_LABELS[scene.shot],
    ANGLE_LABELS[scene.camera_angle],
    HEIGHT_LABELS[scene.camera_height],
  ].join(" · ");
}

export function videoTitle(exercise: string) {
  return `What happens after 10 ${exercise} days?`;
}
