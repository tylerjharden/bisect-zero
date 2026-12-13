import type { BisectMessage, CutData } from "../data/tape";

export function cutsFromMessage(message: BisectMessage): CutData[] {
  const cuts: CutData[] = [];
  for (const part of message.parts) {
    if (part.type === "data-cut") {
      cuts.push(part.data);
    }
  }
  return cuts;
}
