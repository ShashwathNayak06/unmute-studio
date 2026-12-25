import "./globals.css";
import { Navigation } from "@/components/layout/navigation";
export const metadata = {
  title: "Unmute Studio",
  description: "You express. We create.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="md:flex">
        <Navigation />
        <main className="mx-auto w-full max-w-6xl min-w-0 px-6 py-10 md:px-14 md:py-20">
          {children}
        </main>
      </body>
    </html>
  );
}
