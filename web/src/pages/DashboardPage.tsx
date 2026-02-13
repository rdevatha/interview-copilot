import { useNavigate } from "react-router-dom";
import { useAuthStore } from "@/stores/authStore";
import { usePlans } from "@/hooks/usePlans";
import { useSessions } from "@/hooks/useSessions";
import { useFrameworks } from "@/hooks/useFrameworks";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SessionStatusBadge } from "@/components/sessions/SessionStatusBadge";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { EmptyState } from "@/components/common/EmptyState";
import {
  ClipboardList,
  Video,
  Layers,
  Plus,
  Play,
  ArrowRight,
  Calendar,
} from "lucide-react";
import { formatRelativeTime } from "@/lib/formatters";

export default function DashboardPage() {
  const { user } = useAuthStore();
  const navigate = useNavigate();
  const { data: plansData, isLoading: plansLoading } = usePlans();
  const { data: sessionsData, isLoading: sessionsLoading } = useSessions();
  const { data: frameworksData, isLoading: frameworksLoading } = useFrameworks();

  const isLoading = plansLoading || sessionsLoading || frameworksLoading;

  if (isLoading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <LoadingSpinner label="Loading dashboard..." />
      </div>
    );
  }

  const plans = plansData?.items ?? [];
  const sessions = sessionsData?.items ?? [];
  const frameworks = frameworksData?.items ?? [];
  const recentSessions = sessions.slice(0, 5);

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight">
          Welcome back, {user?.name?.split(" ")[0] ?? "there"}
        </h1>
        <p className="text-muted-foreground mt-1">
          Here is an overview of your interview activity.
        </p>
      </div>

      {/* Stat cards */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card
          className="cursor-pointer transition-shadow hover:shadow-md"
          onClick={() => navigate("/plans")}
        >
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Interview Plans
            </CardTitle>
            <ClipboardList className="h-4.5 w-4.5 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">{plans.length}</p>
          </CardContent>
        </Card>

        <Card
          className="cursor-pointer transition-shadow hover:shadow-md"
          onClick={() => navigate("/sessions")}
        >
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Sessions
            </CardTitle>
            <Video className="h-4.5 w-4.5 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">{sessions.length}</p>
          </CardContent>
        </Card>

        <Card
          className="cursor-pointer transition-shadow hover:shadow-md"
          onClick={() => navigate("/frameworks")}
        >
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Frameworks
            </CardTitle>
            <Layers className="h-4.5 w-4.5 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">{frameworks.length}</p>
          </CardContent>
        </Card>
      </div>

      {/* Quick actions */}
      <div className="flex flex-wrap gap-3">
        <Button onClick={() => navigate("/plans")} size="sm">
          <Plus className="mr-1.5 h-4 w-4" />
          New Plan
        </Button>
        <Button
          onClick={() => navigate("/sessions")}
          variant="outline"
          size="sm"
        >
          <Play className="mr-1.5 h-4 w-4" />
          Start Interview
        </Button>
      </div>

      {/* Recent sessions */}
      <div>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Recent Sessions</h2>
          {recentSessions.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate("/sessions")}
              className="text-muted-foreground"
            >
              View all
              <ArrowRight className="ml-1 h-3.5 w-3.5" />
            </Button>
          )}
        </div>

        {recentSessions.length === 0 ? (
          <EmptyState
            icon={Video}
            title="No sessions yet"
            description="Create an interview plan and start your first session to see activity here."
            actionLabel="Create a Plan"
            onAction={() => navigate("/plans")}
          />
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {recentSessions.map((session) => (
              <Card
                key={session.id}
                className="cursor-pointer transition-shadow hover:shadow-md"
                onClick={() =>
                  session.status === "completed" || session.status === "evaluated"
                    ? navigate(`/sessions/${session.id}/review`)
                    : session.status === "created" || session.status === "live"
                      ? navigate(`/sessions/${session.id}/live`)
                      : navigate("/sessions")
                }
              >
                <CardContent className="p-4">
                  <div className="flex items-start justify-between">
                    <div className="min-w-0">
                      <p className="font-medium truncate">
                        {session.candidate_name}
                      </p>
                      <div className="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground">
                        <Calendar className="h-3 w-3" />
                        {formatRelativeTime(session.created_at)}
                      </div>
                    </div>
                    <SessionStatusBadge status={session.status} />
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
