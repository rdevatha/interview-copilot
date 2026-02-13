import { useState, type FormEvent } from "react";
import { useFrameworks, useCreateFramework, useDeleteFramework } from "@/hooks/useFrameworks";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { EmptyState } from "@/components/common/EmptyState";
import {
  Plus,
  Layers,
  Boxes,
  Loader2,
  Trash2,
  ChevronRight,
  ArrowLeft,
} from "lucide-react";
import { formatDate } from "@/lib/formatters";
import type { Framework, FrameworkCreate } from "@/types/api";

export default function FrameworksPage() {
  const { data, isLoading } = useFrameworks();
  const createMutation = useCreateFramework();
  const deleteMutation = useDeleteFramework();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [selectedFramework, setSelectedFramework] = useState<Framework | null>(
    null,
  );
  const [name, setName] = useState("");
  const [type, setType] = useState("");
  const [competencyText, setCompetencyText] = useState("");

  const frameworks = data?.items ?? [];

  function resetForm() {
    setName("");
    setType("");
    setCompetencyText("");
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!name || !type) return;

    const competencies = competencyText
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => ({
        name: line.trim(),
        weight: 1,
        description: "",
        behavioral_anchors: {},
      }));

    const payload: FrameworkCreate = { name, type, competencies };

    try {
      await createMutation.mutateAsync(payload);
      resetForm();
      setDialogOpen(false);
    } catch {
      // Error handled by react-query
    }
  }

  async function handleDelete(id: string) {
    try {
      await deleteMutation.mutateAsync(id);
      if (selectedFramework?.id === id) {
        setSelectedFramework(null);
      }
    } catch {
      // Error handled by react-query
    }
  }

  if (isLoading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <LoadingSpinner label="Loading frameworks..." />
      </div>
    );
  }

  // Detail view for a selected framework
  if (selectedFramework) {
    return (
      <div className="space-y-6">
        <div>
          <Button
            variant="ghost"
            size="sm"
            className="mb-3 -ml-2 text-muted-foreground"
            onClick={() => setSelectedFramework(null)}
          >
            <ArrowLeft className="mr-1 h-4 w-4" />
            Back to Frameworks
          </Button>

          <div className="flex items-start justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold tracking-tight">
                {selectedFramework.name}
              </h1>
              <div className="mt-1.5 flex items-center gap-3 text-sm text-muted-foreground">
                <Badge variant="secondary" className="capitalize">
                  {selectedFramework.type}
                </Badge>
                {selectedFramework.is_template && (
                  <Badge variant="outline">Template</Badge>
                )}
                <span>Created {formatDate(selectedFramework.created_at)}</span>
              </div>
            </div>
            {!selectedFramework.is_template && (
              <Button
                variant="outline"
                size="sm"
                className="text-destructive hover:bg-destructive/10"
                onClick={() => handleDelete(selectedFramework.id)}
                disabled={deleteMutation.isPending}
              >
                <Trash2 className="mr-1.5 h-4 w-4" />
                Delete
              </Button>
            )}
          </div>
        </div>

        <Separator />

        <div>
          <h2 className="text-lg font-semibold mb-4">
            Competencies ({selectedFramework.competencies.length})
          </h2>
          {selectedFramework.competencies.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No competencies defined for this framework.
            </p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {selectedFramework.competencies.map((comp, i) => (
                <Card key={i}>
                  <CardContent className="p-4">
                    <h3 className="font-medium">{comp.name}</h3>
                    {comp.description && (
                      <p className="mt-1 text-sm text-muted-foreground">
                        {comp.description}
                      </p>
                    )}
                    <div className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
                      <span>Weight: {comp.weight}</span>
                      {comp.behavioral_anchors &&
                        Object.keys(comp.behavioral_anchors).length > 0 && (
                          <span>
                            ·{" "}
                            {Object.keys(comp.behavioral_anchors).length}{" "}
                            anchors
                          </span>
                        )}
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

  // List view
  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Frameworks</h1>
          <p className="text-muted-foreground mt-1">
            Evaluation frameworks define competencies for scoring candidates.
          </p>
        </div>
        <Button size="sm" onClick={() => setDialogOpen(true)}>
          <Plus className="mr-1.5 h-4 w-4" />
          Create Framework
        </Button>
      </div>

      {/* Frameworks grid */}
      {frameworks.length === 0 ? (
        <EmptyState
          icon={Layers}
          title="No frameworks yet"
          description="Create an evaluation framework to define competencies and scoring criteria."
          actionLabel="Create Framework"
          onAction={() => setDialogOpen(true)}
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {frameworks.map((fw) => (
            <Card
              key={fw.id}
              className="cursor-pointer transition-all hover:shadow-md group"
              onClick={() => setSelectedFramework(fw)}
            >
              <CardContent className="p-5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <h3 className="font-semibold truncate">{fw.name}</h3>
                    <p className="text-sm text-muted-foreground mt-0.5 capitalize">
                      {fw.type}
                    </p>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    {fw.is_template && (
                      <Badge variant="secondary" className="text-xs">
                        Template
                      </Badge>
                    )}
                    <ChevronRight className="h-4 w-4 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
                  </div>
                </div>

                <div className="mt-4 flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Boxes className="h-3.5 w-3.5" />
                  {fw.competencies.length} competenc
                  {fw.competencies.length === 1 ? "y" : "ies"}
                </div>

                <p className="mt-2 text-xs text-muted-foreground">
                  Created {formatDate(fw.created_at)}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Create Dialog */}
      <Dialog
        open={dialogOpen}
        onOpenChange={(v) => {
          if (!v) resetForm();
          setDialogOpen(v);
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Create Framework</DialogTitle>
            <DialogDescription>
              Define a new evaluation framework for scoring interview candidates.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreate}>
            <div className="space-y-4 py-4">
              <div className="space-y-2">
                <Label htmlFor="fw-name">Name</Label>
                <Input
                  id="fw-name"
                  placeholder="e.g., Software Engineer Competencies"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="fw-type">Type</Label>
                <Input
                  id="fw-type"
                  placeholder="e.g., technical, behavioral"
                  value={type}
                  onChange={(e) => setType(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="fw-competencies">
                  Competencies (one per line)
                </Label>
                <Textarea
                  id="fw-competencies"
                  placeholder={
                    "Problem Solving\nSystem Design\nCommunication\nLeadership"
                  }
                  value={competencyText}
                  onChange={(e) => setCompetencyText(e.target.value)}
                  rows={5}
                />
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
                disabled={createMutation.isPending || !name || !type}
              >
                {createMutation.isPending && (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                )}
                Create
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
