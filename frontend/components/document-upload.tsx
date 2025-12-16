"use client"

import type React from "react"

import { useState } from "react"
import { X } from "lucide-react"

interface DocumentUploadProps {
  onFileUpload: (files: File[]) => void
  uploadedFiles: File[]
  onRemoveFile: (index: number) => void
}

export default function DocumentUpload({ onFileUpload, uploadedFiles, onRemoveFile }: DocumentUploadProps) {
  const [isDragging, setIsDragging] = useState(false)

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(true)
  }

  const handleDragLeave = () => {
    setIsDragging(false)
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
    const files = Array.from(e.dataTransfer.files)
    onFileUpload(files)
  }

  const handleFileInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.currentTarget.files ? Array.from(e.currentTarget.files) : []
    onFileUpload(files)
  }

  return (
    <div className="space-y-4">
      {/* Drop Zone - Compact 25% smaller */}
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`border-2 border-dashed rounded-lg p-6 text-center transition-colors ${
          isDragging ? "border-lime-500 bg-lime-500/5" : "border-border hover:border-lime-500/50"
        }`}
      >
        <label className="cursor-pointer block">
          <div className="flex items-center justify-center gap-3">
            <span className="text-xl">📄</span>
            <div className="text-left">
              <p className="text-sm font-semibold text-foreground">Drop Statements (PDF, CSV, Images)</p>
              <p className="text-xs text-muted-foreground">or click to browse</p>
            </div>
          </div>
          <input type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.csv" onChange={handleFileInput} className="hidden" />
        </label>
      </div>

      {/* Uploaded Files List - Compact */}
      {uploadedFiles.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-semibold text-muted-foreground">Files ({uploadedFiles.length})</p>
          <div className="space-y-1">
            {uploadedFiles.map((file, index) => (
              <div
                key={index}
                className="flex items-center justify-between p-2 bg-card border border-border rounded-md"
              >
                <span className="text-xs text-foreground truncate max-w-[200px]">{file.name}</span>
                <button
                  onClick={() => onRemoveFile(index)}
                  className="p-0.5 hover:bg-destructive/10 rounded transition-colors"
                  aria-label="Remove file"
                >
                  <X className="w-3 h-3 text-muted-foreground hover:text-destructive" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
