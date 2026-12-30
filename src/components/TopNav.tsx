"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, MessageCircle, ShieldCheck } from "lucide-react";

export function TopNav() {
  const pathname = usePathname();
  const isDashboard = pathname?.startsWith("/dashboard");

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#006e5a] bg-[#008069] px-4 text-white shadow-sm">
      <Link href="/" className="flex items-center gap-2.5">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-white/15 text-sm font-bold">
          S
        </div>
        <div className="leading-tight">
          <div className="text-sm font-semibold tracking-tight">SkillBridge AI</div>
          <div className="text-[10px] text-emerald-100">Alumnx Assistant &amp; Jobs Matcher</div>
        </div>
      </Link>

      <nav className="flex items-center gap-1.5">
        <Link
          href="/"
          className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
            !isDashboard
              ? "bg-white text-[#008069] shadow-sm"
              : "text-emerald-50 hover:bg-white/15"
          }`}
        >
          <MessageCircle className="h-3.5 w-3.5" />
          Chat
        </Link>
        <Link
          href="/dashboard"
          className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
            isDashboard
              ? "bg-white text-[#008069] shadow-sm"
              : "text-emerald-50 hover:bg-white/15"
          }`}
        >
          <BarChart3 className="h-3.5 w-3.5" />
          Dashboard
        </Link>
        <div
          title="No login required. Each browser uses an isolated anonymous workspace."
          className="ml-2 hidden items-center gap-1 rounded-full bg-white/10 px-2.5 py-1 text-[10px] font-medium text-emerald-50 sm:flex"
        >
          <ShieldCheck className="h-3 w-3" />
          Private Workspace
        </div>
      </nav>
    </header>
  );
}
