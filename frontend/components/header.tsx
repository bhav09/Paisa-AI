"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"

export default function Header() {
  const pathname = usePathname()
  
  return (
    <header className="border-b border-border bg-black">
      <div className="container mx-auto px-4 py-6 max-w-5xl">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-8">
            <Link href="/" className="space-y-1">
              <h1 className="text-2xl font-bold text-white">
                <span className="text-lime-500">Paisa</span> AI
              </h1>
              <p className="text-xs text-gray-400">Smart money insights</p>
            </Link>
            
            {/* Navigation Tabs */}
            <nav className="flex items-center gap-1">
              <Link 
                href="/"
                className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${
                  pathname === "/" 
                    ? "bg-lime-500/10 text-lime-500" 
                    : "text-gray-400 hover:text-white hover:bg-white/5"
                }`}
              >
                Upload
              </Link>
              <Link 
                href="/analysis"
                className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${
                  pathname === "/analysis" 
                    ? "bg-lime-500/10 text-lime-500" 
                    : "text-gray-400 hover:text-white hover:bg-white/5"
                }`}
              >
                Analysis
              </Link>
            </nav>
          </div>

          <div className="flex flex-col items-end gap-1">
            <div className="flex items-center gap-2">
              <img src="/nvidia-logo.png" alt="NVIDIA Logo" className="h-10 w-auto" />
              <div className="text-right">
                <p className="text-xs text-gray-400">Powered by</p>
                <p className="text-sm font-bold text-lime-500">Nemotron 3 Nano</p>
              </div>
            </div>
            <span className="text-xs text-gray-500">100% Local Compute</span>
          </div>
        </div>
      </div>
    </header>
  )
}
