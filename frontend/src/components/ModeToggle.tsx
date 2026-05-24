"use client";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ChatMode } from "@/hooks/useChat";

interface ModeToggleProps {
  mode: ChatMode;
  onChange: (mode: ChatMode) => void;
}

const modes: { value: ChatMode; label: string }[] = [
  { value: 1, label: "Chat" },
  { value: 2, label: "Tools" },
  { value: 3, label: "Dynamic" },
];

export function ModeToggle({ mode, onChange }: ModeToggleProps) {
  return (
    <div className="flex items-center justify-center gap-1 rounded-lg bg-muted p-1">
      {modes.map((m) => (
        <Button
          key={m.value}
          variant={mode === m.value ? "default" : "ghost"}
          size="sm"
          onClick={() => onChange(m.value)}
          className={cn(
            "rounded-md px-4 py-2 text-sm font-medium transition-all",
            mode === m.value && "shadow-sm"
          )}
        >
          {m.label}
        </Button>
      ))}
    </div>
  );
}
