import time
import hmac
from collections import defaultdict
from typing import Callable
from fastapi import Request, Response, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import secrets
from config import settings

# --- API Key Encryption ---
def encrypt_api_key(api_key: str, master_key: str) -> str:
    if not api_key: return ""
    aesgcm = AESGCM(bytes.fromhex(master_key))
    nonce = secrets.token_bytes(12)
    ct = aesgcm.encrypt(nonce, api_key.encode('utf-8'), None)
    return nonce.hex() + ct.hex()

def decrypt_api_key(encrypted_hex: str, master_key: str) -> str:
    if not encrypted_hex: return ""
    try:
        aesgcm = AESGCM(bytes.fromhex(master_key))
        data = bytes.fromhex(encrypted_hex)
        nonce, ct = data[:12], data[12:]
        return aesgcm.decrypt(nonce, ct, None).decode('utf-8')
    except Exception:
        return ""

# --- Constant-Time Comparison ---
def secure_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode('utf-8'), b.encode('utf-8'))

# --- Security Headers & Protocol Verification ---
class SecurityHeadersASGIMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            from fastapi import Request, Response, status
            request = Request(scope)
            
            # 1. Reject non-HTTPS
            proto = request.headers.get("x-forwarded-proto", "http")
            if proto != "https" and request.url.hostname not in ("127.0.0.1", "localhost", "0.0.0.0"):
                response = Response("HTTPS Required", status_code=status.HTTP_403_FORBIDDEN)
                return await response(scope, receive, send)

            async def custom_send(message):
                if message["type"] == "http.response.start":
                    headers = message.setdefault("headers", [])
                    headers.extend([
                        (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
                        (b"content-security-policy", b"default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"x-xss-protection", b"1; mode=block"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"permissions-policy", b"geolocation=(), microphone=(), camera=()")
                    ])
                await send(message)
            return await self.app(scope, receive, custom_send)
        else:
            return await self.app(scope, receive, send)

# --- In-Memory Rate Limiting & Admin Brute Force Protection ---
class RateLimiter:
    def __init__(self):
        self.requests = defaultdict(list)
        self.admin_failures = defaultdict(list) # IP -> timestamp of failure
        self.admin_bans = {} # IP -> ban_expiration timestamp
        
    def check_rate_limit(self, ip: str, path: str):
        now = time.time()
        
        # Admin Ban Check (1 hour ban after 5 failures in 10 mins)
        if ip in self.admin_bans and now < self.admin_bans[ip]:
            from fastapi import HTTPException
            raise HTTPException(status_code=429, detail="Too Many Requests")
            
        # Global limits per IP: 60 per minute
        self._cleanup(ip, now, 60)
        global_reqs = len(self.requests[ip])
        if global_reqs >= 60:
            from fastapi import HTTPException, status
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS)
        
        # Endpoint specific limits
        endpoint_reqs = sum(1 for p, t in self.requests[ip] if path in p)
        if path.startswith("/admin"):
            if endpoint_reqs >= 20: # Admin rate limit 20/min
                from fastapi import HTTPException, status
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS)
        elif path.startswith("/sse") or path.startswith("/message"):
            if endpoint_reqs >= 30: # Data endpoints 30/min
                from fastapi import HTTPException, status
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS)
        
        # Record request
        self.requests[ip].append((path, now))

    def record_admin_failure(self, ip: str):
        now = time.time()
        self.admin_failures[ip] = [t for t in self.admin_failures[ip] if now - t < 600]
        self.admin_failures[ip].append(now)
        if len(self.admin_failures[ip]) >= 5:
            self.admin_bans[ip] = now + 3600 # 1 hour ban

    def _cleanup(self, ip: str, now: float, window: int):
        self.requests[ip] = [(p, t) for p, t in self.requests[ip] if now - t < window]

rate_limiter = RateLimiter()

class RateLimitASGIMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            from fastapi import Request
            from fastapi.responses import JSONResponse
            from fastapi import HTTPException
            request = Request(scope)
            client_ip = request.client.host if request.client else "unknown"
            if "x-forwarded-for" in request.headers:
                client_ip = request.headers["x-forwarded-for"].split(',')[0].strip()
            
            try:
                rate_limiter.check_rate_limit(client_ip, request.url.path)
            except HTTPException as e:
                response = JSONResponse({"detail": e.detail}, status_code=e.status_code)
                return await response(scope, receive, send)
                
        return await self.app(scope, receive, send)

# --- MCP Authentication Dependency ---
async def verify_mcp_token(request: Request):
    token = request.query_params.get("token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")
        token = auth_header.split(" ")[1]
    
    if not secure_compare(token, settings.MCP_AUTH_TOKEN):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")
    return token
