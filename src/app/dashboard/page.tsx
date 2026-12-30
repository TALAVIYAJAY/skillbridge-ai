import { DashboardView } from "@/components/DashboardView";
import { TopNav } from "@/components/TopNav";

export default function DashboardPage() {
  return (
    <main className="flex min-h-screen flex-col bg-[#f0f2f5]">
      <TopNav />
      <DashboardView />
    </main>
  );
}
