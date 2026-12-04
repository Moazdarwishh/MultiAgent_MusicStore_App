// A header button that cycles the theme: system → light → dark → system.

"use client";

import { useSyncExternalStore } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  getThemePreference,
  setThemePreference,
  subscribeToTheme,
  type ThemePreference,
} from "@/lib/theme";

const NEXT: Record<ThemePreference, ThemePreference> = {
  system: "light",
  light: "dark",
  dark: "system",
};

const LABELS: Record<ThemePreference, string> = {
  system: "Theme: follows your system",
  light: "Theme: light",
  dark: "Theme: dark",
};

export function ThemeToggle() {
  // Reads the saved preference and redraws whenever it changes.
  // On the server there is no localStorage, so it says "system" there.
  const pref = useSyncExternalStore(subscribeToTheme, getThemePreference, () => "system" as const);
  const Icon = pref === "light" ? Sun : pref === "dark" ? Moon : Monitor;

  return (
    <Button
      variant="ghost"
      size="icon"
      onClick={() => setThemePreference(NEXT[pref])}
      aria-label={`${LABELS[pref]}. Click to change.`}
      title={LABELS[pref]}
    >
      <Icon />
    </Button>
  );
}
