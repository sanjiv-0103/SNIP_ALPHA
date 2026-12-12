from auth.session_manager import LOGIN_TTL
from config.settings import OAUTH_TRANSACTION_TTL

TRANSACTION_PATH="/auth/oidc/callback"
LOGIN_PATH="/auth/oidc"

def set_transaction_cookie(response,state,binder):
    response.set_cookie(
        key=f"oidc_{state}",
        value=binder,
        max_age=OAUTH_TRANSACTION_TTL,
        httponly=True,
        secure=True,
        samesite="lax",
        path=TRANSACTION_PATH
    )
    return response

def get_transaction_binder(request,state):
    return request.cookies.get(f"oidc_{state}")

def clear_transaction_cookie(response,state):
    response.delete_cookie(
        key=f"oidc_{state}",
        path=TRANSACTION_PATH,
        secure=True,
        httponly=True,
        samesite="lax"
    )
    return response

def set_login_cookies(response,ticket,binder):
    cookies={
        "oidc_ticket":ticket,
        "oidc_binder":binder
    }
    for key,value in cookies.items():
        response.set_cookie(
            key=key,
            value=value,
            max_age=LOGIN_TTL,
            httponly=True,
            secure=True,
            samesite="lax",
            path=LOGIN_PATH
        )
    return response

def get_login_cookies(request):
    return (
        request.cookies.get("oidc_ticket"),
        request.cookies.get("oidc_binder")
    )

def clear_login_cookies(response):
    for key in ("oidc_ticket","oidc_binder"):
        response.delete_cookie(
            key=key,
            path=LOGIN_PATH,
            secure=True,
            httponly=True,
            samesite="lax"
        )
    return response