from auth.database import AuditLog

def create_audit(db,tenant_id,actor_user_id,action,target_user_id=None,reason=None,ip_address=None):
    db.add(AuditLog(
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action=action,
        target_user_id=target_user_id,
        reason=reason,
        ip_address=ip_address
    ))