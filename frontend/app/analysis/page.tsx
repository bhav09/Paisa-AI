"use client"

import { useState, useEffect, useRef } from "react"
import { useRouter } from "next/navigation"
import Header from "@/components/header"
import { ChevronDown, Send, TrendingUp, TrendingDown, DollarSign, PieChart, BarChart3, MessageSquare, AlertCircle, FileText } from "lucide-react"

const API_BASE_URL = "http://localhost:8000"

interface CategoryData {
  name: string
  amount: number
  count: number
  percentage: number
  color: string
}

interface ChatMessage {
  role: "user" | "assistant"
  content: string
  timestamp: Date
}

interface ProcessingLog {
  step: string
  status: "pending" | "processing" | "done" | "error"
  message?: string
}

// Fixed 8 category colors
const CATEGORY_COLORS: Record<string, string> = {
  "Individual Payments": "#14b8a6",  // Teal
  "Grocery & Food": "#84cc16",       // Lime green
  "Investments": "#22c55e",          // Green
  "Travel & Transport": "#06b6d4",   // Cyan
  "Utilities & Bills": "#8b5cf6",    // Purple
  "Shopping": "#f59e0b",             // Amber
  "Healthcare": "#ef4444",           // Red
  "Miscellaneous": "#6b7280",        // Gray
}

// Get color for category
const getCategoryColor = (name: string, index: number): string => {
  if (CATEGORY_COLORS[name]) {
    return CATEGORY_COLORS[name]
  }
  // Fallback colors for any edge cases
  const fallback = ["#3b82f6", "#ec4899", "#f97316", "#10b981", "#a855f7", "#0ea5e9", "#f43f5e", "#64748b"]
  return fallback[index % fallback.length]
}

export default function AnalysisPage() {
  const router = useRouter()
  const [isLoading, setIsLoading] = useState(true)
  const [categories, setCategories] = useState<CategoryData[]>([])
  const [totalSpending, setTotalSpending] = useState(0)
  const [totalTransactions, setTotalTransactions] = useState(0)
  const [insights, setInsights] = useState<string[]>([])
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([])
  const [chatInput, setChatInput] = useState("")
  const [isSending, setIsSending] = useState(false)
  const [activeView, setActiveView] = useState<"pie" | "bar">("pie")
  const [documentIds, setDocumentIds] = useState<string[]>([])
  const [rawData, setRawData] = useState<string>("")
  const [processingLogs, setProcessingLogs] = useState<ProcessingLog[]>([])
  const [hasDocuments, setHasDocuments] = useState(true)
  const [modelMode, setModelMode] = useState("api")
  const chatEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    // First check if we have pre-fetched analysis data
    const storedAnalysis = sessionStorage.getItem("analysisData")
    const storedDocIds = sessionStorage.getItem("documentIds")
    const storedMode = sessionStorage.getItem("modelMode")

    if (storedMode) {
      setModelMode(storedMode)
    }

    if (storedAnalysis) {
      try {
        const data = JSON.parse(storedAnalysis)
        console.log("✅ Using pre-fetched analysis data:", data)

        if (storedDocIds) {
          setDocumentIds(JSON.parse(storedDocIds))
        }

        // Process the stored analysis data
        processAnalysisData(data)

        // Clear the stored data to prevent stale results
        sessionStorage.removeItem("analysisData")
        return
      } catch (e) {
        console.error("Failed to parse stored analysis:", e)
      }
    }

    // Fallback: try to fetch from API (might fail if backend was restarted)
    if (storedDocIds) {
      try {
        const ids = JSON.parse(storedDocIds)
        if (ids && ids.length > 0) {
          setDocumentIds(ids)
          console.log("📄 Found document IDs:", ids)
          fetchAnalysisData(ids)
        } else {
          console.log("⚠️ Empty document IDs array")
          // As a last resort, ask backend for known documents (including persisted CSVs)
          fetch(`${API_BASE_URL}/api/documents`)
            .then((r) => (r.ok ? r.json() : null))
            .then((data) => {
              const docs = data?.documents || []
              const ids = docs.map((d: any) => d.id).filter(Boolean)
              if (ids.length > 0) {
                sessionStorage.setItem("documentIds", JSON.stringify(ids))
                setHasDocuments(true)
                setDocumentIds(ids)
                fetchAnalysisData(ids)
              } else {
                setHasDocuments(false)
                setIsLoading(false)
              }
            })
            .catch(() => {
              setHasDocuments(false)
              setIsLoading(false)
            })
        }
      } catch (e) {
        console.log("⚠️ Failed to parse document IDs")
        fetch(`${API_BASE_URL}/api/documents`)
          .then((r) => (r.ok ? r.json() : null))
          .then((data) => {
            const docs = data?.documents || []
            const ids = docs.map((d: any) => d.id).filter(Boolean)
            if (ids.length > 0) {
              sessionStorage.setItem("documentIds", JSON.stringify(ids))
              setHasDocuments(true)
              setDocumentIds(ids)
              fetchAnalysisData(ids)
            } else {
              setHasDocuments(false)
              setIsLoading(false)
            }
          })
          .catch(() => {
            setHasDocuments(false)
            setIsLoading(false)
          })
      }
    } else {
      console.log("⚠️ No documents found in session")
      // As a last resort, ask backend for known documents (including persisted CSVs)
      fetch(`${API_BASE_URL}/api/documents`)
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          const docs = data?.documents || []
          const ids = docs.map((d: any) => d.id).filter(Boolean)
          if (ids.length > 0) {
            sessionStorage.setItem("documentIds", JSON.stringify(ids))
            setHasDocuments(true)
            setDocumentIds(ids)
            fetchAnalysisData(ids)
          } else {
            setHasDocuments(false)
            setIsLoading(false)
          }
        })
        .catch(() => {
          setHasDocuments(false)
          setIsLoading(false)
        })
    }
  }, [])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [chatMessages])

  const addLog = (step: string, status: ProcessingLog["status"], message?: string) => {
    setProcessingLogs(prev => {
      const existing = prev.findIndex(l => l.step === step)
      if (existing >= 0) {
        const updated = [...prev]
        updated[existing] = { step, status, message }
        return updated
      }
      return [...prev, { step, status, message }]
    })
  }

  const formatINR = (amount: number) => {
    return new Intl.NumberFormat("en-IN", {
      maximumFractionDigits: 0,
    }).format(amount)
  }

  const processAnalysisData = (data: any) => {
    // Store raw extracted data for reference
    if (data.raw_data) {
      setRawData(data.raw_data)
    }

    // Transform category data with unique colors
    const categoryList: CategoryData[] = Object.entries(data.categories || {}).map(
      ([name, info]: [string, any], index: number) => ({
        name,
        amount: info.total || 0,
        count: info.count || 0,
        percentage: 0,
        color: getCategoryColor(name, index),
      })
    )

    const total = categoryList.reduce((sum, cat) => sum + cat.amount, 0)
    categoryList.forEach((cat) => {
      cat.percentage = total > 0 ? (cat.amount / total) * 100 : 0
    })

    // Sort by amount descending
    categoryList.sort((a, b) => b.amount - a.amount)

    setCategories(categoryList)
    setTotalSpending(total)
    setTotalTransactions(categoryList.reduce((sum, cat) => sum + cat.count, 0))
    setInsights(data.insights || [])

    // Add welcome message with actual data summary
    const txnCount = data.transaction_count || categoryList.reduce((sum, cat) => sum + cat.count, 0)
    setChatMessages([
      {
        role: "assistant",
        content: `I've analyzed your financial documents and found ${categoryList.length} spending categories with a total of ₹${formatINR(total)} across ${txnCount} transactions. Ask me anything about your spending patterns!`,
        timestamp: new Date(),
      },
    ])

    setIsLoading(false)
  }

  const fetchAnalysisData = async (docIds: string[]) => {
    setIsLoading(true)
    setProcessingLogs([])

    addLog("Connecting to server", "processing")

    try {
      console.log("🔄 Fetching analysis for documents:", docIds)
      addLog("Connecting to server", "done")
      addLog("Processing documents", "processing")

      const response = await fetch(`${API_BASE_URL}/api/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ document_ids: docIds }),
      })

      if (response.ok) {
        const data = await response.json()
        console.log("✅ Analysis response:", data)

        addLog("Processing documents", "done")
        addLog("Extracting financial data", "processing")

        // Store raw extracted data for reference
        if (data.raw_data) {
          setRawData(data.raw_data)
          console.log("📊 Raw extracted data:", data.raw_data.substring(0, 500))
        }

        addLog("Extracting financial data", "done")
        addLog("Categorizing transactions", "processing")

        // Transform category data with unique colors
        const categoryList: CategoryData[] = Object.entries(data.categories || {}).map(
          ([name, info]: [string, any], index: number) => ({
            name,
            amount: info.total || 0,
            count: info.count || 0,
            percentage: 0,
            color: getCategoryColor(name, index),
          })
        )

        const total = categoryList.reduce((sum, cat) => sum + cat.amount, 0)
        categoryList.forEach((cat) => {
          cat.percentage = total > 0 ? (cat.amount / total) * 100 : 0
        })

        // Sort by amount descending
        categoryList.sort((a, b) => b.amount - a.amount)

        addLog("Categorizing transactions", "done")
        addLog("Generating insights", "done")

        setCategories(categoryList)
        setTotalSpending(total)
        setTotalTransactions(categoryList.reduce((sum, cat) => sum + cat.count, 0))
        setInsights(data.insights || [])

        // Add welcome message with actual data summary
        const docCount = docIds.length
        setChatMessages([
          {
            role: "assistant",
            content: `I've analyzed ${docCount} document(s) and found ${categoryList.length} spending categories with a total of ₹${formatINR(total)} across ${categoryList.reduce((sum, cat) => sum + cat.count, 0)} transactions. Ask me anything about your spending patterns!`,
            timestamp: new Date(),
          },
        ])
      } else {
        // Handle 404 - documents not found (backend restarted)
        if (response.status === 404) {
          console.log("⚠️ Documents not found - backend may have restarted")
          sessionStorage.removeItem("documentIds")
          sessionStorage.removeItem("analysisData")
          setHasDocuments(false)
        } else {
          const errorText = await response.text()
          console.error("❌ Analysis failed:", errorText)
          addLog("Processing documents", "error", "Failed to process documents")

          setChatMessages([
            {
              role: "assistant",
              content: `Analysis failed. Please try uploading your documents again.`,
              timestamp: new Date(),
            },
          ])
        }
      }
    } catch (error) {
      console.error("❌ Failed to fetch analysis:", error)
      addLog("Connecting to server", "error", "Connection failed")

      // On connection error, show no documents state
      setHasDocuments(false)

      setChatMessages([
        {
          role: "assistant",
          content: "I couldn't connect to the analysis server. Please make sure the backend is running.",
          timestamp: new Date(),
        },
      ])
    } finally {
      setIsLoading(false)
    }
  }

  const handleSendMessage = async () => {
    if (!chatInput.trim() || isSending) return

    const userMessage: ChatMessage = {
      role: "user",
      content: chatInput,
      timestamp: new Date(),
    }

    setChatMessages((prev) => [...prev, userMessage])
    setChatInput("")
    setIsSending(true)

    // Add empty assistant message for streaming
    const assistantMsgId = Date.now()
    setChatMessages((prev) => [
      ...prev,
      {
        role: "assistant",
        content: "",
        timestamp: new Date(),
      },
    ])

    try {
      const response = await fetch(`${API_BASE_URL}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: userMessage.content,
          document_ids: documentIds,
          enable_thinking: true,
          mode: modelMode // Use selected mode
        }),
      })

      if (!response.ok) {
        throw new Error("Network response was not ok")
      }

      if (!response.body) return

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let done = false
      let fullContent = ""

      while (!done) {
        const { value, done: doneReading } = await reader.read()
        done = doneReading

        if (value) {
          const chunk = decoder.decode(value, { stream: true })
          fullContent += chunk

          // Update last message with new content
          setChatMessages((prev) => {
            const newMessages = [...prev]
            const lastMsg = newMessages[newMessages.length - 1]
            if (lastMsg.role === "assistant") {
              lastMsg.content = fullContent
            }
            return newMessages
          })
        }
      }

    } catch (error) {
      console.error("Chat error:", error)
      setChatMessages((prev) => {
        const newMessages = [...prev]
        const lastMsg = newMessages[newMessages.length - 1]
        if (lastMsg.role === "assistant") {
          lastMsg.content += "\n\n(Error: Could not complete response. Please check backend connection.)"
        }
        return newMessages
      })
    } finally {
      setIsSending(false)
    }
  }

  const maxAmount = Math.max(...categories.map((c) => c.amount), 1)

  return (
    <main className="min-h-screen bg-background text-foreground">
      <Header />

      <div className="container mx-auto px-4 py-8 max-w-6xl">
        {/* No Documents State */}
        {!hasDocuments && !isLoading ? (
          <div className="flex items-center justify-center h-96">
            <div className="text-center space-y-6 max-w-md">
              <div className="p-4 bg-amber-500/10 rounded-full w-fit mx-auto">
                <FileText className="w-12 h-12 text-amber-500" />
              </div>
              <div className="space-y-2">
                <h2 className="text-xl font-semibold text-white">No Documents Found</h2>
                <p className="text-gray-400">
                  Please upload your financial documents first to see the analysis.
                </p>
              </div>
              <button
                onClick={() => router.push("/")}
                className="px-6 py-3 bg-lime-500 hover:bg-lime-400 text-black font-semibold rounded-lg transition-colors"
              >
                Upload Documents
              </button>
            </div>
          </div>
        ) : isLoading ? (
          <div className="flex items-center justify-center h-96">
            <div className="text-center space-y-6">
              <div className="w-16 h-16 border-4 border-lime-500 border-t-transparent rounded-full animate-spin mx-auto" />
              <div className="space-y-2">
                <p className="text-white font-medium">Analyzing your financial data...</p>
                <p className="text-sm text-gray-500">Using NVIDIA Nemotron Parse</p>
              </div>

              {/* Processing Logs */}
              <div className="space-y-2 text-left max-w-xs mx-auto">
                {processingLogs.map((log, index) => (
                  <div key={index} className="flex items-center gap-3 text-sm">
                    {log.status === "processing" && (
                      <div className="w-4 h-4 border-2 border-lime-500 border-t-transparent rounded-full animate-spin" />
                    )}
                    {log.status === "done" && (
                      <span className="text-lime-500">✓</span>
                    )}
                    {log.status === "error" && (
                      <span className="text-red-500">✗</span>
                    )}
                    {log.status === "pending" && (
                      <span className="text-gray-500">○</span>
                    )}
                    <span className={
                      log.status === "done" ? "text-lime-500" :
                        log.status === "error" ? "text-red-500" :
                          log.status === "processing" ? "text-white" :
                            "text-gray-500"
                    }>
                      {log.step}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Left Column - Stats & Visualization */}
            <div className="lg:col-span-2 space-y-6">
              {/* Summary Cards */}
              <div className="grid grid-cols-3 gap-4">
                <div className="bg-card border border-border rounded-xl p-5">
                  <div className="flex items-center gap-3 mb-2">
                    <div className="p-2 bg-lime-500/10 rounded-lg">
                      <DollarSign className="w-5 h-5 text-lime-500" />
                    </div>
                    <span className="text-sm text-gray-400">Total Spending</span>
                  </div>
                  <p className="text-2xl font-bold text-white">₹{formatINR(totalSpending)}</p>
                </div>

                <div className="bg-card border border-border rounded-xl p-5">
                  <div className="flex items-center gap-3 mb-2">
                    <div className="p-2 bg-cyan-500/10 rounded-lg">
                      <TrendingUp className="w-5 h-5 text-cyan-500" />
                    </div>
                    <span className="text-sm text-gray-400">Transactions</span>
                  </div>
                  <p className="text-2xl font-bold text-white">{totalTransactions}</p>
                </div>

                <div className="bg-card border border-border rounded-xl p-5">
                  <div className="flex items-center gap-3 mb-2">
                    <div className="p-2 bg-purple-500/10 rounded-lg">
                      <PieChart className="w-5 h-5 text-purple-500" />
                    </div>
                    <span className="text-sm text-gray-400">Categories</span>
                  </div>
                  <p className="text-2xl font-bold text-white">{categories.length}</p>
                </div>
              </div>

              {/* Chart Section */}
              <div className="bg-card border border-border rounded-xl p-6">
                <div className="flex items-center justify-between mb-6">
                  <h2 className="text-lg font-semibold text-white">Spending Distribution</h2>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setActiveView("pie")}
                      className={`p-2 rounded-lg transition-colors ${activeView === "pie"
                        ? "bg-lime-500/20 text-lime-500"
                        : "text-gray-400 hover:bg-white/5"
                        }`}
                    >
                      <PieChart className="w-5 h-5" />
                    </button>
                    <button
                      onClick={() => setActiveView("bar")}
                      className={`p-2 rounded-lg transition-colors ${activeView === "bar"
                        ? "bg-lime-500/20 text-lime-500"
                        : "text-gray-400 hover:bg-white/5"
                        }`}
                    >
                      <BarChart3 className="w-5 h-5" />
                    </button>
                  </div>
                </div>

                {activeView === "pie" ? (
                  /* Pie Chart Visualization */
                  <div className="flex items-center gap-8">
                    <div className="relative w-48 h-48 flex-shrink-0">
                      <svg viewBox="0 0 100 100" className="w-full h-full -rotate-90">
                        {categories.reduce(
                          (acc, cat, index) => {
                            const circumference = 2 * Math.PI * 40
                            const strokeDasharray = (cat.percentage / 100) * circumference
                            const strokeDashoffset = -acc.offset

                            acc.elements.push(
                              <circle
                                key={cat.name}
                                cx="50"
                                cy="50"
                                r="40"
                                fill="none"
                                stroke={cat.color}
                                strokeWidth="20"
                                strokeDasharray={`${strokeDasharray} ${circumference}`}
                                strokeDashoffset={strokeDashoffset}
                                className="transition-all duration-500"
                              />
                            )
                            acc.offset += strokeDasharray
                            return acc
                          },
                          { elements: [] as JSX.Element[], offset: 0 }
                        ).elements}
                      </svg>
                      <div className="absolute inset-0 flex items-center justify-center">
                        <div className="text-center">
                          <p className="text-2xl font-bold text-white">₹{formatINR(totalSpending)}</p>
                          <p className="text-xs text-gray-400">Total</p>
                        </div>
                      </div>
                    </div>

                    {/* Legend */}
                    <div className="flex-1 grid grid-cols-2 gap-3">
                      {categories.map((cat) => (
                        <div key={cat.name} className="flex items-center gap-2">
                          <div
                            className="w-3 h-3 rounded-full flex-shrink-0"
                            style={{ backgroundColor: cat.color }}
                          />
                          <div className="min-w-0">
                            <p className="text-sm text-white truncate">{cat.name}</p>
                            <p className="text-xs text-gray-400">
                              ₹{formatINR(cat.amount)} ({cat.percentage.toFixed(1)}%)
                            </p>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  /* Bar Chart Visualization */
                  <div className="space-y-3">
                    {categories.map((cat) => (
                      <div key={cat.name} className="space-y-1">
                        <div className="flex justify-between text-sm">
                          <span className="text-white">{cat.name}</span>
                          <span className="text-gray-400">₹{formatINR(cat.amount)}</span>
                        </div>
                        <div className="h-6 bg-white/5 rounded-lg overflow-hidden">
                          <div
                            className="h-full rounded-lg transition-all duration-500 flex items-center px-2"
                            style={{
                              width: `${(cat.amount / maxAmount) * 100}%`,
                              backgroundColor: cat.color,
                            }}
                          >
                            <span className="text-xs font-medium text-black">
                              {cat.count} txns
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* AI Insights */}
              <div className="bg-card border border-border rounded-xl p-6">
                <div className="flex items-center gap-3 mb-4">
                  <div className="p-2 bg-lime-500/10 rounded-lg">
                    <TrendingDown className="w-5 h-5 text-lime-500" />
                  </div>
                  <h2 className="text-lg font-semibold text-white">AI Insights</h2>
                </div>
                <ul className="space-y-3">
                  {insights.map((insight, index) => (
                    <li key={index} className="flex gap-3 text-sm">
                      <span className="text-lime-500 mt-0.5">•</span>
                      <span className="text-gray-300">{insight}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Right Column - Chat */}
            <div className="lg:col-span-1">
              <div className="bg-card border border-border rounded-xl h-[calc(100vh-180px)] flex flex-col sticky top-4">
                {/* Chat Header */}
                <div className="p-4 border-b border-border">
                  <div className="flex items-center gap-3">
                    <div className="p-2 bg-lime-500/10 rounded-lg">
                      <MessageSquare className="w-5 h-5 text-lime-500" />
                    </div>
                    <div>
                      <h2 className="font-semibold text-white">Chat with your data</h2>
                      <p className="text-xs text-gray-400">Ask questions about your finances</p>
                    </div>
                  </div>
                </div>

                {/* Chat Messages */}
                <div className="flex-1 overflow-y-auto p-4 space-y-4">
                  {chatMessages.map((msg, index) => (
                    <div
                      key={index}
                      className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                    >
                      <div
                        className={`max-w-[85%] rounded-2xl px-4 py-2.5 ${msg.role === "user"
                          ? "bg-lime-500 text-black"
                          : "bg-white/5 text-gray-200"
                          }`}
                      >
                        <p className="text-sm">{msg.content}</p>
                        <p
                          className={`text-xs mt-1 ${msg.role === "user" ? "text-lime-800" : "text-gray-500"
                            }`}
                        >
                          {msg.timestamp.toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </p>
                      </div>
                    </div>
                  ))}
                  {isSending && (
                    <div className="flex justify-start">
                      <div className="bg-white/5 rounded-2xl px-4 py-3">
                        <div className="flex gap-1">
                          <div className="w-2 h-2 bg-lime-500 rounded-full animate-bounce" />
                          <div className="w-2 h-2 bg-lime-500 rounded-full animate-bounce delay-100" />
                          <div className="w-2 h-2 bg-lime-500 rounded-full animate-bounce delay-200" />
                        </div>
                      </div>
                    </div>
                  )}
                  <div ref={chatEndRef} />
                </div>

                {/* Chat Input */}
                <div className="p-4 border-t border-border">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={chatInput}
                      onChange={(e) => setChatInput(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && handleSendMessage()}
                      placeholder="Ask about your spending..."
                      className="flex-1 px-4 py-2.5 bg-white/5 border border-border rounded-xl text-white placeholder:text-gray-500 focus:outline-none focus:ring-2 focus:ring-lime-500/50 text-sm"
                    />
                    <button
                      onClick={handleSendMessage}
                      disabled={isSending || !chatInput.trim()}
                      className="p-2.5 bg-lime-500 hover:bg-lime-400 disabled:opacity-50 disabled:cursor-not-allowed rounded-xl transition-colors"
                    >
                      <Send className="w-5 h-5 text-black" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </main>
  )
}

