import { AppShell } from "@/components/AppShell";
import { SwRegister } from "@/components/SwRegister";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <SwRegister />
      <AppShell>{children}</AppShell>
    </>
  );
}
