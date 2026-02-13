import { Clock, CheckCircle2, TrendingUp } from "lucide-react";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { formatPaceStatus } from "@/lib/formatters";
import type { WsProgressEvent, PaceStatus } from "@/types/websocket";

interface ProgressTrackerProps {
  progress: WsProgressEvent | null;
  elapsedSeconds: number;
}

function formatElapsed(totalSeconds: number): string {
  const m = Math.floor(totalSeconds / 60);
  const s = totalSeconds % 60;
  return `${m}:${s.toString().padStart(2, "0")}`;
}

const PACE_STYLES: Record<PaceStatus, { color: string; dot: string }> = {
  on_track: { color: "text-emerald-400", dot: "bg-emerald-400" },
  behind: { color: "text-red-400", dot: "bg-red-400" },
  ahead: { color: "text-amber-400", dot: "bg-amber-400" },
};

export function ProgressTracker({
  progress,
  elapsedSeconds,
}: ProgressTrackerProps) {
  const questionsAsked = progress?.questions_asked ?? 0;
  const totalQuestions = progress?.total_questions ?? 0;
  const rawPaceStatus = progress?.pace_status;
  const paceStatus: PaceStatus =
    rawPaceStatus === "on_track" || rawPaceStatus === "behind" || rawPaceStatus === "ahead"
      ? rawPaceStatus
      : "on_track";
  const progressPercent =
    totalQuestions > 0 ? (questionsAsked / totalQuestions) * 100 : 0;
  const paceStyle = PACE_STYLES[paceStatus];

  return (
    <div className="flex items-center gap-6 border-t border-slate-700/50 bg-slate-900/80 px-6 py-2.5">
      {/* Progress bar */}
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <Progress
          value={progressPercent}
          className="h-2 flex-1 bg-slate-800 [&>div]:bg-gradient-to-r [&>div]:from-blue-500 [&>div]:to-violet-500"
        />
      </div>

      {/* Questions count */}
      <div className="flex items-center gap-1.5 text-sm text-slate-300">
        <CheckCircle2 className="h-4 w-4 text-slate-500" />
        <span className="font-medium tabular-nums">
          {questionsAsked}/{totalQuestions}
        </span>
        <span className="text-slate-500">Qs</span>
      </div>

      {/* Pace status */}
      <Badge
        variant="outline"
        className={cn(
          "gap-1.5 border-slate-700 bg-slate-800/50 px-2.5 py-0.5 text-xs font-medium",
          paceStyle.color,
        )}
      >
        <span
          className={cn("inline-block h-1.5 w-1.5 rounded-full", paceStyle.dot)}
        />
        {formatPaceStatus(paceStatus)}
      </Badge>

      {/* Elapsed time */}
      <div className="flex items-center gap-1.5 text-sm">
        <Clock className="h-4 w-4 text-slate-500" />
        <span className="font-mono font-medium tabular-nums text-slate-200">
          {formatElapsed(elapsedSeconds)}
        </span>
        <span className="text-slate-500">elapsed</span>
      </div>

      {/* Pace message */}
      {progress?.message && (
        <div className="hidden items-center gap-1.5 text-xs text-slate-500 xl:flex">
          <TrendingUp className="h-3.5 w-3.5" />
          <span className="max-w-[200px] truncate">{progress.message}</span>
        </div>
      )}
    </div>
  );
}
