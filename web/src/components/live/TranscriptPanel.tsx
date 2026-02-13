import { useEffect, useRef } from "react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { User, Mic } from "lucide-react";
import { cn } from "@/lib/utils";
import type { TranscriptSegment } from "@/types/api";

interface TranscriptPanelProps {
  segments: TranscriptSegment[];
}

function formatTimestamp(seconds: number | string): string {
  const n = typeof seconds === "string" ? parseFloat(seconds) || 0 : seconds;
  const m = Math.floor(n / 60);
  const s = Math.floor(n % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export function TranscriptPanel({ segments }: TranscriptPanelProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const viewport = containerRef.current?.querySelector(
      '[data-slot="scroll-area-viewport"]',
    ) as HTMLDivElement | null;
    if (!viewport) return;
    viewport.scrollTo({ top: viewport.scrollHeight, behavior: "smooth" });
  }, [segments.length]);

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-slate-700/50 px-4 py-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
          Transcript
        </h2>
      </div>

      <div ref={containerRef} className="flex-1 overflow-hidden">
        <ScrollArea className="h-full">
          <div className="space-y-1 px-4 py-3">
          {segments.length === 0 && (
            <div className="flex flex-col items-center justify-center py-16 text-center">
              <Mic className="mb-3 h-8 w-8 text-slate-600" />
              <p className="text-sm text-slate-500">
                Transcript will appear here as the interview progresses.
              </p>
            </div>
          )}

          {segments.map((seg, idx) => {
            const isInterviewer =
              (seg.speaker ?? "").toLowerCase() === "interviewer";
            return (
              <div
                key={idx}
                className={cn(
                  "group rounded-lg px-3 py-2 transition-colors hover:bg-slate-800/40",
                  !seg.is_final && "opacity-60",
                )}
              >
                <div className="mb-1 flex items-center gap-2">
                  <div
                    className={cn(
                      "flex h-5 w-5 items-center justify-center rounded-full",
                      isInterviewer
                        ? "bg-blue-600/20 text-blue-400"
                        : "bg-violet-600/20 text-violet-400",
                    )}
                  >
                    <User className="h-3 w-3" />
                  </div>
                  <span
                    className={cn(
                      "text-xs font-semibold",
                      isInterviewer ? "text-blue-400" : "text-violet-400",
                    )}
                  >
                    {seg.speaker}
                  </span>
                  <span className="text-[10px] text-slate-600">
                    {formatTimestamp(seg.start_time)}
                  </span>
                  {!seg.is_final && (
                    <span className="rounded bg-amber-900/30 px-1.5 py-0.5 text-[10px] text-amber-400">
                      interim
                    </span>
                  )}
                </div>
                <p className="pl-7 text-sm leading-relaxed text-slate-200">
                  {seg.text}
                </p>
              </div>
            );
          })}

          </div>
        </ScrollArea>
      </div>
    </div>
  );
}
