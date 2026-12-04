import type { Metadata } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import { cn } from "@/lib/utils";
import "./globals.css";

export const metadata: Metadata = {
  title: "UPI-Smart | Intelligent Financial Management Platform",
  description:
    "Intelligent, AI-assisted financial management unifying personal, family, and small-business finances across Indian UPI and banking statements.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={cn("dark", "font-sans", GeistSans.variable, GeistMono.variable)}
    >
      <body className="font-sans antialiased">
        {children}
      </body>
    </html>
  );
}
