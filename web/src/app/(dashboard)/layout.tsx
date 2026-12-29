import { Suspense, type ReactNode } from "react";

import { AppSidebar } from "@/components/app-sidebar";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-svh">
      {/* The sidebar reads the URL, which exists only at request time. */}
      <Suspense>
        <AppSidebar />
      </Suspense>
      <main className="min-w-0 flex-1 px-8 py-7 has-data-full-bleed:p-0">
        {children}
      </main>
    </div>
  );
}
