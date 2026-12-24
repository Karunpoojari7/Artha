import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { AuthProvider } from "@/lib/auth-context";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "ARTHA | Financial Crime Intelligence Platform",
  description:
    "Your Money. Your Intelligence. AI-powered financial security and financial crime intelligence platform.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="min-h-screen bg-[#F8FAFC] text-[#102344] antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
