import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Docs with proof",
  description: "Chat with your documents. Every answer cites page and line.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
