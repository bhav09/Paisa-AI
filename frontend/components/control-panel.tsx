"use client"

interface ControlPanelProps {
  analysisDepth: number
  onAnalysisDepthChange: (value: number) => void
}

export default function ControlPanel({
  analysisDepth,
  onAnalysisDepthChange,
}: ControlPanelProps) {
  return (
    <div className="bg-card border border-border rounded-lg p-6 space-y-6">
      <h3 className="text-lg font-semibold text-foreground">Nemotron 3 Nano Control Panel</h3>

      {/* Analysis Depth Slider */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <label className="text-sm font-medium text-foreground">Analysis Depth</label>
          <span className="text-xs text-muted-foreground">{analysisDepth * 100} tokens</span>
        </div>
        <div className="space-y-2">
          <input
            type="range"
            min="1"
            max="100"
            value={analysisDepth}
            onChange={(e) => onAnalysisDepthChange(Number.parseInt(e.target.value))}
            className="w-full accent-accent"
          />
          <div className="flex justify-between text-xs text-muted-foreground">
            <span>100 tokens</span>
            <span>10,000 tokens</span>
          </div>
        </div>
      </div>

      {/* Reasoning Mode Toggle */}
      {/* Removed Intelligence Mode section */}
    </div>
  )
}
