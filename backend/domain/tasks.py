from core.errors import DomainError
from domain.planning import plan


def run(conn,kind,payload):
    if kind=="fit_binding_width":
        return plan(conn,payload["order_id"])
    raise DomainError(400,"Unknown worker calculation")
