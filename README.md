# Paisa AI 💰

**AI-Powered Financial Analysis with NVIDIA Nemotron 3 Nano**

Analyze your spending, chat with your financial data, and get AI-powered insights - all with a beautiful, next-level UI.

![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![Next.js](https://img.shields.io/badge/Next.js-16-black)
![FastAPI](https://img.shields.io/badge/FastAPI-0.109-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

## ✨ Features

- 📊 **Smart Categorization**: Auto-categorizes transactions into 9 categories (Food, Investments, Travel, etc.)
- 🤖 **AI Chat**: Ask questions about your finances using NVIDIA Nemotron Nano V3 (30B parameters)
- 📈 **Beautiful Visualizations**: Interactive pie charts, bar charts, and animated dashboards
- ₹ **INR Support**: Formatted for Indian currency with local platform detection
- 🎨 **Modern UI/UX**: Glassmorphism, smooth animations, gradient backgrounds
- 📄 **Multi-Format**: Supports PDF and CSV files
- 🏠 **Local Mode**: Run completely offline using Ollama (see [Local Setup](LOCAL_SETUP.md))

## 🎯 Categories

Your transactions are automatically categorized into:

🍽️ Grocery & Food | 📈 Investments | ✈️ Travel | 💡 Utilities | 🛍️ Shopping | 🎬 Entertainment | ❤️ Healthcare | 🎓 Education | 📦 Miscellaneous

## 🚀 Quick Start

### Prerequisites

- Python 3.9 or higher
- Node.js 18 or higher
- NVIDIA NGC API Key ([Get free key](https://ngc.nvidia.com/))

### One-Command Setup

**Unix/Mac/Linux:**
```bash
./setup.sh
```

**Windows:**
```bash
setup.bat
```

This will:
- ✅ Create virtual environment in root folder
- ✅ Install all backend dependencies
- ✅ Install all frontend dependencies
- ✅ Create configuration files

### Configure API Key

Edit `backend/.env` and add your NGC API key:
```bash
NGC_API_KEY=your_ngc_api_key_here
```
Get your key from: https://ngc.nvidia.com/

### Running the Application

**Start Both Servers (One Command):**

**Unix/Mac/Linux:**
```bash
./run.sh
```

**Windows:**
```bash
run.bat
```

This starts both backend and frontend automatically!

**Or start manually:**
```bash
# Terminal 1: Backend
source venv/bin/activate  # Unix/Mac
# or
venv\Scripts\activate     # Windows
cd backend && python main.py

# Terminal 2: Frontend
cd frontend && npm run dev
```

### Access the Application

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs

## 📖 Usage

### 1. Upload Documents

- Click the upload area or drag-and-drop
- Supported formats: PDF, CSV
- Example CSV format:

```csv
Date,Description,Amount
2024-01-15,Swiggy Food Order,450
2024-01-16,Zerodha SIP,5000
2024-01-17,Uber Ride,250
```

### 2. Ask Questions

Type questions in the chat interface:
- "What's my total spending?"
- "Which category has the highest expenses?"
- "Show me my investment summary"

### 3. Analyze Spending

Click "**Analyze Spending**" button to see:
- Interactive pie and bar charts
- Category-wise breakdown
- AI-generated financial insights
- Transaction details

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────┐
│  Frontend (Next.js 16 + Tailwind + Framer)     │
│  - Upload Interface                             │
│  - AI Chat UI                                   │
│  - Analysis Dashboard                           │
└─────────────────┬───────────────────────────────┘
                  │ HTTP/REST
┌─────────────────▼───────────────────────────────┐
│  Backend (FastAPI)                              │
│  ├─ Document Processor (PDF/CSV)               │
│  ├─ Transaction Categorizer                    │
│  └─ LLM Service (NVIDIA Nemotron Nano V3)     │
└─────────────────┬───────────────────────────────┘
                  │ OpenAI-compatible API
┌─────────────────▼───────────────────────────────┐
│  NVIDIA NGC (Nemotron Nano V3 - 30B params)    │
└─────────────────────────────────────────────────┘
```

## 📁 Project Structure

```
.
├── install.py              # Smart installer script
├── README.md              # This file
├── backend/
│   ├── main.py            # FastAPI application
│   ├── config.py          # Configuration
│   ├── requirements.txt   # Python dependencies
│   ├── services/
│   │   ├── llm_service.py         # NVIDIA AI integration
│   │   ├── document_processor.py  # PDF/CSV processing
│   │   └── categorizer.py         # Transaction categorization
│   ├── examples/          # Usage examples
│   └── test_api.py       # API tests
└── frontend/
    ├── app/
    │   ├── page.tsx              # Home page
    │   └── analysis/page.tsx     # Analysis dashboard
    ├── components/        # UI components
    └── package.json       # Node dependencies
```

## 🔧 Configuration

### Environment Variables

Create `backend/.env`:
```bash
NGC_API_KEY=your_ngc_api_key_here
API_HOST=0.0.0.0
API_PORT=8000
```

### Customization

**Add Custom Categories:**
Edit `backend/services/categorizer.py`:
```python
CATEGORY_KEYWORDS = {
    "your_category": ["keyword1", "keyword2"],
    # ... existing categories
}
```

**Change API URL:**
Update fetch URLs in `frontend/app/page.tsx` and `frontend/app/analysis/page.tsx` if backend runs on different port.

## 🧪 Testing

```bash
# Test Backend API
cd backend
python test_api.py

# Test with examples
python examples/example_usage.py

# Create sample PDF
pip install reportlab
python examples/create_sample_pdf.py
```

## 🎨 Tech Stack

| Component | Technology |
|-----------|-----------|
| **Backend** | FastAPI, Python 3.9+ |
| **AI Model** | NVIDIA Nemotron Nano V3 (30B) |
| **Frontend** | Next.js 16, React 19 |
| **Styling** | Tailwind CSS |
| **Animations** | Framer Motion |
| **Charts** | Recharts |
| **Components** | Radix UI |
| **PDF Processing** | pdfplumber |
| **Data Analysis** | pandas |

**Made with ❤️ using NVIDIA Nemotron Nano V3**

*Analyze smarter, spend better, save more!* 💰✨
