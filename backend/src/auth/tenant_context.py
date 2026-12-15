from sqlalchemy import event,text
from sqlalchemy.orm import Session

def _apply_context(connection,context):
    connection.execute(text(
        "SELECT set_config('app.tenant_id', :tenant_id,true), "
        "set_config('app.user_id', :user_id,true), "
        "set_config('app.role', :role,true), "
        "set_config('app.public_redirect', :public_redirect,true)"
    ),context)

@event.listens_for(Session,"after_begin")
def _set_transaction_context(session,transaction,connection):
    context=session.info.get("app_rls_context")
    if context and connection.dialect.name=="postgresql":
        _apply_context(connection,context)

def set_tenant_context(db,user):
    context={
        "tenant_id":str(user.tenant_id),
        "user_id":str(user.user_id),
        "role":user.role.role_name,
        "public_redirect":"false"
    }
    db.info["app_rls_context"]=context
    if db.in_transaction() and db.get_bind().dialect.name=="postgresql":
        _apply_context(db.connection(),context)

def set_public_redirect_context(db):
    context={
        "tenant_id":"",
        "user_id":"",
        "role":"",
        "public_redirect":"true"
    }
    db.info["app_rls_context"]=context
    if db.in_transaction() and db.get_bind().dialect.name=="postgresql":
        _apply_context(db.connection(),context)