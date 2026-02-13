import { useState, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { usePlan } from "@/hooks/usePlans";
import { useQuestions } from "@/hooks/useQuestions";
import { useGenerateQuestions } from "@/hooks/usePlans";
import { useTaskPolling } from "@/hooks/useTaskPolling";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Separator } from "@/components/ui/separator";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { EmptyState } from "@/components/common/EmptyState";
import {
  ArrowLeft,
  Sparkles,
  Clock,
  HelpCircle,
  Loader2,
} from "lucide-react";
import type { QuestionDifficulty } from "@/types/api";

const difficultyConfig: Record<
  QuestionDifficulty,
  { label: string; className: string }
> = {
  easy: {
    label: "Easy",
    className: "bg-emerald-500/15 text-emerald-700 border-emerald-500/25",
  },
  medium: {
    label: "Medium",
    className: "bg-amber-500/15 text-amber-700 border-amber-500/25",
  },
  hard: {
    label: "Hard",
    className: "bg-red-500/15 text-red-700 border-red-500/25",
  },
};

export default function PlanDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: plan, isLoading: planLoading } = usePlan(id);
  const { data: questionsData, isLoading: questionsLoading } = useQuestions(id);
  const generateMutation = useGenerateQuestions(id!);

  const [generateDialogOpen, setGenerateDialogOpen] = useState(false);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);

  // Poll the generate task
  const {
    data: taskStatus,
    isError: isTaskPollingError,
    error: taskPollingError,
  } = useTaskPolling(activeTaskId);

  // When task completes, refetch questions and close dialog
  useEffect(() => {
    if (!taskStatus) return;

    if (taskStatus.status === "completed") {
      toast.success("Questions generated!", {
        description: "AI-generated questions have been added to the plan.",
      });
      void queryClient.invalidateQueries({ queryKey: ["questions"] });
      setActiveTaskId(null);
      setGenerateDialogOpen(false);
    } else if (taskStatus.status === "failed") {
      toast.error("Generation failed", {
        description: taskStatus.error ?? "Something went wrong. Please try again.",
      });
      setActiveTaskId(null);
    }
  }, [taskStatus, queryClient]);

  useEffect(() => {
    if (!activeTaskId || !isTaskPollingError) return;
    toast.error("Question generation tracking failed", {
      description:
        taskPollingError instanceof Error
          ? taskPollingError.message
          : "Could not read generation task status.",
    });
    setActiveTaskId(null);
  }, [activeTaskId, isTaskPollingError, taskPollingError]);

  const questions = questionsData?.items ?? [];
  const isLoading = planLoading || questionsLoading;

  if (isLoading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <LoadingSpinner label="Loading plan..." />
      </div>
    );
  }

  if (!plan) {
    return (
      <EmptyState
        icon={HelpCircle}
        title="Plan not found"
        description="This interview plan could not be found or may have been deleted."
        actionLabel="Back to Plans"
        onAction={() => navigate("/plans")}
      />
    );
  }

  // Group questions by category
  const grouped = questions.reduce(
    (acc, q) => {
      const cat = q.category || "Uncategorized";
      if (!acc[cat]) acc[cat] = [];
      acc[cat].push(q);
      return acc;
    },
    {} as Record<string, typeof questions>,
  );

  async function handleGenerate() {
    try {
      const result = await generateMutation.mutateAsync();
      if (result && result.task_id) {
        setActiveTaskId(result.task_id);
      }
    } catch (err) {
      toast.error("Failed to start generation", {
        description: err instanceof Error ? err.message : "Please try again.",
      });
    }
  }

  const isGenerating = generateMutation.isPending || !!activeTaskId;

  return (
    <div className="space-y-6">
      {/* Back + Header */}
      <div>
        <Button
          variant="ghost"
          size="sm"
          className="mb-3 -ml-2 text-muted-foreground"
          onClick={() => navigate("/plans")}
        >
          <ArrowLeft className="mr-1 h-4 w-4" />
          Back to Plans
        </Button>

        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">{plan.title}</h1>
            <div className="mt-1.5 flex items-center gap-3 text-sm text-muted-foreground">
              <span>{plan.role_title}</span>
              <span className="text-border">|</span>
              <span className="flex items-center gap-1">
                <Clock className="h-3.5 w-3.5" />
                {plan.total_time_minutes} minutes
              </span>
              <span className="text-border">|</span>
              <span>{questions.length} questions</span>
            </div>
          </div>
        </div>
      </div>

      <Separator />

      {/* Action buttons */}
      <div className="flex flex-wrap gap-3">
        <Button
          size="sm"
          onClick={() => setGenerateDialogOpen(true)}
          disabled={isGenerating}
        >
          {isGenerating ? (
            <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
          ) : (
            <Sparkles className="mr-1.5 h-4 w-4" />
          )}
          {isGenerating ? "Generating..." : "Generate Questions"}
        </Button>
      </div>

      {/* Questions grouped by category */}
      {Object.keys(grouped).length === 0 ? (
        <EmptyState
          icon={HelpCircle}
          title="No questions yet"
          description="Generate questions with AI or import them from a CSV file."
          actionLabel="Generate Questions"
          onAction={() => setGenerateDialogOpen(true)}
        />
      ) : (
        <div className="space-y-6">
          {Object.entries(grouped).map(([category, categoryQuestions]) => (
            <div key={category}>
              <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                {category}
              </h3>
              <div className="space-y-2">
                {categoryQuestions.map((q) => (
                  <Card key={q.id} className="transition-shadow hover:shadow-sm">
                    <CardContent className="flex items-start gap-4 p-4">
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium leading-relaxed">
                          {q.question}
                        </p>
                        {q.follow_up_probes && q.follow_up_probes.length > 0 && (
                          <div className="mt-2 space-y-1">
                            {q.follow_up_probes.map((f, i) => (
                              <p
                                key={i}
                                className="text-xs text-muted-foreground pl-3 border-l-2 border-muted"
                              >
                                {f}
                              </p>
                            ))}
                          </div>
                        )}
                        <div className="mt-2 flex items-center gap-3 text-xs text-muted-foreground">
                          <span className="flex items-center gap-1">
                            <Clock className="h-3 w-3" />
                            {q.time_estimate_min} min
                          </span>
                        </div>
                      </div>
                      {difficultyConfig[q.difficulty] && (
                        <Badge
                          variant="outline"
                          className={`shrink-0 text-xs ${difficultyConfig[q.difficulty].className}`}
                        >
                          {difficultyConfig[q.difficulty].label}
                        </Badge>
                      )}
                    </CardContent>
                  </Card>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Generate Questions Dialog */}
      <Dialog
        open={generateDialogOpen}
        onOpenChange={(v) => {
          if (!isGenerating) setGenerateDialogOpen(v);
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Generate Questions with AI</DialogTitle>
            <DialogDescription>
              AI will analyze the job description and framework to generate
              tailored interview questions.
            </DialogDescription>
          </DialogHeader>

          {isGenerating ? (
            <div className="space-y-4 py-6">
              <div className="flex items-center justify-center gap-3">
                <Loader2 className="h-5 w-5 animate-spin text-primary" />
                <p className="text-sm text-muted-foreground">
                  {activeTaskId
                    ? `Generating questions... (${taskStatus?.status ?? "pending"})`
                    : "Submitting request..."}
                </p>
              </div>
              <Progress value={activeTaskId ? 60 : 20} className="h-2" />
            </div>
          ) : (
            <div className="py-4">
              <p className="text-sm text-muted-foreground">
                This will generate a set of interview questions based on the
                role of <strong>{plan.role_title}</strong> and the associated
                evaluation framework.
              </p>
            </div>
          )}

          <DialogFooter>
            {!isGenerating && (
              <>
                <Button
                  variant="outline"
                  onClick={() => setGenerateDialogOpen(false)}
                >
                  Cancel
                </Button>
                <Button onClick={handleGenerate}>
                  <Sparkles className="mr-1.5 h-4 w-4" />
                  Generate
                </Button>
              </>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
