import { Sparkles } from "lucide-react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { SuggestionCard } from "./SuggestionCard";
import type { WsSuggestionEvent } from "@/types/websocket";

interface SuggestionPanelProps {
  suggestions: WsSuggestionEvent[];
  onDismiss: (questionRef: string) => void;
}

export function SuggestionPanel({
  suggestions,
  onDismiss,
}: SuggestionPanelProps) {
  const reversed = [...suggestions].reverse();

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-slate-700/50 px-4 py-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
          AI Suggestions
        </h2>
      </div>

      <ScrollArea className="flex-1">
        <div className="space-y-3 px-3 py-3">
          {reversed.length === 0 && (
            <div className="flex flex-col items-center justify-center py-16 text-center">
              <Sparkles className="mb-3 h-8 w-8 text-slate-600" />
              <p className="text-sm text-slate-500">
                AI suggestions will appear here in real-time as the conversation
                progresses.
              </p>
            </div>
          )}

          {reversed.map((suggestion, idx) => (
            <SuggestionCard
              key={`${suggestion.question_ref}-${idx}`}
              suggestion={suggestion}
              onDismiss={() => onDismiss(suggestion.question_ref)}
            />
          ))}
        </div>
      </ScrollArea>
    </div>
  );
}
