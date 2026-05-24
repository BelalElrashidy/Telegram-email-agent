"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Check, X, ArrowRight, Circle, Square } from "lucide-react"

interface WorkflowNode {
  id: string
  type: string
  input?: string
  output?: string
  tool_name?: string
}

interface WorkflowEdge {
  from: string
  to: string
}

interface WorkflowConfirmCardProps {
  workflowName: string
  description: string
  schema: {
    nodes?: WorkflowNode[]
    edges?: WorkflowEdge[]
  }
  onConfirm: () => void
  onCancel: () => void
}

export function WorkflowConfirmCard({
  workflowName,
  description,
  schema,
  onConfirm,
  onCancel,
}: WorkflowConfirmCardProps) {
  const nodes = schema?.nodes || []
  const edges = schema?.edges || []

  return (
    <Card className="mt-4 overflow-hidden border-2 border-blue-500/40 bg-blue-500/5">
      {/* Header */}
      <div className="border-b border-blue-500/20 bg-blue-500/10 px-4 py-3">
        <div className="mb-1 flex items-center gap-2">
          <Square className="h-4 w-4 text-blue-500" />
          <span className="text-sm font-semibold">{workflowName}</span>
        </div>
        <p className="text-xs text-muted-foreground">{description}</p>
      </div>

      {/* Workflow Visualization */}
      <div className="p-4">
        <div className="mb-3 text-xs font-medium tracking-wider text-muted-foreground uppercase">
          Workflow Steps
        </div>

        <div className="space-y-3">
          {nodes.map((node, index) => {
            const isLast = index === nodes.length - 1
            const nextEdge = edges.find((e) => e.from === node.id)
            const nextNode = nextEdge
              ? nodes.find((n) => n.id === nextEdge.to)
              : null

            return (
              <div key={node.id} className="relative">
                {/* Node */}
                <div className="flex items-start gap-3">
                  <div className="flex flex-col items-center">
                    <div
                      className={`flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold ${
                        node.type === "llm"
                          ? "border-2 border-purple-500/40 bg-purple-500/20 text-purple-600"
                          : "border-2 border-orange-500/40 bg-orange-500/20 text-orange-600"
                      }`}
                    >
                      {node.type === "llm" ? "AI" : "T"}
                    </div>
                    {!isLast && <div className="mt-1 h-6 w-0.5 bg-border" />}
                  </div>

                  <div className="flex-1 pt-1">
                    <div className="mb-1 flex items-center gap-2">
                      <span className="text-sm font-medium">
                        {node.type === "llm"
                          ? "LLM Node"
                          : node.tool_name || "Tool"}
                      </span>
                      <span
                        className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                          node.type === "llm"
                            ? "bg-purple-500/10 text-purple-600"
                            : "bg-orange-500/10 text-orange-600"
                        }`}
                      >
                        {node.type}
                      </span>
                    </div>
                    {node.input && (
                      <p className="text-xs text-muted-foreground">
                        Input: {node.input}
                      </p>
                    )}
                    {node.output && (
                      <p className="text-xs text-muted-foreground">
                        Output: {node.output}
                      </p>
                    )}
                  </div>
                </div>

                {/* Edge to next node */}
                {nextNode && (
                  <div className="my-1 ml-4 flex items-center gap-2">
                    <ArrowRight className="h-3 w-3 text-muted-foreground" />
                    <span className="text-xs text-muted-foreground">
                      to{" "}
                      {nextNode.type === "llm"
                        ? "LLM Node"
                        : nextNode.tool_name || "Tool"}
                    </span>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* Raw Schema Toggle */}
      <div className="px-4 pb-2">
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground transition-colors hover:text-foreground">
            View raw schema
          </summary>
          <pre className="mt-2 max-h-32 overflow-x-auto overflow-y-auto rounded-md bg-muted p-2 text-[10px]">
            {JSON.stringify(schema, null, 2)}
          </pre>
        </details>
      </div>

      {/* Actions */}
      <div className="flex gap-2 border-t border-blue-500/20 p-4 pt-2">
        <Button size="sm" onClick={onConfirm} className="flex-1 gap-1">
          <Check className="h-3 w-3" />
          Save Workflow
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={onCancel}
          className="flex-1 gap-1"
        >
          <X className="h-3 w-3" />
          Cancel
        </Button>
      </div>
    </Card>
  )
}
