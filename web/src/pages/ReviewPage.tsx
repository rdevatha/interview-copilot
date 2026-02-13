import { useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "@/hooks/useSessions";
import { useEvaluation, useGenerateEvaluation } from "@/hooks/useEvaluation";
import api from "@/lib/api";
import { sessionPath } from "@/lib/constants";
import type { TranscriptResponse } from "@/types/api";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import {
  ArrowLeft,
  Sparkles,
  User,
  Clock,
  ThumbsUp,
  ThumbsDown,
  Minus,
} from "lucide-react";
import { formatDuration } from "@/lib/formatters";

function formatTimestamp(seconds: number | string): string {
  const n = typeof seconds === "string" ? parseFloat(seconds) || 0 : seconds;
  const m = Math.floor(n / 60);
  const s = Math.floor(n % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function getRecommendationConfig(recommendation: string | undefined | null) {
  if (!recommendation) {
    return { icon: Minus, className: "text-amber-600", label: "Pending" };
  }
  const normalized = recommendation.toLowerCase().trim().replace(/[\s-]+/g, "_");
  if (normalized === "strong_hire") {
    return { icon: ThumbsUp, className: "text-emerald-600", label: "Strong Hire" };
  }
  if (normalized === "hire" || normalized.includes("yes")) {
    return { icon: ThumbsUp, className: "text-emerald-600", label: "Hire" };
  }
  if (normalized === "strong_no_hire") {
    return { icon: ThumbsDown, className: "text-red-600", label: "Strong No Hire" };
  }
  if (normalized === "no_hire" || normalized.includes("no")) {
    return { icon: ThumbsDown, className: "text-red-600", label: "No Hire" };
  }
  if (normalized === "pending" || normalized === "draft") {
    return { icon: Minus, className: "text-amber-600", label: "Pending" };
  }
  return { icon: Minus, className: "text-amber-600", label: recommendation };
}

function toPercentScore(value: number | string | undefined | null): number {
  const raw = Number(value ?? 0);
  if (!Number.isFinite(raw)) return 0;

  // Backend uses 1-5 scale; older data may already be 0-100.
  const scaled = raw > 5 ? raw : raw * 20;
  return Math.max(0, Math.min(100, Math.round(scaled)));
}

export default function ReviewPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { data: session, isLoading: sessionLoading } = useSession(id);
  const { data: evaluation, isLoading: evaluationLoading } = useEvaluation(id);
  const generateMutation = useGenerateEvaluation();

  const { data: transcript, isLoading: transcriptLoading } = useQuery({
    queryKey: ["transcript", id],
    queryFn: async () => {
      const { data } = await api.get<TranscriptResponse>(
        sessionPath.transcript(id!),
      );
      return data;
    },
    enabled: !!id,
  });

  const isLoading = sessionLoading;

  if (isLoading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <LoadingSpinner label="Loading review..." />
      </div>
    );
  }

  const recConfig = evaluation
    ? getRecommendationConfig(evaluation.recommendation)
    : null;
  const competencyScores = Array.isArray(evaluation?.competency_scores)
    ? evaluation.competency_scores
    : [];
  const overallScorePct = toPercentScore(evaluation?.overall_score);
  const transcriptSegments = Array.isArray(transcript?.segments)
    ? transcript.segments
    : [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <Button
          variant="ghost"
          size="sm"
          className="mb-3 -ml-2 text-muted-foreground"
          onClick={() => navigate("/sessions")}
        >
          <ArrowLeft className="mr-1 h-4 w-4" />
          Back to Sessions
        </Button>

        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">
              Session Review
            </h1>
            {session && (
              <div className="mt-1.5 flex items-center gap-3 text-sm text-muted-foreground">
                <span className="flex items-center gap-1">
                  <User className="h-3.5 w-3.5" />
                  {session.candidate_name}
                </span>
                {session.duration_minutes && (
                  <>
                    <span className="text-border">|</span>
                    <span className="flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" />
                      {formatDuration(session.duration_minutes)}
                    </span>
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      <Separator />

      {/* Two-column layout */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Left: Transcript */}
        <Card className="lg:row-span-2">
          <CardHeader>
            <CardTitle className="text-base">Transcript</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            {transcriptLoading ? (
              <div className="flex items-center justify-center py-12">
                <LoadingSpinner size="sm" label="Loading transcript..." />
              </div>
            ) : transcriptSegments.length === 0 ? (
              <div className="px-6 pb-6">
                <p className="text-sm text-muted-foreground">
                  No transcript available for this session.
                </p>
              </div>
            ) : (
              <ScrollArea className="h-[600px]">
                <div className="space-y-4 px-6 pb-6">
                  {transcriptSegments.map((segment, i) => (
                    <div key={i} className="group">
                      <div className="flex items-baseline gap-2 mb-0.5">
                        <span className="text-xs font-semibold uppercase tracking-wider text-primary">
                          {segment.speaker}
                        </span>
                        <span className="text-[10px] text-muted-foreground">
                          {formatTimestamp(segment.start_time)}
                        </span>
                      </div>
                      <p className="text-sm leading-relaxed text-foreground/90">
                        {segment.text}
                      </p>
                    </div>
                  ))}
                </div>
              </ScrollArea>
            )}
          </CardContent>
        </Card>

        {/* Right: Evaluation */}
        <div className="space-y-4">
          {evaluationLoading ? (
            <Card>
              <CardContent className="flex items-center justify-center py-12">
                <LoadingSpinner size="sm" label="Loading evaluation..." />
              </CardContent>
            </Card>
          ) : !evaluation ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-12 text-center">
                <Sparkles className="h-10 w-10 text-muted-foreground mb-3" />
                <h3 className="font-semibold">No Evaluation Yet</h3>
                <p className="text-sm text-muted-foreground mt-1 max-w-xs">
                  Generate an AI-powered evaluation based on the interview
                  transcript.
                </p>
                <Button
                  className="mt-4"
                  size="sm"
                  onClick={() => generateMutation.mutate(id!)}
                  disabled={generateMutation.isPending}
                >
                  <Sparkles className="mr-1.5 h-4 w-4" />
                  Generate Evaluation
                </Button>
              </CardContent>
            </Card>
          ) : (
            <>
              {/* Score overview */}
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">Overall Score</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex items-end gap-3">
                    <span className="text-4xl font-bold">
                      {overallScorePct}
                    </span>
                    <span className="text-lg text-muted-foreground mb-1">
                      / 100
                    </span>
                  </div>
                  <Progress
                    value={overallScorePct}
                    className="h-2"
                  />
                  {recConfig && (
                    <div className="flex items-center gap-2 mt-2">
                      <recConfig.icon
                        className={`h-4 w-4 ${recConfig.className}`}
                      />
                      <span
                        className={`text-sm font-medium ${recConfig.className}`}
                      >
                        {recConfig.label}
                      </span>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Competency breakdown */}
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">
                    Competency Breakdown
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  {competencyScores.map((rawComp, i) => {
                    const comp = {
                      name: String(rawComp?.name ?? "Competency"),
                      score: toPercentScore(rawComp?.score),
                      strengths: Array.isArray(rawComp?.strengths)
                        ? rawComp.strengths
                        : [],
                    };
                    return (
                    <div key={i} className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-sm font-medium">
                          {comp.name}
                        </span>
                        <span className="text-sm font-semibold">
                          {comp.score}/100
                        </span>
                      </div>
                      <Progress value={comp.score} className="h-1.5" />
                      {comp.strengths.length > 0 && (
                        <div className="mt-1">
                          {comp.strengths.map((s, j) => (
                            <Badge
                              key={j}
                              variant="secondary"
                              className="mr-1 mb-1 text-xs"
                            >
                              {s}
                            </Badge>
                          ))}
                        </div>
                      )}
                    </div>
                    );
                  })}
                </CardContent>
              </Card>

              {/* AI Summary */}
              {evaluation.ai_summary && (
                <Card>
                  <CardHeader className="pb-3">
                    <CardTitle className="text-base">AI Summary</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm leading-relaxed text-muted-foreground">
                      {evaluation.ai_summary}
                    </p>
                  </CardContent>
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
