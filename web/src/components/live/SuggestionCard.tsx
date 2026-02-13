import {
  Lightbulb,
  MessageSquare,
  AlertTriangle,
  TrendingUp,
  X,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { WsSuggestionEvent } from "@/types/websocket";

interface SuggestionCardProps {
  suggestion: WsSuggestionEvent;
  onDismiss: () => void;
}

const TYPE_CONFIG: Record<
  string,
  { icon: React.ElementType; color: string; bg: string; label: string }
> = {
  next_question: {
    icon: Sparkles,
    color: "text-indigo-300",
    bg: "bg-indigo-500/10 border-indigo-500/20",
    label: "Next Question",
  },
  follow_up_probe: {
    icon: MessageSquare,
    color: "text-blue-400",
    bg: "bg-blue-500/10 border-blue-500/20",
    label: "Follow-up Probe",
  },
  follow_up: {
    icon: MessageSquare,
    color: "text-blue-400",
    bg: "bg-blue-500/10 border-blue-500/20",
    label: "Follow-up",
  },
  probe: {
    icon: Lightbulb,
    color: "text-amber-400",
    bg: "bg-amber-500/10 border-amber-500/20",
    label: "Probe Deeper",
  },
  eval_signal: {
    icon: TrendingUp,
    color: "text-emerald-400",
    bg: "bg-emerald-500/10 border-emerald-500/20",
    label: "Eval Signal",
  },
  warning: {
    icon: AlertTriangle,
    color: "text-red-400",
    bg: "bg-red-500/10 border-red-500/20",
    label: "Warning",
  },
};

const DEFAULT_CONFIG = {
  icon: Sparkles,
  color: "text-purple-400",
  bg: "bg-purple-500/10 border-purple-500/20",
  label: "Suggestion",
};

function getSourceBadge(metadata: Record<string, unknown>): {
  label: string;
  className: string;
} {
  const source = String(metadata.source ?? "").toLowerCase();
  if (source === "plan_bootstrap" || source === "plan_fallback") {
    return {
      label: "Plan fallback",
      className: "bg-amber-500/10 text-amber-300 border-amber-500/20",
    };
  }
  return {
    label: "AI",
    className: "bg-emerald-500/10 text-emerald-300 border-emerald-500/20",
  };
}

export function SuggestionCard({
  suggestion,
  onDismiss,
}: SuggestionCardProps) {
  const config = TYPE_CONFIG[suggestion.suggestion_type] ?? DEFAULT_CONFIG;
  const Icon = config.icon;
  const sourceBadge = getSourceBadge(suggestion.metadata ?? {});

  return (
    <div
      className={cn(
        "relative rounded-lg border p-3 transition-all",
        "animate-in slide-in-from-right-5 fade-in duration-300",
        config.bg,
      )}
    >
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <Icon className={cn("h-4 w-4 flex-shrink-0", config.color)} />
          <Badge
            variant="outline"
            className={cn(
              "border-0 px-1.5 py-0 text-[10px] font-semibold uppercase",
              config.color,
              config.bg,
            )}
          >
            {config.label}
          </Badge>
          <Badge
            variant="outline"
            className={cn(
              "border px-1.5 py-0 text-[10px] font-semibold uppercase tracking-wide",
              sourceBadge.className,
            )}
          >
            {sourceBadge.label}
          </Badge>
        </div>
        <Button
          variant="ghost"
          size="icon"
          className="h-6 w-6 text-slate-500 hover:text-slate-300"
          onClick={onDismiss}
        >
          <X className="h-3.5 w-3.5" />
        </Button>
      </div>

      <p className="text-sm leading-relaxed text-slate-200">
        {suggestion.content}
      </p>

      {suggestion.rationale && (
        <p className="mt-2 text-xs leading-relaxed text-slate-400">
          {suggestion.rationale}
        </p>
      )}

      <div className="mt-3 flex items-center gap-2">
        <Button
          variant="ghost"
          size="sm"
          className="h-7 border border-slate-700 px-3 text-xs text-slate-300 hover:bg-slate-700 hover:text-slate-100"
          onClick={onDismiss}
        >
          Dismiss
        </Button>
      </div>
    </div>
  );
}
