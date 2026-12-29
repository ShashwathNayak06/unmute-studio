import "./globals.css";
import { SessionGate } from "@/components/auth/session";
export const metadata = {
  title: "Unmute Studio",
  description: "You express. We create.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <SessionGate>{children}</SessionGate>
      </body>
    </html>
  );
}
