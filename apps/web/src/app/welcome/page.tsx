"use client";

import React, { useCallback, useState } from "react";
import { useRouter } from "next/navigation";
import { SplashScreen } from "@/components/SplashScreen";
import { OnboardingFlow } from "@/components/OnboardingFlow";

export default function WelcomePage() {
  const router = useRouter();
  const [step, setStep] = useState<"splash" | "onboarding">("splash");

  const finishOnboarding = useCallback(() => {
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem("artha_onboarding_done", "1");
      } catch {
        // Ignore storage restrictions
      }
    }
    router.replace("/login");
  }, [router]);

  if (step === "splash") {
    return <SplashScreen onComplete={() => setStep("onboarding")} />;
  }

  return <OnboardingFlow onFinish={finishOnboarding} />;
}
