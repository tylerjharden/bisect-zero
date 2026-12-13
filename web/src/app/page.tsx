import { Suspense } from "react";
import { Explorer } from "../components/Explorer";

export default function Page() {
  return (
    <Suspense fallback={null}>
      <Explorer />
    </Suspense>
  );
}
