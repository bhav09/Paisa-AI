"use client"

import { useState, useEffect } from "react"
import { useRouter } from "next/navigation"
import Header from "@/components/header"
import DocumentUpload from "@/components/document-upload"
import ControlPanel from "@/components/control-panel"
import { Button } from "@/components/ui/button"
import { ArrowRight, Loader2, Cloud, Cpu, CheckCircle, XCircle } from "lucide-react"

const API_BASE_URL = "http://localhost:8000"

type ModelMode = "api" | "local"

export default function Home() {
  const router = useRouter()
  const [uploadedFiles, setUploadedFiles] = useState<File[]>([])
  const [uploadedDocIds, setUploadedDocIds] = useState<string[]>([])
  const [analysisDepth, setAnalysisDepth] = useState(50)
  const [isProcessing, setIsProcessing] = useState(false)
  const [uploadStatus, setUploadStatus] = useState<"idle" | "uploading" | "success" | "error">("idle")
  const [modelMode, setModelMode] = useState<ModelMode>("api")
  const [ollamaStatus, setOllamaStatus] = useState<"checking" | "available" | "unavailable">("checking")

  // Check Ollama availability on mount
  useEffect(() => {
    const checkOllama = async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/api/ollama/status`)
        if (response.ok) {
          const data = await response.json()
          setOllamaStatus(data.available ? "available" : "unavailable")
        } else {
          setOllamaStatus("unavailable")
        }
      } catch {
        setOllamaStatus("unavailable")
      }
    }
    checkOllama()
  }, [])

  const handleFileUpload = async (files: File[]) => {
    setUploadedFiles([...uploadedFiles, ...files])
    setUploadStatus("uploading")

    // Upload files to backend
    for (const file of files) {
      try {
        const formData = new FormData()
        formData.append("file", file)

        const response = await fetch(`${API_BASE_URL}/api/upload`, {
          method: "POST",
          body: formData,
        })

        if (response.ok) {
          const data = await response.json()
          setUploadedDocIds(prev => [...prev, data.document_id])
          setUploadStatus("success")
          // Persist doc IDs immediately so Analysis tab doesn't show "No Documents Found"
          if (typeof window !== "undefined") {
            // Avoid stale state by reading from sessionStorage
            const existing = sessionStorage.getItem("documentIds")
            const current: string[] = existing ? JSON.parse(existing) : []
            const nextIds = [...current, data.document_id]
            sessionStorage.setItem("documentIds", JSON.stringify(nextIds))
          }
        } else {
          setUploadStatus("error")
        }
      } catch (error) {
        console.error("Upload failed:", error)
        setUploadStatus("error")
      }
    }
  }

  const handleRemoveFile = (index: number) => {
    setUploadedFiles(uploadedFiles.filter((_, i) => i !== index))
    setUploadedDocIds(uploadedDocIds.filter((_, i) => i !== index))
    if (uploadedFiles.length <= 1) {
      setUploadStatus("idle")
    }
  }

  const handleAnalyze = async () => {
    if (uploadedFiles.length === 0) return

    setIsProcessing(true)

    try {
      // Call analyze API immediately while documents are still in memory
      console.log("🔄 Calling analyze API with doc IDs:", uploadedDocIds)

      const response = await fetch(`${API_BASE_URL}/api/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          document_ids: uploadedDocIds,
          mode: modelMode  // Send selected mode to backend
        }),
      })

      if (response.ok) {
        const analysisData = await response.json()
        console.log("✅ Analysis complete:", analysisData)

        // Store analysis results for the analysis page
        if (typeof window !== "undefined") {
          sessionStorage.setItem("documentIds", JSON.stringify(uploadedDocIds))
          sessionStorage.setItem("analysisData", JSON.stringify(analysisData))
          sessionStorage.setItem("analysisDepth", String(analysisDepth))
          sessionStorage.setItem("modelMode", modelMode)
        }

        router.push("/analysis")
      } else {
        const errorText = await response.text()
        console.error("❌ Analysis failed:", errorText)
        setUploadStatus("error")
        alert("Analysis failed. Please try uploading the document again.")
      }
    } catch (error) {
      console.error("❌ Analysis error:", error)
      setUploadStatus("error")
      alert("Failed to analyze. Make sure the backend is running.")
    } finally {
      setIsProcessing(false)
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <Header />

      <div className="container mx-auto px-4 py-12 max-w-4xl">
        <div className="space-y-8">
          {/* Document Upload Section */}
          <DocumentUpload
            onFileUpload={handleFileUpload}
            uploadedFiles={uploadedFiles}
            onRemoveFile={handleRemoveFile}
          />

          {/* Model Mode Selection */}
          <div className="bg-card border border-border rounded-xl p-6">
            <h3 className="text-lg font-semibold text-white mb-4">Model Mode</h3>
            <div className="grid grid-cols-2 gap-4">
              {/* API Mode */}
              <button
                onClick={() => setModelMode("api")}
                className={`p-4 rounded-lg border-2 transition-all ${modelMode === "api"
                    ? "border-lime-500 bg-lime-500/10"
                    : "border-border hover:border-gray-600"
                  }`}
              >
                <div className="flex items-center gap-3 mb-2">
                  <Cloud className={`w-5 h-5 ${modelMode === "api" ? "text-lime-500" : "text-gray-400"}`} />
                  <span className={`font-medium ${modelMode === "api" ? "text-lime-500" : "text-gray-300"}`}>
                    Cloud API
                  </span>
                </div>
                <p className="text-xs text-gray-500 text-left">
                  NVIDIA Nemotron 3 Nano via API
                </p>
                <p className="text-xs text-gray-600 text-left mt-1">
                  Requires NGC_API_KEY
                </p>
              </button>

              {/* Local Mode */}
              <button
                onClick={() => modelMode !== "local" || ollamaStatus === "available" ? setModelMode("local") : null}
                className={`p-4 rounded-lg border-2 transition-all ${modelMode === "local"
                    ? "border-lime-500 bg-lime-500/10"
                    : "border-border hover:border-gray-600"
                  } ${ollamaStatus === "unavailable" ? "opacity-60" : ""}`}
              >
                <div className="flex items-center gap-3 mb-2">
                  <Cpu className={`w-5 h-5 ${modelMode === "local" ? "text-lime-500" : "text-gray-400"}`} />
                  <span className={`font-medium ${modelMode === "local" ? "text-lime-500" : "text-gray-300"}`}>
                    Local (Ollama)
                  </span>
                  {ollamaStatus === "checking" && (
                    <Loader2 className="w-3 h-3 animate-spin text-gray-400" />
                  )}
                  {ollamaStatus === "available" && (
                    <CheckCircle className="w-3 h-3 text-green-500" />
                  )}
                  {ollamaStatus === "unavailable" && (
                    <XCircle className="w-3 h-3 text-red-500" />
                  )}
                </div>
                <p className="text-xs text-gray-500 text-left">
                  Run models locally with Ollama
                </p>
                <p className="text-xs text-gray-600 text-left mt-1">
                  {ollamaStatus === "available" ? "✓ Ollama running" : "Start Ollama first"}
                </p>
              </button>
            </div>
          </div>

          {/* Control Panel */}
          <ControlPanel analysisDepth={analysisDepth} onAnalysisDepthChange={setAnalysisDepth} />

          {/* Analyze Button */}
          <div className="space-y-4">
            <Button
              onClick={handleAnalyze}
              disabled={uploadedFiles.length === 0 || isProcessing}
              className="w-full flex items-center justify-center gap-3 bg-lime-500 hover:bg-lime-400 text-black font-semibold py-6 text-lg transition-all disabled:opacity-50"
            >
              {isProcessing ? (
                <>
                  <Loader2 className="w-5 h-5 animate-spin" />
                  Processing...
                </>
              ) : (
                <>
                  Analyze Financial Data
                  <ArrowRight className="w-5 h-5" />
                </>
              )}
            </Button>

            {uploadedFiles.length === 0 && (
              <p className="text-center text-sm text-gray-500">
                Upload at least one document to start analysis
              </p>
            )}

            {uploadStatus === "success" && uploadedFiles.length > 0 && (
              <p className="text-center text-sm text-lime-500">
                ✓ {uploadedFiles.length} file(s) ready for analysis
              </p>
            )}
          </div>
        </div>
      </div>
    </main>
  )
}
