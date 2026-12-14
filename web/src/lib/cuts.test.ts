import { describe, expect, it } from "vitest";
import { fadeUp, reduced } from "../motion";

describe("reduced motion", () => {
  it("keeps opacity and drops the travel", () => {
    const variants = reduced(fadeUp);
    expect(variants.show).toMatchObject({ opacity: 1, transition: { duration: 0 } });
    expect(variants.show).not.toHaveProperty("y");
  });
});
