import type { ReactNode } from "react";

export function Notice({ tone = "plain", children }: { tone?: "plain" | "bad"; children: ReactNode }) {
  return (
    <div className={`notice ${tone}`} role={tone === "bad" ? "alert" : undefined}>
      {children}
    </div>
  );
}
