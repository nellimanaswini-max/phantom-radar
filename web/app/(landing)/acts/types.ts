import type { SyntheticShelfTag } from "@/lib/landingInspect";

export interface LandingActProps {
  readonly isActive: boolean;
  readonly forceStaticFallback: boolean;
  readonly selectedTag: SyntheticShelfTag;
  readonly onSelectPresetBox: (index: number) => void;
  readonly firstStoreId: string;
}
