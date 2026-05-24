"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Send } from "lucide-react";

interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
  /** Controlled — use with `onValueChange` for composer prefill from list picks */
  value?: string;
  onValueChange?: (value: string) => void;
}

export function ChatInput({
  onSend,
  disabled,
  value: controlledValue,
  onValueChange,
}: ChatInputProps) {
  const [internal, setInternal] = useState("");
  const controlled = controlledValue !== undefined;
  const input = controlled ? controlledValue : internal;
  const setInput = controlled ? onValueChange! : setInternal;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || disabled) return;
    onSend(input.trim());
    if (!controlled) setInternal("");
  };

  return (
    <form onSubmit={handleSubmit} className="flex items-center gap-2 py-3">
      <Input
        value={input}
        onChange={(e) => setInput(e.target.value)}
        placeholder="Type a message..."
        disabled={disabled}
        className="flex-1 h-10"
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            handleSubmit(e);
          }
        }}
      />
      <Button 
        type="submit" 
        size="icon" 
        disabled={disabled || !input.trim()}
        className="h-10 w-10 shrink-0"
      >
        <Send className="h-4 w-4" />
      </Button>
    </form>
  );
}
