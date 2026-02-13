import { Badge } from "@/components/ui/badge";
import type { SessionStatus } from "@/types/api";
import { cn } from "@/lib/utils";

const statusConfig: Record<
  SessionStatus,
  { label: string; className: string }
> = {
  created: {
    label: "Created",
    className:
      "bg-secondary text-secondary-foreground hover:bg-secondary/80",
  },
  live: {
    label: "Live",
    className:
      "bg-emerald-500/15 text-emerald-700 border-emerald-500/25 hover:bg-emerald-500/25",
  },
  completed: {
    label: "Completed",
    className:
      "bg-blue-500/15 text-blue-700 border-blue-500/25 hover:bg-blue-500/25",
  },
  evaluated: {
    label: "Evaluated",
    className:
      "bg-violet-500/15 text-violet-700 border-violet-500/25 hover:bg-violet-500/25",
  },
};

interface SessionStatusBadgeProps {
  status: SessionStatus;
  className?: string;
}

export function SessionStatusBadge({
  status,
  className,
}: SessionStatusBadgeProps) {
  const config = statusConfig[status] ?? {
    label: status ?? "Unknown",
    className: "bg-secondary text-secondary-foreground",
  };
  return (
    <Badge
      variant="outline"
      className={cn("text-xs font-medium", config.className, className)}
    >
      {status === "live" && (
        <span className="mr-1.5 h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
      )}
      {config.label}
    </Badge>
  );
}
