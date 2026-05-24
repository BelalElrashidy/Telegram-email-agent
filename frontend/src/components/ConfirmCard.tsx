"use client";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

interface ConfirmCardProps {
  tool: string;
  args: Record<string, any>;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmCard({ tool, args, onConfirm, onCancel }: ConfirmCardProps) {
  const isWorkflowResume = tool === "workflow_resume";
  return (
    <Card className="mt-3 p-4 border border-yellow-500/30 bg-yellow-500/5">
      <div className="text-sm font-medium mb-2">
        {isWorkflowResume
          ? "Ready to run workflow"
          : "Confirm Tool Execution"}
      </div>
      <div className="text-xs text-muted-foreground mb-1">
        {isWorkflowResume ? (
          <span>
            Workflow:{" "}
            <span className="font-medium text-foreground">
              {(args?.workflow_name as string) || "saved workflow"}
            </span>
            {Array.isArray(args?.missing) && args.missing.length > 0 ? (
              <span className="block mt-1 text-[11px]">
                Still needed: {(args.missing as string[]).join(", ")}
              </span>
            ) : null}
          </span>
        ) : (
          <>
            Tool: <span className="font-mono text-foreground">{tool}</span>
          </>
        )}
      </div>
      {!isWorkflowResume ? (
        <pre className="text-xs bg-muted p-2 rounded-md overflow-x-auto mb-3">
          {typeof args === "object" ? JSON.stringify(args, null, 2) : String(args)}
        </pre>
      ) : (
        <p className="text-xs text-muted-foreground mb-3">
          Add any missing details in the chat (email, Telegram chat ID, etc.), then
          confirm to run.
        </p>
      )}
      <div className="flex gap-2">
        <Button size="sm" onClick={onConfirm} className="flex-1">
          Confirm
        </Button>
        <Button size="sm" variant="outline" onClick={onCancel} className="flex-1">
          Cancel
        </Button>
      </div>
    </Card>
  );
}
