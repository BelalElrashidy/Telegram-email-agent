"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import type { SelectionListData } from "@/lib/selectionList"

interface SelectionListCardProps {
  data: SelectionListData
  /** Called when user clicks Use — sends the selection immediately */
  onAutoSend: (text: string) => void
}

export function SelectionListCard({
  data,
  onAutoSend,
}: SelectionListCardProps) {
  if (data.kind === "telegram_chats") {
    return (
      <Card className="mt-3 space-y-2 border border-primary/20 bg-background/80 p-3">
        <div className="text-xs font-medium text-muted-foreground">
          Choose a chat to use
        </div>
        <ul className="space-y-1.5">
          {data.items.map((row) => (
            <li
              key={`${row.chat_id}-${row.index}`}
              className="flex flex-wrap items-center gap-2 text-xs sm:text-sm"
            >
              <span className="w-5 shrink-0 text-muted-foreground tabular-nums">
                {row.index}.
              </span>
              <span className="min-w-0 flex-1 truncate font-medium">
                {row.name}
              </span>
              <span className="shrink-0 font-mono text-[11px] text-muted-foreground sm:text-xs">
                ID {row.chat_id}
              </span>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="h-7 shrink-0 text-xs"
                onClick={() => onAutoSend(`send to chat ${row.chat_id}`)}
              >
                Use
              </Button>
            </li>
          ))}
        </ul>
      </Card>
    )
  }

  if (data.kind === "email_contacts") {
    return (
      <Card className="mt-3 space-y-2 border border-primary/20 bg-background/80 p-3">
        <div className="text-xs font-medium text-muted-foreground">
          Choose a contact to use
        </div>
        <ul className="space-y-1.5">
          {data.items.map((row) => (
            <li
              key={`${row.email}-${row.index}`}
              className="flex flex-wrap items-center gap-2 text-xs sm:text-sm"
            >
              <span className="w-5 shrink-0 text-muted-foreground tabular-nums">
                {row.index}.
              </span>
              <span className="min-w-0 flex-1 truncate font-medium">
                {row.name}
              </span>
              <span className="max-w-[40%] truncate text-[11px] text-muted-foreground sm:text-xs">
                {row.email}
              </span>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="h-7 shrink-0 text-xs"
                onClick={() => onAutoSend(`send to email ${row.email}`)}
              >
                Use
              </Button>
            </li>
          ))}
        </ul>
      </Card>
    )
  }

  return (
    <Card className="mt-3 border border-border/80 bg-background/50 p-3">
      <div className="mb-2 text-xs font-medium text-muted-foreground">
        Recent messages
      </div>
      <ul className="space-y-2 text-xs sm:text-sm">
        {data.items.map((row, i) => (
          <li key={i} className="border-l-2 border-muted pl-2">
            <div className="text-muted-foreground">
              [{row.chat_name}] {row.sender_name}
            </div>
            <div className="wrap-break-word whitespace-pre-wrap">
              {row.message_text}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}
