"use client";

import { useMemo } from "react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { Message } from "@/hooks/useChat";
import { ConfirmCard } from "./ConfirmCard";
import { WorkflowConfirmCard } from "./WorkflowConfirmCard";
import { WorkflowBadge } from "./WorkflowBadge";
import { SelectionListCard } from "./SelectionListCard";
import { SuggestSaveCard } from "./SuggestSaveCard"
import { StepTracker } from "./StepTracker";
import {
  parseSelectionListFromContent,
  type SelectionListData,
} from "@/lib/selectionList";

interface MessageBubbleProps {
  message: Message;
  onConfirm: (
    assistantMessageId: string,
    tool: string,
    args: Record<string, any>
  ) => void;
  onCancel: () => void;
  onConfirmWorkflow: () => void;
  onCancelWorkflow?: () => void;
  /** Called when user selects an item from a list — sends immediately */
  onAutoSend?: (text: string) => void;
  /** Called when user wants to save the current task as a workflow */
  onSaveWorkflow?: () => void;
}

export function MessageBubble({
  message,
  onConfirm,
  onCancel,
  onConfirmWorkflow,
  onCancelWorkflow,
  onAutoSend,
  onSaveWorkflow,
}: MessageBubbleProps) {
  const isUser = message.role === "user";

  const derivedSelection = useMemo((): SelectionListData | null => {
    if (message.role !== "assistant" || message.selectionList) return null;
    return parseSelectionListFromContent(message.content);
  }, [message.role, message.selectionList, message.content]);

  const listToShow = message.selectionList ?? derivedSelection;

  return (
    <div
      className={cn(
        "flex w-full",
        isUser ? "justify-end" : "justify-start"
      )}
    >
      <div
        className={cn(
          "max-w-[85%] sm:max-w-[75%] rounded-2xl px-4 py-3 text-sm leading-relaxed",
          isUser
            ? "bg-primary text-primary-foreground rounded-br-sm"
            : "bg-muted text-foreground rounded-bl-sm"
        )}
      >
        <div className="whitespace-pre-wrap">
          {typeof message.content === "string"
            ? message.content || "\u00a0"
            : JSON.stringify(message.content)}
        </div>

        {!isUser && message.steps && message.steps.length > 0 && (
          <StepTracker steps={message.steps} />
        )}

        {!isUser && message.confirmData && (
          <ConfirmCard
            tool={message.confirmData.tool}
            args={message.confirmData.args}
            onConfirm={() =>
              onConfirm(
                message.id,
                message.confirmData!.tool,
                message.confirmData!.args
              )
            }
            onCancel={onCancel}
          />
        )}

        {!isUser && message.workflowConfirmData && (
          <WorkflowConfirmCard
            workflowName={message.workflowConfirmData.workflow_name}
            description={message.workflowConfirmData.description}
            schema={message.workflowConfirmData.schema}
            onConfirm={onConfirmWorkflow}
            onCancel={onCancelWorkflow || onCancel}
          />
        )}

        {!isUser && message.metadata?.workflow_saved && (
          <WorkflowBadge name={message.metadata.workflow_name as string} />
        )}

        {!isUser && message.metadata?.workflow_found && (
          <Badge variant="outline" className="mt-2 text-xs">
            Saved workflow
          </Badge>
        )}

        {!isUser && listToShow && onAutoSend && (
          <SelectionListCard
            data={listToShow}
            onAutoSend={onAutoSend}
          />
        )}

        {!isUser && message.metadata?.suggest_save && onSaveWorkflow && (
          <SuggestSaveCard
            onSave={onSaveWorkflow}
            onDismiss={onCancel}
          />
        )}
      </div>
    </div>
  );
}
