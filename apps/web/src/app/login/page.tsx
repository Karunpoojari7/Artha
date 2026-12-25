"use client";

import React from "react";
import { ShieldCheck } from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";
import { AuthBackground } from "@/components/auth/AuthBackground";
import { FeatureGrid } from "@/components/auth/FeatureGrid";
import { SignInCard } from "@/components/auth/SignInCard";

export default function LoginPage() {
  return (
    <AuthBackground>
      <div className="relative z-10 mx-auto flex min-h-screen max-w-[1440px] flex-col px-6 py-6 lg:h-screen lg:overflow-hidden lg:px-14">
        {/* Full-Width Top Bar */}
        <header className="flex w-full shrink-0 items-center justify-between">
          <ArthaLogo variant="horizontal" size="sm" theme="light" />
          <div className="hidden items-center gap-2 rounded-full border border-[#BFDBFE] bg-[#EBF3FF]/90 px-4 py-1.5 shadow-sm sm:inline-flex">
            <ShieldCheck className="h-4 w-4 text-[#0B1B3B]" />
            <span className="text-xs font-medium text-slate-600">
              Secured by{" "}
              <strong className="font-bold tracking-wide text-[#0A58CA]">
                ARTHA GUARD
              </strong>
            </span>
          </div>
        </header>

        {/* Main Split Grid */}
        <main className="my-auto grid flex-1 grid-cols-1 items-center gap-8 py-4 lg:grid-cols-12 lg:gap-12">
          <FeatureGrid />
          <SignInCard />
        </main>
      </div>
    </AuthBackground>
  );
}
