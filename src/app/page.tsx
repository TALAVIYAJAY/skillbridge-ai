import { ChatView } from "@/components/ChatView";
import { TopNav } from "@/components/TopNav";

export default function HomePage() {
  return (
    <main className="flex min-h-screen flex-col">
      <TopNav />
      <ChatView />
    </main>
  );
}
