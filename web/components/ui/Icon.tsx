/**
 * Icon — single uniform-stroke-weight wrapper over lucide-react (ISC licence).
 * See docs/adr/0010-fonts-colour.md for licence & stroke policy.
 */
import type { LucideIcon } from "lucide-react";
import {
  AlertTriangle,
  Archive,
  ArrowLeftRight,
  Calendar,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  Eye,
  HelpCircle,
  Info,
  Layers,
  Package,
  RefreshCw,
  ShieldAlert,
  SlidersHorizontal,
  Store,
  Tag,
} from "lucide-react";

/** Uniform stroke weight enforced across every icon in the design system. */
export const ICON_STROKE_WIDTH = 1.75 as const;

const ICON_MAP = {
  "alert-triangle": AlertTriangle,
  archive: Archive,
  "arrow-left-right": ArrowLeftRight,
  calendar: Calendar,
  check: Check,
  "check-circle": CheckCircle2,
  "chevron-down": ChevronDown,
  "chevron-right": ChevronRight,
  "clipboard-list": ClipboardList,
  eye: Eye,
  "help-circle": HelpCircle,
  info: Info,
  layers: Layers,
  package: Package,
  refresh: RefreshCw,
  "shield-alert": ShieldAlert,
  sliders: SlidersHorizontal,
  store: Store,
  tag: Tag,
} as const satisfies Record<string, LucideIcon>;

export type IconName = keyof typeof ICON_MAP;

interface IconProps {
  name: IconName;
  size?: number;
  label?: string;
  className?: string;
}

export function Icon({ name, size = 16, label, className = "" }: IconProps) {
  const Component = ICON_MAP[name];
  const decorative = !label;

  return (
    <Component
      size={size}
      strokeWidth={ICON_STROKE_WIDTH}
      aria-hidden={decorative ? true : undefined}
      aria-label={label}
      role={decorative ? undefined : "img"}
      className={["shrink-0", className].join(" ")}
    />
  );
}
