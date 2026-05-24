"use client";

import { useState, useCallback } from "react";
import { useChat, ChatMode } from "@/hooks/useChat";
import { ModeToggle } from "@/components/ModeToggle";
import { MessageBubble } from "@/components/MessageBubble";
import { ChatInput } from "@/components/ChatInput";
import { ScrollArea } from "@/components/ui/scroll-area";

export function ChatInterface() {
  const [mode, setMode] = useState<ChatMode>(1);
  const [composerValue, setComposerValue] = useState("");
  const { messages, isLoading, sendMessage, confirmTool, confirmWorkflow, cancelConfirm } =
    useChat(mode);

  const handleSend = useCallback(
    (text: string) => {
      sendMessage(text);
      setComposerValue("");
    },
    [sendMessage]
  );

  const handleAutoSend = useCallback(
    (text: string) => {
      sendMessage(text);
    },
    [sendMessage]
  );

  const handleSaveWorkflow = useCallback(() => {
    sendMessage("save this as a workflow");
  }, [sendMessage]);

  return (
    <div className="flex flex-col h-screen bg-background">
      {/* Fixed Header */}
      <header className="fixed top-0 left-0 right-0 z-50 flex items-center justify-between px-4 py-3 border-b bg-background/95 backdrop-blur-sm">
        <h1 className="text-lg font-semibold">AI Chat</h1>
        <ModeToggle mode={mode} onChange={setMode} />
      </header>

      {/* Messages - with padding for fixed header and input */}
      <ScrollArea className="flex-1 px-4 pt-16 pb-24">
        <div className="flex flex-col gap-4 max-w-3xl mx-auto">
          {messages.length === 0 && (
            <div className="text-center text-muted-foreground py-20">
              <p className="text-lg font-medium">Welcome to AI Chat</p>
              <p className="text-sm mt-1">
                {mode === 1 && "Start a conversation with the AI."}
                {mode === 2 && "Chat with tool access. Tools require confirmation."}
                {mode === 3 && "Dynamic workflow mode. New workflows require confirmation before saving."}
              </p>
            </div>
          )}
          {messages.map((message) => (
            <MessageBubble
              key={message.id}
              message={message}
              onConfirm={confirmTool}
              onCancel={cancelConfirm}
              onConfirmWorkflow={() => confirmWorkflow(true)}
              onCancelWorkflow={() => confirmWorkflow(false)}
              onAutoSend={handleAutoSend}
              onSaveWorkflow={handleSaveWorkflow}
            />
          ))}
          {isLoading && messages.length > 0 && messages[messages.length - 1].role === "user" && (
            <div className="flex justify-start">
              <div className="bg-muted rounded-2xl rounded-bl-sm px-4 py-3">
                <div className="flex gap-1">
                  <span className="w-2 h-2 bg-foreground/40 rounded-full animate-bounce" />
                  <span className="w-2 h-2 bg-foreground/40 rounded-full animate-bounce [animation-delay:0.1s]" />
                  <span className="w-2 h-2 bg-foreground/40 rounded-full animate-bounce [animation-delay:0.2s]" />
                </div>
              </div>
            </div>
          )}
        </div>
      </ScrollArea>

      {/* Fixed Input at Bottom */}
      <div className="fixed bottom-0 left-0 right-0 z-50 bg-background/95 backdrop-blur-sm border-t">
        <div className="max-w-3xl mx-auto px-4">
          <ChatInput
            value={composerValue}
            onValueChange={setComposerValue}
            onSend={handleSend}
            disabled={isLoading}
          />
        </div>
      </div>
    </div>
  );
}
