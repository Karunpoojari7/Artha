"use client";

import React from "react";

export function AuthBackground({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="relative min-h-screen w-full overflow-x-hidden bg-[#EAF2FE] bg-cover bg-center bg-no-repeat text-[#0B1B3B] lg:h-screen lg:overflow-hidden"
      style={{ backgroundImage: "url('/images/artha-auth-bg.jpg')" }}
    >
      {children}
    </div>
  );
}
