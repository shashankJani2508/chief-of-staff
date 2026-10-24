"use client";
/** The command context ({tab, pack_key?}) sent with every POST /api/command from this subtree. */
import { createContext, useContext } from "react";

export const CommandCtx = createContext<Record<string, string>>({ tab: "today" });

export function useCommandContext() {
  return useContext(CommandCtx);
}
