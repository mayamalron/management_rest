import type { Wine } from "../api/types";

/**
 * "producer · name vintage". Each part is isolated so Hebrew and Latin names keep their own
 * direction. Don't put dir="auto" on the parent: it ignores <bdi> text and lays rows out LTR.
 */
export function WineName({ wine: w }: { wine: Wine }) {
  return (
    <>
      <bdi>{w.producer}</bdi> · <bdi>{w.name}</bdi>{" "}
      {w.vintage && <span className="num font-normal text-stone-500">{w.vintage}</span>}
    </>
  );
}
