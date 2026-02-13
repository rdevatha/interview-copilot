import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { usePlans, useCreatePlan } from "@/hooks/usePlans";
import { useFrameworks } from "@/hooks/useFrameworks";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { EmptyState } from "@/components/common/EmptyState";
import { Plus, ClipboardList, Clock, HelpCircle, Loader2 } from "lucide-react";
import { formatDate } from "@/lib/formatters";
import type { PlanStatus } from "@/types/api";

const statusVariant: Record<PlanStatus, string> = {
  draft: "bg-secondary text-secondary-foreground",
  active: "bg-emerald-500/15 text-emerald-700 border-emerald-500/25",
  archived: "bg-muted text-muted-foreground",
};

export default function PlansPage() {
  const navigate = useNavigate();
  const { data, isLoading } = usePlans();
  const { data: frameworksData } = useFrameworks();
  const createMutation = useCreatePlan();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [roleTitle, setRoleTitle] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [frameworkId, setFrameworkId] = useState<string>("");
  const [totalTime, setTotalTime] = useState(60);

  const plans = data?.items ?? [];
  const frameworks = frameworksData?.items ?? [];

  function resetForm() {
    setTitle("");
    setRoleTitle("");
    setJobDescription("");
    setFrameworkId("");
    setTotalTime(60);
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!title || !roleTitle) return;

    try {
      const plan = await createMutation.mutateAsync({
        title,
        role_title: roleTitle,
        job_description: jobDescription,
        framework_id: frameworkId || undefined,
        total_time_minutes: totalTime,
      });
      resetForm();
      setDialogOpen(false);
      navigate(`/plans/${plan.id}`);
    } catch {
      // Error handled by react-query
    }
  }

  if (isLoading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <LoadingSpinner label="Loading plans..." />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Interview Plans
          </h1>
          <p className="text-muted-foreground mt-1">
            Manage your structured interview plans.
          </p>
        </div>
        <Button size="sm" onClick={() => setDialogOpen(true)}>
          <Plus className="mr-1.5 h-4 w-4" />
          Create Plan
        </Button>
      </div>

      {/* Plans grid */}
      {plans.length === 0 ? (
        <EmptyState
          icon={ClipboardList}
          title="No plans yet"
          description="Create your first interview plan to get started with structured interviewing."
          actionLabel="Create Plan"
          onAction={() => setDialogOpen(true)}
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {plans.map((plan) => (
            <Card
              key={plan.id}
              className="cursor-pointer transition-all hover:shadow-md hover:border-border"
              onClick={() => navigate(`/plans/${plan.id}`)}
            >
              <CardContent className="p-5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <h3 className="font-semibold truncate">{plan.title}</h3>
                    <p className="text-sm text-muted-foreground mt-0.5 truncate">
                      {plan.role_title}
                    </p>
                  </div>
                  <Badge
                    variant="outline"
                    className={`text-xs capitalize shrink-0 ${statusVariant[plan.status] ?? "bg-secondary text-secondary-foreground"}`}
                  >
                    {plan.status}
                  </Badge>
                </div>

                <div className="mt-4 flex items-center gap-4 text-xs text-muted-foreground">
                  <span className="flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    {plan.total_time_minutes} min
                  </span>
                  <span className="flex items-center gap-1">
                    <HelpCircle className="h-3 w-3" />
                    Questions
                  </span>
                </div>

                <p className="mt-3 text-xs text-muted-foreground">
                  Created {formatDate(plan.created_at)}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Create Plan Dialog */}
      <Dialog
        open={dialogOpen}
        onOpenChange={(v) => {
          if (!v) resetForm();
          setDialogOpen(v);
        }}
      >
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Create Interview Plan</DialogTitle>
            <DialogDescription>
              Define a structured plan for conducting interviews.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreate}>
            <div className="space-y-4 py-4">
              <div className="space-y-2">
                <Label htmlFor="plan-title">Plan Title</Label>
                <Input
                  id="plan-title"
                  placeholder="e.g., Senior Backend Engineer Interview"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="plan-role">Role Title</Label>
                <Input
                  id="plan-role"
                  placeholder="e.g., Senior Backend Engineer"
                  value={roleTitle}
                  onChange={(e) => setRoleTitle(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="plan-jd">Job Description (optional)</Label>
                <Textarea
                  id="plan-jd"
                  placeholder="Paste the job description here to help AI generate tailored questions..."
                  value={jobDescription}
                  onChange={(e) => setJobDescription(e.target.value)}
                  rows={4}
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="plan-framework">Framework (optional)</Label>
                  <Select value={frameworkId} onValueChange={setFrameworkId}>
                    <SelectTrigger id="plan-framework">
                      <SelectValue placeholder="Select framework" />
                    </SelectTrigger>
                    <SelectContent>
                      {frameworks.map((fw) => (
                        <SelectItem key={fw.id} value={fw.id}>
                          {fw.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="plan-time">Duration (minutes)</Label>
                  <Input
                    id="plan-time"
                    type="number"
                    min={15}
                    max={180}
                    value={totalTime}
                    onChange={(e) => setTotalTime(Number(e.target.value))}
                  />
                </div>
              </div>
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setDialogOpen(false)}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={createMutation.isPending || !title || !roleTitle}
              >
                {createMutation.isPending && (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                )}
                Create Plan
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
