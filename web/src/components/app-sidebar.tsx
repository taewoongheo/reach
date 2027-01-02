"use client";

import {
  CalendarDays,
  Clapperboard,
  History,
  LayoutTemplate,
  Lightbulb,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const MENU = [
  { href: "/plans", label: "기획", icon: Lightbulb },
  { href: "/formats", label: "포맷", icon: LayoutTemplate },
  { href: "/", label: "제작", icon: Clapperboard },
  {
    href: "/calendar",
    label: "캘린더",
    icon: CalendarDays,
  },
  { href: "/history", label: "기록", icon: History },
];

export function AppSidebar() {
  const pathname = usePathname();
  return (
    <nav
      aria-label="메뉴"
      className="bg-surface-subtle sticky top-0 h-svh w-52 shrink-0 border-r px-3 py-5"
    >
      <p className="px-3 pb-5 text-base font-semibold tracking-tight">reach</p>
      <ul className="space-y-0.5">
        {MENU.map(({ href, label, icon: Icon }) => {
          const active = pathname === href;
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "text-muted-foreground hover:text-foreground flex items-center gap-2.5 rounded-md px-3 py-2 text-sm",
                  active && "bg-accent text-foreground font-medium",
                )}
              >
                <Icon className="size-4" aria-hidden />
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
