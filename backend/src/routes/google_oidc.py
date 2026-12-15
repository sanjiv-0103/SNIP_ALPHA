from fastapi import APIRouter,Request,HTTPException,Depends
from fastapi.responses import HTMLResponse,RedirectResponse,JSONResponse
from sqlalchemy.orm import Session
from auth.database import get_db
from auth.openapi_responses import ACTIVATION_ERROR_RESPONSES
from schemas.google_auth import GoogleLoginRequest
from auth.oidc_cookies import (
    set_transaction_cookie,
    get_transaction_binder,
    clear_transaction_cookie,
    set_login_cookies,
    get_login_cookies,
    clear_login_cookies
)
from services.oidc_service import (
    validate_state,
    start_oidc_login,
    process_oidc_callback,
    complete_oidc_login,
    cancel_oidc_login,
    revoke_oidc_login
)

router=APIRouter(prefix="/auth/oidc",tags=["Manual Google OIDC"])

def json_response(data,status=200):
    return JSONResponse(
        data,status_code=status,
        headers={"Cache-Control":"no-store"}
    )

def error_response(exc):
    return json_response({"detail":exc.detail},exc.status_code)

@router.get("",response_class=HTMLResponse)
def home():
    return """
    <html>
        <head><title>SNIP_ALPHA Manual OIDC</title></head>
        <body>
            <h1>SNIP_ALPHA</h1>
            <h2>Manual Google OIDC Authentication</h2>
            <a href="/auth/oidc/login">Sign in with Google</a>
        </body>
    </html>
    """

@router.get("/login")
async def login():
    url,state,binder=await start_oidc_login()
    response=RedirectResponse(
        url,status_code=302,
        headers={"Cache-Control":"no-store"}
    )
    return set_transaction_cookie(response,state,binder)

@router.get("/callback",responses=ACTIVATION_ERROR_RESPONSES)
async def callback(request:Request,db:Session=Depends(get_db)):
    state=request.query_params.get("state")
    try:
        validate_state(state)
    except HTTPException as exc:
        return error_response(exc)

    binder=get_transaction_binder(request,state)
    code=request.query_params.get("code")
    error=request.query_params.get("error")

    try:
        result,ticket,login_binder=await process_oidc_callback(
            state,binder,code,error,db
        )
        response=json_response(result)
        set_login_cookies(response,ticket,login_binder)
    except HTTPException as exc:
        response=error_response(exc)

    return clear_transaction_cookie(response,state)

@router.post("/complete",responses=ACTIVATION_ERROR_RESPONSES)
def complete(data:GoogleLoginRequest,request:Request,db:Session=Depends(get_db)):
    ticket,binder=get_login_cookies(request)
    ip=request.client.host if request.client else None

    try:
        tokens=complete_oidc_login(ticket,binder,data.mfa_code,db,ip)
        response=json_response(tokens)
    except HTTPException as exc:
        response=error_response(exc)

    return clear_login_cookies(response)

@router.post("/cancel")
def cancel(data:GoogleLoginRequest,request:Request):
    ticket,binder=get_login_cookies(request)
    result=cancel_oidc_login(ticket,binder)
    return clear_login_cookies(json_response(result))

@router.post("/revoke")
async def revoke(data:GoogleLoginRequest,request:Request):
    ticket,binder=get_login_cookies(request)
    try:
        result=await revoke_oidc_login(ticket,binder)
        status=200 if result["provider_revoked"] else 502
        response=json_response(result,status)
    except HTTPException as exc:
        response=error_response(exc)
        
    return clear_login_cookies(response)