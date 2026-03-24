import logging
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from starlette.routing import Mount

from config import settings
import security
from binance_client import BinanceManager

# Setup Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Check permissions on startup
BinanceManager.verify_permissions()

import mcp_server 
import mcp_trading
import admin_routes

# ====== Global Public IP Cache ======
public_ip_cache = {"ip": "Fetching...", "providers": {}, "last_updated": None}

IP_PROVIDERS = [
    ("api.ipify.org", "https://api.ipify.org"),
    ("ipinfo.io", "https://ipinfo.io/ip"),
    ("icanhazip.com", "https://icanhazip.com"),
    ("checkip.amazonaws.com", "https://checkip.amazonaws.com"),
]

async def refresh_public_ip():
    """Background task: query multiple IP providers every 60 seconds to find real web dyno IP."""
    import httpx
    import time
    from collections import Counter
    
    while True:
        results = {}
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                for name, url in IP_PROVIDERS:
                    try:
                        resp = await client.get(url)
                        ip = resp.text.strip()
                        # Validate it looks like an IP
                        if ip and len(ip) < 50 and ip[0].isdigit():
                            results[name] = ip
                    except Exception as e:
                        results[name] = f"error: {e}"
        except Exception as e:
            logging.warning(f"Failed to create HTTP client for IP check: {e}")
        
        # Determine consensus IP (most common valid IP)
        valid_ips = [ip for ip in results.values() if not ip.startswith("error")]
        if valid_ips:
            ip_counts = Counter(valid_ips)
            consensus_ip = ip_counts.most_common(1)[0][0]
            
            if consensus_ip != public_ip_cache["ip"]:
                logging.info(f"Public IP changed: {public_ip_cache['ip']} -> {consensus_ip}")
            
            public_ip_cache["ip"] = consensus_ip
            public_ip_cache["providers"] = results
            public_ip_cache["last_updated"] = time.time()
            logging.info(f"IP check results: {results} | Consensus: {consensus_ip}")
        else:
            logging.warning(f"All IP providers failed: {results}")
            public_ip_cache["providers"] = results
        
        await asyncio.sleep(60)

# ====== MCP Streamable HTTP Setup ======
# Create the app first (this initializes session_manager internally)
mcp_http_app = mcp_server.mcp.streamable_http_app()

@asynccontextmanager
async def lifespan(app):
    """Manage MCP session manager lifecycle + background IP refresh"""
    async with mcp_server.mcp.session_manager.run():
        ip_task = asyncio.create_task(refresh_public_ip())
        logging.info("MCP Streamable HTTP session manager started")
        yield
        ip_task.cancel()
        logging.info("MCP session manager stopped")

app = FastAPI(
    title="Binance MCP Server", 
    description="Secure Spot/Futures Server",
    lifespan=lifespan
)

# ====== Middlewares ======
app.add_middleware(SessionMiddleware, secret_key=settings.ADMIN_SESSION_SECRET, max_age=1800, https_only=not settings.BINANCE_TESTNET, same_site="strict")
app.add_middleware(security.SecurityHeadersASGIMiddleware)
app.add_middleware(security.RateLimitASGIMiddleware)

class MCPAuthASGIMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path = scope.get("path", "")
        # Protect MCP endpoint (Streamable HTTP)
        if path.startswith("/mcp") and not path.startswith("/admin"):
            if scope["method"] != "OPTIONS":
                from fastapi import Request
                from fastapi.responses import JSONResponse
                from fastapi import HTTPException
                
                request = Request(scope, receive)
                try:
                    await security.verify_mcp_token(request)
                except HTTPException as e:
                    response = JSONResponse(status_code=e.status_code, content={"detail": e.detail})
                    return await response(scope, receive, send)
        
        return await self.app(scope, receive, send)

app.add_middleware(MCPAuthASGIMiddleware)

# ====== Routes ======
app.include_router(admin_routes.router, prefix="/admin")

# Mount MCP Streamable HTTP transport
app.routes.append(Mount('/mcp', app=mcp_http_app))

templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
async def root_dashboard(request: Request):
    """Terminal aesthetic open dashboard"""
    return templates.TemplateResponse("index.html", {
        "request": request,
        "settings": settings,
        "is_spot_connected": BinanceManager.get_spot_client() is not None,
        "is_futures_connected": BinanceManager.get_futures_client() is not None
    })

@app.get("/health")
async def health_check():
    return {
        "status": "online",
        "spot_connected": BinanceManager.get_spot_client() is not None,
        "futures_connected": BinanceManager.get_futures_client() is not None,
        "public_ip": public_ip_cache["ip"],
        "ip_providers": public_ip_cache.get("providers", {})
    }

@app.get("/api/dashboard")
async def api_dashboard():
    spot = BinanceManager.get_spot_client()
    futures = BinanceManager.get_futures_client()
    
    markets = [
        {"symbol": "BTCUSDT", "spot": None, "futures": None},
        {"symbol": "ETHUSDT", "spot": None, "futures": None},
        {"symbol": "BNBUSDT", "spot": None, "futures": None}
    ]
    
    for m in markets:
        if spot:
            try: m["spot"] = spot.get_symbol_ticker(symbol=m["symbol"])["price"]
            except: pass
        if futures:
            try: m["futures"] = futures.futures_mark_price(symbol=m["symbol"])["markPrice"]
            except: pass
            
    return {
        "markets": markets,
        "spot_ok": spot is not None,
        "futures_ok": futures is not None
    }
