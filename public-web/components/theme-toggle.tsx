"use client";

import { Moon, Sun } from "lucide-react";
import { THEME_KEY } from "@/lib/theme";

export function ThemeToggle() {
  function toggle() {
    const dark = document.documentElement.classList.toggle("dark");
    try {
      localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
    } catch {
      // Storage is blocked: the choice lasts for this visit only.
    }
  }
  return (
    <button type="button" className="icon-btn" onClick={toggle} aria-label="Switch light or dark theme">
      <Moon className="theme-ic-sun" aria-hidden="true" />
      <Sun className="theme-ic-moon" aria-hidden="true" />
    </button>
  );
}
