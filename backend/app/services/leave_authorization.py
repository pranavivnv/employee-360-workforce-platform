from app.api.dependencies import AuthenticatedPrincipal, SUPPORTED_ROLE_NAMES


class LeaveAccessDenied(Exception):
    pass


def employee_scope(principal: AuthenticatedPrincipal) -> tuple[str, int | None]:
    roles = principal.role_names
    if roles.intersection({"CEO", "HR"}):
        return "all", None
    if "EMPLOYEE" in roles:
        if principal.employee_id is None:
            raise LeaveAccessDenied
        return "self", principal.employee_id
    if "MANAGER" in roles:
        if principal.employee_id is None:
            raise LeaveAccessDenied
        return "reports", principal.employee_id
    raise LeaveAccessDenied


def require_admin(principal: AuthenticatedPrincipal) -> None:
    if not principal.role_names.intersection({"CEO", "HR"}):
        raise LeaveAccessDenied


def require_active_type_reader(principal: AuthenticatedPrincipal) -> tuple[str, int | None]:
    if not principal.role_names.intersection(SUPPORTED_ROLE_NAMES):
        raise LeaveAccessDenied
    return employee_scope(principal)
