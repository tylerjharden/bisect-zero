import { describe, expect, it } from "vitest";
import { fadeUp, reduced } from "../motion";
import { RUNS } from "../data/tape";
import { cutsFromMessage } from "./cuts";

describe("data-cut parts", () => {
  it("reads the six savant cuts and keeps the first bad commit", () => {
    const cuts = cutsFromMessage(RUNS["2"].message);
    expect(cuts).toHaveLength(6);
    expect(cuts.map((cut) => cut.k)).toEqual([0, 1, 2, 3, 4, 5]);
    expect(cuts[5]).toMatchObject({ tested: "9f3a2c1", good: false });
    expect(cutsFromMessage(RUNS.fair.message).at(-1)?.tested).toBe("71be0f4");
  });
});

describe("reduced motion", () => {
  it("keeps opacity and drops the travel", () => {
    const variants = reduced(fadeUp);
    expect(variants.show).toMatchObject({ opacity: 1, transition: { duration: 0 } });
    expect(variants.show).not.toHaveProperty("y");
  });
});
