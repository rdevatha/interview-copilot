import { useMemo } from "react";
import { CheckCircle2, Circle } from "lucide-react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Question } from "@/types/api";

interface QuestionGuideProps {
  questions: Question[];
  questionsAsked: string[];
  onMarkAsked: (questionId: string) => void;
}

export function QuestionGuide({
  questions,
  questionsAsked,
  onMarkAsked,
}: QuestionGuideProps) {
  const grouped = useMemo(() => {
    const map = new Map<string, Question[]>();
    for (const q of questions) {
      const list = map.get(q.category) ?? [];
      list.push(q);
      map.set(q.category, list);
    }
    return map;
  }, [questions]);

  const askedCount = questionsAsked.length;
  const totalCount = questions.length;

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-700/50 px-4 py-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
          Question Guide
        </h2>
        <Badge
          variant="secondary"
          className="bg-slate-700 text-slate-200 text-xs"
        >
          {askedCount}/{totalCount}
        </Badge>
      </div>

      <ScrollArea className="flex-1 px-2">
        <div className="space-y-4 py-3">
          {[...grouped.entries()].map(([category, categoryQuestions]) => {
            const categoryAskedCount = categoryQuestions.filter((q) =>
              questionsAsked.includes(q.id),
            ).length;

            return (
              <div key={category}>
                <div className="mb-2 flex items-center justify-between px-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    {category}
                  </span>
                  <span className="text-xs text-slate-500">
                    {categoryAskedCount}/{categoryQuestions.length}
                  </span>
                </div>

                <div className="space-y-0.5">
                  {categoryQuestions.map((q) => {
                    const isAsked = questionsAsked.includes(q.id);
                    return (
                      <button
                        key={q.id}
                        type="button"
                        onClick={() => {
                          if (!isAsked) onMarkAsked(q.id);
                        }}
                        className={cn(
                          "group flex w-full items-start gap-2.5 rounded-md px-2 py-2 text-left transition-colors",
                          isAsked
                            ? "bg-emerald-950/30 text-slate-400"
                            : "hover:bg-slate-800/60 text-slate-200",
                        )}
                      >
                        {isAsked ? (
                          <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0 text-emerald-500" />
                        ) : (
                          <Circle className="mt-0.5 h-4 w-4 flex-shrink-0 text-slate-500 group-hover:text-slate-400" />
                        )}
                        <div className="min-w-0 flex-1">
                          <p
                            className={cn(
                              "text-sm leading-snug",
                              isAsked && "line-through decoration-slate-600",
                            )}
                          >
                            {q.question}
                          </p>
                          <div className="mt-1 flex items-center gap-1.5">
                            <Badge
                              variant="outline"
                              className={cn(
                                "h-4 border-0 px-1.5 text-[10px]",
                                q.difficulty === "hard"
                                  ? "bg-red-950/40 text-red-400"
                                  : q.difficulty === "medium"
                                    ? "bg-amber-950/40 text-amber-400"
                                    : "bg-emerald-950/40 text-emerald-400",
                              )}
                            >
                              {q.difficulty}
                            </Badge>
                            <span className="text-[10px] text-slate-500">
                              ~{q.time_estimate_min}m
                            </span>
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </ScrollArea>
    </div>
  );
}
