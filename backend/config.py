"""
Configuration settings for the backend application
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Settings:
    """Application settings"""
    
    # API Configuration
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "8000"))
    
    # NVIDIA NGC Configuration
    NGC_API_KEY: str = os.getenv("NGC_API_KEY", "")
    NGC_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
    NEMOTRON_MODEL: str = "private/nvidia/nemotron-nano-3-30b-a3b"
    # Parse model support removed (VL-only extraction pipeline)

    # Nemotron codegen toggle (useful for tests / offline runs)
    NEMOTRON_CODEGEN_ENABLED: bool = os.getenv("NEMOTRON_CODEGEN_ENABLED", "1").lower() in {"1", "true", "yes"}
    
    # CORS Configuration - Restrict to specific origins
    CORS_ORIGINS: list = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
    ]

    # File Upload Configuration
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10 MB
    ALLOWED_EXTENSIONS: set = {".pdf", ".csv", ".jpg", ".jpeg", ".png"}
    ALLOWED_MIME_TYPES: set = {
        "application/pdf",
        "text/csv",
        "application/vnd.ms-excel",  # CSV alternative
        "image/jpeg",
        "image/jpg",
        "image/png"
    }
    
    # LLM Configuration
    DEFAULT_MAX_TOKENS: int = 4096
    DEFAULT_TEMPERATURE_THINKING: float = 1.0
    DEFAULT_TEMPERATURE_NO_THINKING: float = 0.0
    DEFAULT_TOP_P: float = 0.95
    DEFAULT_FREQUENCY_PENALTY: float = 1.0

    # Throttling / rate limiting
    # When making parallel NVIDIA API calls (e.g., PDF page vision extraction),
    # stagger task submissions by N seconds to avoid 429 Too Many Requests.
    VISION_REQUEST_STAGGER_SECONDS: float = float(os.getenv("VISION_REQUEST_STAGGER_SECONDS", "1.0"))
    
    # Storage (for future database integration)
    STORAGE_TYPE: str = os.getenv("STORAGE_TYPE", "memory")  # memory, postgres, mongodb
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    
    @classmethod
    def validate(cls):
        """Validate required settings"""
        if not cls.NGC_API_KEY:
            raise ValueError(
                "NGC_API_KEY is not set. Please set it in your .env file or environment variables."
            )

        # Validate API key format (NVIDIA NGC keys start with 'nvapi-')
        if not cls.NGC_API_KEY.startswith('nvapi-'):
            raise ValueError(
                "Invalid NGC_API_KEY format. NVIDIA API keys should start with 'nvapi-'."
            )

        # Validate file size limits
        if cls.MAX_UPLOAD_SIZE > 50 * 1024 * 1024:  # 50MB max
            raise ValueError("MAX_UPLOAD_SIZE cannot exceed 50MB for security reasons.")

        # Validate CORS origins (prevent localhost in production)
        import os
        if os.getenv("ENVIRONMENT", "").lower() == "production":
            invalid_origins = [origin for origin in cls.CORS_ORIGINS if "localhost" in origin or "127.0.0.1" in origin]
            if invalid_origins:
                raise ValueError(f"Production environment cannot allow localhost origins: {invalid_origins}")


settings = Settings()

