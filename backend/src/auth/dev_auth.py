import os

def password_only_dev_enabled():
    return (
        os.getenv("APP_ENV","production").lower()=="development"
        and os.getenv("DEV_PASSWORD_ONLY","false").lower()=="true"
    )
def is_dev_password_only_admin(user):
    return bool(
        password_only_dev_enabled()
        and user
        and user.role
        and user.role.role_name == "ADMIN"
    )

def is_pending_dev_workspace_admin(user):
    return bool(
        is_dev_password_only_admin(user)
        and not user.is_active
        and not user.tenant.is_active
    )