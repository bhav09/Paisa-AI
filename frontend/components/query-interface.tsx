"use client"

import { Button } from "@/components/ui/button"
import { Loader2 } from "lucide-react"

interface QueryInterfaceProps {
  query: string
  onQueryChange: (query: string) => void
  onAnalyze: () => void
  isProcessing: boolean
  processingTime: number
}

export default function QueryInterface({
  query,
  onQueryChange,
  onAnalyze,
  isProcessing,
  processingTime,
}: QueryInterfaceProps) {
  return (
    <div className="space-y-4">
      <div className="space-y-3">
        <label className="text-sm font-medium text-foreground">Ask a Question</label>
        <input
          type="text"
          placeholder="Find recurring charges > $50 that are non-essential..."
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          className="w-full px-4 py-3 bg-card border border-border rounded-lg text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-accent"
        />
      </div>

      <div className="flex gap-4 items-center">
        <Button
          onClick={onAnalyze}
          disabled={isProcessing}
          className="flex items-center gap-2 bg-accent hover:bg-accent/90 text-accent-foreground"
        >
          {isProcessing ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              Processing...
            </>
          ) : (
            "Analyze"
          )}
        </Button>

        {isProcessing && <div className="text-sm text-muted-foreground">{processingTime}s remaining</div>}
      </div>
    </div>
  )
}
