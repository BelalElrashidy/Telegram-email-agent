"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Save } from "lucide-react"

interface SuggestSaveCardProps {
  onSave: () => void
  onDismiss: () => void
}

export function SuggestSaveCard({ onSave, onDismiss }: SuggestSaveCardProps) {
  return (
    <Card className="mt-3 p-3 border border-primary/20 bg-background/80 space-y-2">
      <div className="text-xs font-medium text-muted-foreground">
        Would you like to save this as a reusable workflow?
      </div>
      <div className="flex gap-2">
        <Button
          type="button"
          variant="default"
          size="sm"
          className="h-7 text-xs"
          onClick={onSave}
        >
          <Save className="w-3 h-3 mr-1" />
          Save Workflow
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-7 text-xs"
          onClick={onDismiss}
        >
          Dismiss
        </Button>
      </div>
    </Card>
  )
}
