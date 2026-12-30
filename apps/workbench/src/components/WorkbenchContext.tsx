"use client";

import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import type { MarketCode } from "@/lib/types";

interface WorkbenchContextValue {
  marketFilter: MarketCode;
  setMarketFilter: (market: MarketCode) => void;
  pendingCount: number;
  pendingL2Count: number;
  urgentStopCount: number;
  setPendingCounts: (total: number, l2: number, urgentStop?: number) => void;
}

const WorkbenchContext = createContext<WorkbenchContextValue | null>(null);

interface WorkbenchProviderProps {
  initialPendingCount: number;
  initialPendingL2Count: number;
  initialUrgentStopCount: number;
  children: ReactNode;
}

export function WorkbenchProvider({
  initialPendingCount,
  initialPendingL2Count,
  initialUrgentStopCount,
  children,
}: WorkbenchProviderProps) {
  const [marketFilter, setMarketFilter] = useState<MarketCode>("ALL");
  const [pendingCount, setPendingCount] = useState(initialPendingCount);
  const [pendingL2Count, setPendingL2Count] = useState(initialPendingL2Count);
  const [urgentStopCount, setUrgentStopCount] = useState(initialUrgentStopCount);

  const setPendingCounts = useCallback(
    (total: number, l2: number, urgentStop?: number) => {
      setPendingCount(total);
      setPendingL2Count(l2);
      if (typeof urgentStop === "number") {
        setUrgentStopCount(urgentStop);
      }
    },
    [],
  );

  return (
    <WorkbenchContext.Provider
      value={{
        marketFilter,
        setMarketFilter,
        pendingCount,
        pendingL2Count,
        urgentStopCount,
        setPendingCounts,
      }}
    >
      {children}
    </WorkbenchContext.Provider>
  );
}

export function useWorkbenchState(): WorkbenchContextValue {
  const ctx = useContext(WorkbenchContext);
  if (!ctx) {
    throw new Error("useWorkbenchState must be used within WorkbenchProvider");
  }
  return ctx;
}
