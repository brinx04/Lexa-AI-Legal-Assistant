import type { Metadata } from "next";
import AppShell from "@/components/app/AppShell";

// Private workspace: never indexed, never previewed as the public site.
export const metadata: Metadata = { title: { default: "Desk", template: "%s · Lexa" }, robots: { index: false, follow: false } };

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
