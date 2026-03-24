from fastapi import APIRouter, Request, Form, Depends, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from security import rate_limiter, secure_compare, encrypt_api_key
from config import settings
from binance_client import BinanceManager
import httpx
import secrets

router = APIRouter()
templates = Jinja2Templates(directory="templates")

def get_session(request: Request) -> bool:
    return bool(request.session.get("auth"))

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    csrf_token = secrets.token_hex(16)
    request.session["csrf_token"] = csrf_token
    return templates.TemplateResponse("login.html", {"request": request, "csrf_token": csrf_token})

@router.post("/login")
async def login_submit(request: Request, password: str = Form(...), csrf_token: str = Form(...)):
    if csrf_token != request.session.get("csrf_token"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token mismatch")
        
    client_ip = request.client.host if request.client else "unknown"
    if "x-forwarded-for" in request.headers:
        client_ip = request.headers["x-forwarded-for"].split(',')[0].strip()
        
    if not secure_compare(password, settings.MCP_ADMIN_PASSWORD):
        import asyncio
        await asyncio.sleep(2) # Delay brute force
        rate_limiter.record_admin_failure(client_ip)
        return templates.TemplateResponse("login.html", {
            "request": request, 
            "error": "Invalid password",
            "csrf_token": request.session.get("csrf_token")
        })
        
    request.session["auth"] = True
    return RedirectResponse(url="/admin", status_code=status.HTTP_302_FOUND)

@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/admin/login", status_code=status.HTTP_302_FOUND)

@router.get("/", response_class=HTMLResponse)
async def admin_dashboard(request: Request, auth: bool = Depends(get_session)):
    if not auth:
        return RedirectResponse(url="/admin/login", status_code=302)
        
    csrf_token = secrets.token_hex(16)
    request.session["csrf_token"] = csrf_token
    
    # Use cached public IP from background refresh task
    from main import public_ip_cache
    public_ip = public_ip_cache["ip"]
    ip_providers = public_ip_cache.get("providers", {})
    
    # Masked keys
    def mask(k): return f"****{k[-4:]}" if k else ""
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "csrf_token": csrf_token,
        "settings": settings,
        "public_ip": public_ip,
        "ip_providers": ip_providers,
        "spot_key_masked": mask(settings.BINANCE_SPOT_API_KEY),
        "spot_secret_masked": mask(settings.BINANCE_SPOT_API_SECRET),
        "futures_key_masked": mask(settings.BINANCE_FUTURES_API_KEY),
        "futures_secret_masked": mask(settings.BINANCE_FUTURES_API_SECRET),
        "token_masked": mask(settings.MCP_AUTH_TOKEN)
    })

@router.post("/update_binance")
async def update_binance(
    request: Request,
    spot_key: str = Form(""),
    spot_secret: str = Form(""),
    futures_key: str = Form(""),
    futures_secret: str = Form(""),
    test_only: bool = Form(False),
    csrf_token: str = Form(...),
    auth: bool = Depends(get_session)
):
    if not auth:
        return RedirectResponse(url="/admin/login", status_code=302)
        
    if csrf_token != request.session.get("csrf_token"):
        raise HTTPException(status_code=403, detail="CSRF mismatch")
        
    if test_only:
        from binance.client import Client
        try:
            if spot_key:
                c = Client(spot_key, spot_secret, testnet=settings.BINANCE_TESTNET)
                c.get_account()
            if futures_key:
                c = Client(futures_key, futures_secret, testnet=settings.BINANCE_TESTNET)
                c.futures_account()
            return {"status": "success", "message": "Test Connection OK"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    # Encrypt and Save via Heroku API
    enc_spot_k = encrypt_api_key(spot_key, settings.MASTER_ENCRYPTION_KEY) if spot_key else settings.BINANCE_SPOT_API_KEY
    enc_spot_s = encrypt_api_key(spot_secret, settings.MASTER_ENCRYPTION_KEY) if spot_secret else settings.BINANCE_SPOT_API_SECRET
    enc_fut_k = encrypt_api_key(futures_key, settings.MASTER_ENCRYPTION_KEY) if futures_key else settings.BINANCE_FUTURES_API_KEY
    enc_fut_s = encrypt_api_key(futures_secret, settings.MASTER_ENCRYPTION_KEY) if futures_secret else settings.BINANCE_FUTURES_API_SECRET

    if settings.HEROKU_API_KEY and settings.HEROKU_APP_NAME:
        url = f"https://api.heroku.com/apps/{settings.HEROKU_APP_NAME}/config-vars"
        headers = {
            "Accept": "application/vnd.heroku+json; version=3",
            "Authorization": f"Bearer {settings.HEROKU_API_KEY}",
            "Content-Type": "application/json"
        }
        data = {
            "BINANCE_SPOT_API_KEY": enc_spot_k,
            "BINANCE_SPOT_API_SECRET": enc_spot_s,
            "BINANCE_FUTURES_API_KEY": enc_fut_k,
            "BINANCE_FUTURES_API_SECRET": enc_fut_s
        }
        async with httpx.AsyncClient() as client:
            resp = await client.patch(url, headers=headers, json=data)
            if resp.status_code not in (200, 201):
                return {"status": "error", "message": f"Heroku API Error: {resp.text}"}
    
    # Update current memory settings (will be fully updated on restart usually)
    settings.BINANCE_SPOT_API_KEY = enc_spot_k
    settings.BINANCE_SPOT_API_SECRET = enc_spot_s
    settings.BINANCE_FUTURES_API_KEY = enc_fut_k
    settings.BINANCE_FUTURES_API_SECRET = enc_fut_s
    
    BinanceManager.reset_clients()
    
    return RedirectResponse(url="/admin", status_code=302)
