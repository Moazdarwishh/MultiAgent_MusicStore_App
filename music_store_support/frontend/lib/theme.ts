// Light / dark mode.
//
// The theme is a "dark" class on <html>: globals.css swaps every color when it
// is there (the `.dark { ... }` block). The choice is saved in localStorage:
//   "light" / "dark"  the user picked one
//   "system"          follow the computer's setting (the default)

export type ThemePreference = "light" | "dark" | "system";

const KEY = "music-store:theme";
const CHANGE_EVENT = "music-store:theme-change";
const DARK_QUERY = "(prefers-color-scheme: dark)";

/**
 * Runs in <head> before the page is painted (see app/layout.tsx), so a dark
 * page never flashes white while loading. It must be plain JavaScript in a
 * string: it runs before React or any of our code has loaded.
 */
export const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem("${KEY}");var d=t==="dark"||(t!=="light"&&matchMedia("${DARK_QUERY}").matches);document.documentElement.classList.toggle("dark",d);document.documentElement.style.colorScheme=d?"dark":"light"}catch(e){}})()`;

export function getThemePreference(): ThemePreference {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // storage blocked: fall through
  }
  return "system";
}

/** Put the right class on <html> for the current preference. */
function applyTheme(): void {
  const pref = getThemePreference();
  const dark = pref === "dark" || (pref === "system" && matchMedia(DARK_QUERY).matches);
  document.documentElement.classList.toggle("dark", dark);
  // colorScheme also darkens built-in parts: scrollbars, form controls.
  document.documentElement.style.colorScheme = dark ? "dark" : "light";
}

export function setThemePreference(pref: ThemePreference): void {
  try {
    if (pref === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, pref);
  } catch {
    // not saved, but still applied for this visit
  }
  applyTheme();
  window.dispatchEvent(new Event(CHANGE_EVENT)); // tell the toggle to redraw
}

/**
 * For useSyncExternalStore: call `onChange` whenever the preference changes,
 * here or in another tab, and re-apply when the computer switches between
 * light and dark while following the system. Returns an unsubscribe function.
 */
export function subscribeToTheme(onChange: () => void): () => void {
  const media = matchMedia(DARK_QUERY);
  const update = () => {
    applyTheme();
    onChange();
  };
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", update); // another tab changed it
  media.addEventListener("change", update);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", update);
    media.removeEventListener("change", update);
  };
}
