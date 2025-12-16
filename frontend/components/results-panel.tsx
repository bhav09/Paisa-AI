"use client"

import { useState } from "react"
import { ChevronDown } from "lucide-react"

interface ResultsPanelProps {
  results: any
  thinking: string
}

export default function ResultsPanel({ results, thinking }: ResultsPanelProps) {
  const [showThinking, setShowThinking] = useState(false)

  // Handle error state
  if (results?.error) {
    return (
      <div className="bg-destructive/10 border border-destructive rounded-lg p-6">
        <h3 className="text-lg font-semibold text-destructive mb-2">Error</h3>
        <p className="text-sm text-foreground">{results.error}</p>
      </div>
    )
  }

  // Handle backend response format (answer, sources, timestamp)
  if (results?.answer) {
    return (
      <div className="space-y-4">
        {/* AI Answer */}
        <div className="bg-card border border-border rounded-lg p-6 space-y-4">
          <h3 className="text-lg font-semibold text-foreground">AI Analysis</h3>
          
          <div className="prose prose-sm max-w-none">
            <p className="text-foreground whitespace-pre-wrap">{results.answer}</p>
          </div>

          {results.sources && results.sources.length > 0 && (
            <div className="pt-4 border-t border-border">
              <p className="text-sm font-medium text-muted-foreground mb-2">Sources:</p>
              <ul className="space-y-1">
                {results.sources.map((source: string, i: number) => (
                  <li key={i} className="text-xs text-muted-foreground">
                    • {source}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {results.timestamp && (
            <p className="text-xs text-muted-foreground">
              {new Date(results.timestamp).toLocaleString()}
            </p>
          )}
        </div>

        {/* View AI's Logic */}
        {thinking && (
          <>
            <button
              onClick={() => setShowThinking(!showThinking)}
              className="flex items-center gap-2 text-sm text-accent hover:text-accent/80 transition-colors"
            >
              <ChevronDown
                className="w-4 h-4 transition-transform"
                style={{
                  transform: showThinking ? "rotate(180deg)" : "rotate(0deg)",
                }}
              />
              View AI's Reasoning Process
            </button>

            {showThinking && (
              <div className="bg-background border border-border rounded-lg p-4">
                <p className="text-sm text-muted-foreground font-mono whitespace-pre-wrap">{thinking}</p>
              </div>
            )}
          </>
        )}
      </div>
    )
  }

  // Fallback for old format (subscriptions, fraudAlerts, recommendations)
  return (
    <div className="space-y-4">
      {/* Actionable Results */}
      <div className="bg-card border border-border rounded-lg p-6 space-y-4">
        <h3 className="text-lg font-semibold text-foreground">Analysis Results</h3>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-4 bg-background rounded-lg border border-border">
            <p className="text-2xl font-bold text-accent">{results.subscriptions || 0}</p>
            <p className="text-sm text-muted-foreground">Subscriptions Identified</p>
          </div>
          <div className="p-4 bg-background rounded-lg border border-border">
            <p className="text-2xl font-bold text-destructive">{results.fraudAlerts || 0}</p>
            <p className="text-sm text-muted-foreground">Potential Issues Found</p>
          </div>
        </div>

        {results.recommendations && results.recommendations.length > 0 && (
          <div className="space-y-2">
            <p className="text-sm font-medium text-foreground">Recommendations:</p>
            <ul className="space-y-2">
              {results.recommendations.map((rec: string, i: number) => (
                <li key={i} className="text-sm text-foreground flex gap-2">
                  <span className="text-accent">✓</span>
                  {rec}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* View AI's Logic */}
      {thinking && (
        <>
          <button
            onClick={() => setShowThinking(!showThinking)}
            className="flex items-center gap-2 text-sm text-accent hover:text-accent/80 transition-colors"
          >
            <ChevronDown
              className="w-4 h-4 transition-transform"
              style={{
                transform: showThinking ? "rotate(180deg)" : "rotate(0deg)",
              }}
            />
            View AI's Logic
          </button>

          {showThinking && (
            <div className="bg-background border border-border rounded-lg p-4">
              <p className="text-sm text-muted-foreground font-mono whitespace-pre-wrap">{thinking}</p>
            </div>
          )}
        </>
      )}
    </div>
  )
}
