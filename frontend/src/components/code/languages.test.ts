import { describe, expect, it } from "vitest";
import { languageOf } from "./languages";

describe("languageOf", () => {
  it("picks the editor language from the extension", () => {
    expect(languageOf("src/App.tsx")).toBe("typescript");
    expect(languageOf("package.json")).toBe("json");
    expect(languageOf("README")).toBe("plaintext");
  });
});
