import type { ReactNode } from "react";
import { VashaIcons } from "../utils/icons";
export function Icon({ name }: { name: string }) {
  const paths: Record<string, string> = VashaIcons.paths;
  return paths[name] ? (
    <svg
      className="va-symbol"
      viewBox="0 0 24 24"
      width="17"
      height="17"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={paths[name]} />
    </svg>
  ) : null;
}
export function initials(name: string) {
  return name
    .trim()
    .split(/\s+/)
    .slice(-2)
    .map((x) => x[0])
    .join("");
}
export function heading(title: string, subtitle: string, action?: ReactNode) {
  return (
    <div className="va-heading">
      <div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      {action}
    </div>
  );
}
