ACTIVATION_ERROR_RESPONSES = {
    403: {
        "description": "Account activation is incomplete, the account is inactive, or access is forbidden",
        "content": {
            "application/json": {
                "examples": {
                    "verify_email": {"value": {"detail": "Email verification required"}},
                    "setup_mfa": {"value": {"detail": "MFA setup required"}},
                    "inactive_account": {"value": {"detail": "Account is inactive"}},
                }
            }
        },
    }
}
