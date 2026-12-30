import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SkillBridge AI — Alumnx Assistant & Jobs Matcher",
  description:
    "WhatsApp-style conversational AI assistant with grounded knowledge-base RAG, resume-to-job matching, token/cost tracking, and sentiment analytics.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
