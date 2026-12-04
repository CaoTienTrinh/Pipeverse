import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Suspense } from "react";
import { AuthProvider, TopNav } from "@/context/auth-context";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Pipeverse — Upload CSV & Data Profiling",
  description:
    "Nền tảng phân tích dữ liệu tự động phân loại kiểu cột, kiểm tra chất lượng và xem trước Parquet.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="vi"
      className={`dark ${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-background text-foreground">
        <Suspense fallback={null}>
          <AuthProvider>
            <TopNav />
            <div className="flex-1">{children}</div>
          </AuthProvider>
        </Suspense>
      </body>
    </html>
  );
}
