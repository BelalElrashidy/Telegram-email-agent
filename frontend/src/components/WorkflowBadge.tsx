"use client";

import { Badge } from "@/components/ui/badge";
import { CheckCircle } from "lucide-react";

interface WorkflowBadgeProps {
  name?: string;
}

export function WorkflowBadge({ name }: WorkflowBadgeProps) {
  return (
    <div className="mt-2 flex items-center gap-2">
      <Badge variant="secondary" className="text-xs gap-1">
        <CheckCircle className="h-3 w-3" />
        New workflow saved{name ? `: ${name}` : ""}
      </Badge>
    </div>
  );
}
