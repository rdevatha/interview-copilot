import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useSessions } from "@/hooks/useSessions";
import { usePlans } from "@/hooks/usePlans";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { SessionStatusBadge } from "@/components/sessions/SessionStatusBadge";
import { CreateSessionDialog } from "@/components/sessions/CreateSessionDialog";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { EmptyState } from "@/components/common/EmptyState";
import { Plus, Video, Calendar, User, ClipboardList } from "lucide-react";
import { formatDate } from "@/lib/formatters";

export default function SessionsPage() {
  const navigate = useNavigate();
  const { data: sessionsData, isLoading } = useSessions();
  const { data: plansData } = usePlans();
  const [dialogOpen, setDialogOpen] = useState(false);

  const sessions = sessionsData?.items ?? [];
  const plans = plansData?.items ?? [];
  const planMap = new Map(plans.map((p) => [p.id, p]));

  if (isLoading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <LoadingSpinner label="Loading sessions..." />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Sessions</h1>
          <p className="text-muted-foreground mt-1">
            Manage and review your interview sessions.
          </p>
        </div>
        <Button size="sm" onClick={() => setDialogOpen(true)}>
          <Plus className="mr-1.5 h-4 w-4" />
          New Session
        </Button>
      </div>

      {/* Sessions list */}
      {sessions.length === 0 ? (
        <EmptyState
          icon={Video}
          title="No sessions yet"
          description="Create your first interview session to get started."
          actionLabel="New Session"
          onAction={() => setDialogOpen(true)}
        />
      ) : (
        <div className="space-y-2">
          {/* Table header */}
          <div className="hidden sm:grid sm:grid-cols-12 gap-4 px-4 py-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">
            <div className="col-span-4">Candidate</div>
            <div className="col-span-3">Plan</div>
            <div className="col-span-2">Status</div>
            <div className="col-span-3">Date</div>
          </div>

          {sessions.map((session) => {
            const plan = planMap.get(session.plan_id);
            return (
              <Card
                key={session.id}
                className="cursor-pointer transition-all hover:shadow-sm hover:bg-accent/30"
                onClick={() => {
                  if (session.status === "created" || session.status === "live") {
                    navigate(`/sessions/${session.id}/live`);
                  } else if (
                    session.status === "completed" ||
                    session.status === "evaluated"
                  ) {
                    navigate(`/sessions/${session.id}/review`);
                  }
                }}
              >
                <CardContent className="p-4">
                  <div className="sm:grid sm:grid-cols-12 sm:items-center gap-4">
                    {/* Candidate */}
                    <div className="col-span-4 flex items-center gap-2 min-w-0">
                      <User className="h-4 w-4 shrink-0 text-muted-foreground" />
                      <div className="min-w-0">
                        <p className="font-medium truncate text-sm">
                          {session.candidate_name}
                        </p>
                        <p className="text-xs text-muted-foreground truncate sm:hidden">
                          {session.candidate_email}
                        </p>
                      </div>
                    </div>

                    {/* Plan */}
                    <div className="col-span-3 mt-2 sm:mt-0 flex items-center gap-1.5 min-w-0">
                      <ClipboardList className="h-3.5 w-3.5 shrink-0 text-muted-foreground hidden sm:block" />
                      <span className="text-sm text-muted-foreground truncate">
                        {plan?.title ?? "Unknown Plan"}
                      </span>
                    </div>

                    {/* Status */}
                    <div className="col-span-2 mt-2 sm:mt-0">
                      <SessionStatusBadge status={session.status} />
                    </div>

                    {/* Date */}
                    <div className="col-span-3 mt-2 sm:mt-0 flex items-center gap-1.5 text-sm text-muted-foreground">
                      <Calendar className="h-3.5 w-3.5 shrink-0" />
                      {formatDate(session.created_at)}
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <CreateSessionDialog open={dialogOpen} onOpenChange={setDialogOpen} />
    </div>
  );
}
