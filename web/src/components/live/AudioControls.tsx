import { Mic, MicOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

interface AudioControlsProps {
  isRecording: boolean;
  onToggle: () => void;
}

export function AudioControls({ isRecording, onToggle }: AudioControlsProps) {
  return (
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            variant={isRecording ? "destructive" : "secondary"}
            size="sm"
            onClick={onToggle}
            className={cn(
              "relative gap-2 transition-all",
              isRecording && "shadow-lg shadow-red-500/25",
            )}
          >
            <span className="relative flex items-center justify-center">
              {isRecording && (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-red-400 opacity-75" />
              )}
              {isRecording ? (
                <Mic className="relative h-4 w-4" />
              ) : (
                <MicOff className="relative h-4 w-4" />
              )}
            </span>
            {isRecording ? "Mic Off" : "Mic On"}
          </Button>
        </TooltipTrigger>
        <TooltipContent>
          <p>{isRecording ? "Click to stop browser transcription" : "Click to start browser transcription"}</p>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
