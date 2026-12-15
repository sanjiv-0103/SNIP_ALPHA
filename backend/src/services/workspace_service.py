from fastapi import HTTPException
from sqlalchemy import func,select
from auth.database import ShortLink,Tenant,User
from services.audit_service import create_audit

def workspace_details(session,db):
    tenant=db.get(Tenant,session.user.tenant_id)
    if not tenant:
        raise HTTPException(404,"Workspace not found")
    member_count=db.scalar(select(func.count(User.user_id)).where(
        User.tenant_id==tenant.tenant_id
    )) or 0
    active_member_count=db.scalar(select(func.count(User.user_id)).where(
        User.tenant_id==tenant.tenant_id,
        User.is_active.is_(True)
    )) or 0
    link_count=db.scalar(select(func.count(ShortLink.link_id)).where(
        ShortLink.tenant_id==tenant.tenant_id,
        ShortLink.is_active.is_(True),
        ShortLink.deleted_at.is_(None)
    )) or 0
    return {
        "tenant_id":tenant.tenant_id,
        "tenant_name":tenant.tenant_name,
        "email_domain":tenant.email_domain,
        "is_active":tenant.is_active,
        "created_at":tenant.created_at,
        "member_count":member_count,
        "active_member_count":active_member_count,
        "link_count":link_count,
        "current_user_role":session.user.role.role_name
    }

def rename_workspace(data,session,db):
    tenant=db.scalar(select(Tenant).where(
        Tenant.tenant_id==session.user.tenant_id
    ).with_for_update())
    if not tenant:
        raise HTTPException(404,"Workspace not found")
    name=data.tenant_name.strip()
    if len(name)<2:
        raise HTTPException(422,"Workspace name must contain at least two characters")
    if tenant.tenant_name==name:
        return workspace_details(session,db)
    previous_name=tenant.tenant_name
    tenant.tenant_name=name
    create_audit(
        db,session.user.tenant_id,session.user.user_id,
        "WORKSPACE_RENAMED",
        reason=f"{previous_name} -> {name}"
    )
    db.commit()
    db.refresh(tenant)
    return workspace_details(session,db)