"use client"

import { Card } from "@/components/ui/card"
import type { StepInfo } from "@/hooks/useChat"
import {
  CheckCircle2,
  XCircle,
  Clock,
  Loader2,
  Circle,
  ArrowRight,
} from "lucide-react"

interface StepTrackerProps {
  steps: StepInfo[]
}

function StatusIcon({ status }: { status: StepInfo["status"] }) {
  switch (status) {
    case "completed":
      return <CheckCircle2 className="w-3.5 h-3.5 text-green-500 shrink-0" />
    case "failed":
      return <XCircle className="w-3.5 h-3.5 text-red-500 shrink-0" />
    case "running":
      return (
        <Loader2 className="w-3.5 h-3.5 text-blue-500 shrink-0 animate-spin" />
      )
    case "waiting":
      return <Clock className="w-3.5 h-3.5 text-yellow-500 shrink-0" />
    case "skipped":
      return (
        <ArrowRight className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
      )
    case "planned":
    default:
      return <Circle className="w-3.5 h-3.5 text-muted-foreground/50 shrink-0" />
  }
}

function statusLabel(status: StepInfo["status"]): string {
  switch (status) {
    case "completed":
      return "Done"
    case "failed":
      return "Failed"
    case "running":
      return "Running..."
    case "waiting":
      return "Waiting for input"
    case "skipped":
      return "Skipped"
    case "planned":
      return "Planned"
    default:
      return ""
  }
}

function statusColor(status: StepInfo["status"]): string {
  switch (status) {
    case "completed":
      return "text-green-600"
    case "failed":
      return "text-red-600"
    case "running":
      return "text-blue-600"
    case "waiting":
      return "text-yellow-600"
    case "skipped":
      return "text-muted-foreground"
    default:
      return "text-muted-foreground/60"
  }
}

function toolDisplayName(tool: string): string {
  const names: Record<string, string> = {
    send_email: "Send Email",
    send_telegram: "Send Telegram",
    get_telegram_chats: "Get Telegram Chats",
    get_email_list: "Get Email Contacts",
    get_telegram_messages: "Get Telegram Messages",
    save_email_contact: "Save Email Contact",
  }
  return names[tool] || tool.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
}

export function StepTracker({ steps }: StepTrackerProps) {
  if (!steps || steps.length === 0) return null

  const sorted = [...steps].sort((a, b) => a.index - b.index)

  return (
    <Card className="mt-3 p-3 border border-border/80 bg-background/50">
      <div className="text-xs font-medium text-muted-foreground mb-2">
        Execution Plan
      </div>
      <ul className="space-y-2">
        {sorted.map((step, i) => (
          <li key={step.index} className="flex items-start gap-2">
            <div className="mt-0.5">
              <StatusIcon status={step.status} />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 text-xs sm:text-sm">
                <span className="font-mono text-[11px] text-muted-foreground shrink-0">
                  {i + 1}.
                </span>
                <span className="font-medium truncate">
                  {step.description || toolDisplayName(step.tool)}
                </span>
              </div>
              <div className="flex items-center gap-2 mt-0.5">
                <span
                  className="text-[11px] font-mono text-muted-foreground/70"
                >
                  {toolDisplayName(step.tool)}
                </span>
                <span className={`text-[11px] font-medium ${statusColor(step.status)}`}>
                  {statusLabel(step.status)}
                </span>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}
