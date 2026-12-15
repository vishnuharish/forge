const LANGUAGES: Record<string, string> = {
  ts: "typescript",
  tsx: "typescript",
  js: "javascript",
  jsx: "javascript",
  json: "json",
  css: "css",
  html: "html",
  md: "markdown",
};

/** The editor's language for a file, from its extension. */
export function languageOf(path: string): string {
  return LANGUAGES[path.split(".").pop() ?? ""] ?? "plaintext";
}

/** Editor settings shared by the editor and the live (typing) editor. */
export const EDITOR_OPTIONS = {
  minimap: { enabled: false },
  fontSize: 13,
  scrollBeyondLastLine: false,
  tabSize: 2,
} as const;
