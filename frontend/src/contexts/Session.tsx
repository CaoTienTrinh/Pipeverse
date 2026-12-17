import { createContext, useContext } from "react";
import type { Account } from "../services/accounts";
export const Session = createContext<{
  user: Account;
  update: (user: Account) => void;
} | null>(null);
export function useSession() {
  const value = useContext(Session);
  if (!value) throw new Error("Missing workspace session");
  return value;
}
