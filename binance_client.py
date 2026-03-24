import logging
from typing import Optional
from binance.client import Client
from config import settings
from security import decrypt_api_key
import sys

logger = logging.getLogger(__name__)


def _resolve_key(key_value: str) -> str:
    """Try AES-256-GCM decryption first, fall back to plain-text key."""
    if not key_value:
        return ""
    # Try decryption (works if key was encrypted via admin panel)
    decrypted = decrypt_api_key(key_value, settings.MASTER_ENCRYPTION_KEY)
    if decrypted:
        logger.info("API key loaded (encrypted)")
        return decrypted
    # Fall back to plain-text (direct env var)
    logger.info("API key loaded (plain-text)")
    return key_value

class BinanceManager:
    _spot_client: Optional[Client] = None
    _futures_client: Optional[Client] = None

    @classmethod
    def get_spot_client(cls) -> Optional[Client]:
        if cls._spot_client:
            return cls._spot_client
            
        if not settings.BINANCE_SPOT_API_KEY or not settings.BINANCE_SPOT_API_SECRET:
            return None
            
        try:
            api_key = _resolve_key(settings.BINANCE_SPOT_API_KEY)
            api_secret = _resolve_key(settings.BINANCE_SPOT_API_SECRET)
            
            if not api_key or not api_secret:
                logger.warning("Spot API key/secret resolved to empty")
                return None
                
            cls._spot_client = Client(api_key, api_secret, testnet=settings.BINANCE_TESTNET)
            logger.info("Spot client initialized successfully")
            return cls._spot_client
        except Exception as e:
            logger.error(f"Failed to init Spot Client: {e}")
            return None

    @classmethod
    def get_futures_client(cls) -> Optional[Client]:
        if cls._futures_client:
            return cls._futures_client
            
        if not settings.BINANCE_FUTURES_API_KEY or not settings.BINANCE_FUTURES_API_SECRET:
            return None
            
        try:
            api_key = _resolve_key(settings.BINANCE_FUTURES_API_KEY)
            api_secret = _resolve_key(settings.BINANCE_FUTURES_API_SECRET)
            
            if not api_key or not api_secret:
                logger.warning("Futures API key/secret resolved to empty")
                return None
                
            cls._futures_client = Client(api_key, api_secret, testnet=settings.BINANCE_TESTNET)
            logger.info("Futures client initialized successfully")
            return cls._futures_client
        except Exception as e:
            logger.error(f"Failed to init Futures Client: {e}")
            return None

    @classmethod
    def verify_permissions(cls):
        # Spot check
        spot = cls.get_spot_client()
        if spot:
            try:
                permissions = spot.get_account_api_permissions()
                if permissions.get('enableWithdrawals', False):
                    logger.critical("[SECURITY] WITHDRAWAL PERMISSION DETECTED ON SPOT KEY! HALTING!")
                    sys.exit(1)
            except Exception as e:
                logger.error(f"Error checking spot permissions: {e}")

        # Futures check
        futures = cls.get_futures_client()
        if futures:
            try:
                permissions = futures.get_account_api_permissions()
                if permissions.get('enableWithdrawals', False):
                    logger.critical("[SECURITY] WITHDRAWAL PERMISSION DETECTED ON FUTURES KEY! HALTING!")
                    sys.exit(1)
            except Exception as e:
                logger.error(f"Error checking futures permissions: {e}")

    @classmethod
    def reset_clients(cls):
        """Called when keys are updated via admin interface"""
        cls._spot_client = None
        cls._futures_client = None
        cls.verify_permissions()
