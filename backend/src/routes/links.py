from fastapi import APIRouter,Depends,Query,Request
from sqlalchemy.orm import Session
from auth.database import AuthSession,get_db
from auth.dependencies import get_current_session
from schemas.links import (
    LinkAnalyticsResponse,LinkCreateRequest,LinkQrResponse,LinkResponse,LinkShareRequest,
    LinkShareResponse,LinkUpdateRequest
)
from services.link_service import (
    create_link,create_link_share,delete_link_share,link_analytics,link_qr,link_shares,
    list_links,read_link,resolve_short_link,set_link_trashed,update_link
)
from fastapi.responses import RedirectResponse
router=APIRouter(prefix="/links",tags=["Links"])
redirect_router=APIRouter(prefix="/r",tags=["Short link redirects"])
root_redirect_router=APIRouter(tags=["Short link redirects"])

@router.get("",response_model=list[LinkResponse])
def get_links(
    include_trashed:bool=False,
    search:str|None=Query(default=None,max_length=100),
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return list_links(session,db,include_trashed,search)

@router.post("",response_model=LinkResponse,status_code=201)
def post_link(
    data:LinkCreateRequest,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return create_link(data,session,db)

@router.get("/{link_id}",response_model=LinkResponse)
def get_link_details(
    link_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return read_link(link_id,session,db)

@router.patch("/{link_id}",response_model=LinkResponse)
def patch_link(
    link_id:int,
    data:LinkUpdateRequest,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return update_link(link_id,data,session,db)

@router.delete("/{link_id}",response_model=LinkResponse)
def delete_link(
    link_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return set_link_trashed(link_id,True,session,db)

@router.post("/{link_id}/restore",response_model=LinkResponse)
def restore_link(
    link_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return set_link_trashed(link_id,False,session,db)

@router.get("/{link_id}/analytics",response_model=LinkAnalyticsResponse)
def get_link_analytics(
    link_id:int,
    days:int=Query(default=7,ge=1,le=90),
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return link_analytics(link_id,days,session,db)

@router.get("/{link_id}/qr",response_model=LinkQrResponse)
def get_link_qr(
    link_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return link_qr(link_id,session,db)

@router.get("/{link_id}/shares",response_model=list[LinkShareResponse])
def get_link_shares(
    link_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return link_shares(link_id,session,db)

@router.post("/{link_id}/shares",response_model=LinkShareResponse,status_code=201)
def post_link_share(
    link_id:int,
    data:LinkShareRequest,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return create_link_share(link_id,data,session,db)

@router.delete("/{link_id}/shares/{share_id}")
def delete_share(
    link_id:int,
    share_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return delete_link_share(link_id,share_id,session,db)

def _redirect(slug,request,db):
    client_ip=request.client.host if request.client else None
    user_agent=request.headers.get("user-agent")
    destination=resolve_short_link(
        slug,db,client_ip=client_ip,user_agent=user_agent
    )
    return RedirectResponse(destination,status_code=302,headers={"Cache-Control":"no-store"})

@redirect_router.get("/{slug}",include_in_schema=False)
def redirect_short_link(slug:str,request:Request,db:Session=Depends(get_db)):
    return _redirect(slug,request,db)

@root_redirect_router.get("/{slug}",include_in_schema=False)
def redirect_root_slug(slug:str,request:Request,db:Session=Depends(get_db)):
    return _redirect(slug,request,db)