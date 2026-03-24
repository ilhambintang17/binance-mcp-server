import os
from typing import Optional
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Heroku Environment
    PORT: int = 8000
    HEROKU_API_KEY: Optional[str] = None
    HEROKU_APP_NAME: Optional[str] = None

    # Server Security
    MCP_AUTH_TOKEN: str = "dev_token_please_change" 
    MCP_ADMIN_PASSWORD: str = "admin123"
    ALLOWED_ORIGIN: str = "https://claude.ai"
    MASTER_ENCRYPTION_KEY: str = "00" * 32 # Must be 64-character hex string in production
    ADMIN_SESSION_SECRET: str = "dev_session_secret"
    
    # Binance Keys (from env, usually encrypted)
    BINANCE_SPOT_API_KEY: Optional[str] = None
    BINANCE_SPOT_API_SECRET: Optional[str] = None
    BINANCE_FUTURES_API_KEY: Optional[str] = None
    BINANCE_FUTURES_API_SECRET: Optional[str] = None
    
    # Safety Limits
    BINANCE_TESTNET: bool = True
    MAX_SPOT_ORDER_USDT: float = 500.0
    MAX_FUTURES_ORDER_USDT: float = 1000.0
    MAX_LEVERAGE_ALLOWED: int = 20
    DAILY_LOSS_LIMIT_USDT: float = 200.0

    class Config:
        env_file = ".env"

settings = Settings()
