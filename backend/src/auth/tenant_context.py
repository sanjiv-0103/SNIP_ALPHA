from sqlalchemy import event,text
from sqlalchemy.orm import Session

def _apply_context(connection,context):
    connection.execute(text(
        "SELECT set_config('app.tenant_id', :tenant_id,true), "
        "set_config('app.user_id', :user_id,true), "
        "set_config('app.role', :role,true), "
        "set_config('app.public_redirect', :public_redirect,true), "
        "set_config('app.expired_link_cleanup', :expired_link_cleanup,true), "
        "set_config('app.expired_link_cleanup_before', :expired_link_cleanup_before,true)"
    ),context)

@event.listens_for(Session,"after_begin")
def _set_transaction_context(session,transaction,connection):
    _=transaction
    context=session.info.get("app_rls_context")
    if context and connection.dialect.name=="postgresql":
        _apply_context(connection,context)

def set_tenant_context(db,user):
    context={
        "tenant_id":str(user.tenant_id),
        "user_id":str(user.user_id),
        "role":user.role.role_name,
        "public_redirect":"false",
        "expired_link_cleanup":"false",
        "expired_link_cleanup_before":""
    }
    db.info["app_rls_context"]=context
    if db.in_transaction() and db.get_bind().dialect.name=="postgresql":
        _apply_context(db.connection(),context)

def set_report_worker_context(db,tenant_id,user_id):
    context={
        "tenant_id":str(tenant_id),
        "user_id":str(user_id),
        "role":"ADMIN",
        "public_redirect":"false",
        "expired_link_cleanup":"false",
        "expired_link_cleanup_before":""
    }
    db.info["app_rls_context"]=context
    if db.in_transaction() and db.get_bind().dialect.name=="postgresql":
        _apply_context(db.connection(),context)

def set_share_worker_context(db,tenant_id,user_id):
    context={
        "tenant_id":str(tenant_id),
        "user_id":str(user_id),
        "role":"MEMBER",
        "public_redirect":"false",
        "expired_link_cleanup":"false",
        "expired_link_cleanup_before":""
    }
    db.info["app_rls_context"]=context
    if db.in_transaction() and db.get_bind().dialect.name=="postgresql":
        _apply_context(db.connection(),context)

def set_email_worker_context(db,tenant_id,user_id):
    context={
        "tenant_id":str(tenant_id),
        "user_id":str(user_id),
        "role":"EMAIL_WORKER",
        "public_redirect":"false",
        "expired_link_cleanup":"false",
        "expired_link_cleanup_before":""
    }
    db.info["app_rls_context"]=context
    if db.in_transaction() and db.get_bind().dialect.name=="postgresql":
        _apply_context(db.connection(),context)

def set_public_redirect_context(db):
    context={
        "tenant_id":"",
        "user_id":"",
        "role":"",
        "public_redirect":"true",
        "expired_link_cleanup":"false",
        "expired_link_cleanup_before":""
    }
    db.info["app_rls_context"]=context
    if db.in_transaction() and db.get_bind().dialect.name=="postgresql":
        _apply_context(db.connection(),context)

def set_expired_link_cleanup_context(db,cutoff):
    context={
        "tenant_id":"",
        "user_id":"",
        "role":"",
        "public_redirect":"true",
        "expired_link_cleanup":"true",
        "expired_link_cleanup_before":cutoff.isoformat()
    }
    db.info["app_rls_context"]=context
    if db.in_transaction() and db.get_bind().dialect.name=="postgresql":
        _apply_context(db.connection(),context)