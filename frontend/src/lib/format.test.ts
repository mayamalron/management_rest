import { describe, expect, it } from "vitest";
import { formatDate, formatILS } from "./format";

describe("formatDate", () => {
  it("formats as DD/MM/YYYY", () => {
    expect(formatDate("2026-03-07T10:00:00Z")).toBe("07/03/2026");
  });
  it("uses Israel time, not UTC", () => {
    // 22:30 UTC on 31/12 is 00:30 on 01/01 in Israel.
    expect(formatDate("2026-12-31T22:30:00Z")).toBe("01/01/2027");
  });
});

describe("formatILS", () => {
  it("drops zero decimals and groups thousands", () => {
    expect(formatILS("250.00")).toBe("₪250");
    expect(formatILS("1250.00")).toBe("₪1,250");
  });
  it("keeps non-zero decimals", () => {
    expect(formatILS("62.50")).toBe("₪62.50");
  });
  it("handles empty values", () => {
    expect(formatILS(null)).toBe("");
  });
});
