"""
Servidor MCP para Odoo.

Traduce las peticiones de una IA (Claude, Gemini...) en llamadas XML-RPC a Odoo,
de forma que se pueda gestionar proyectos, tareas, CRM o contactos en lenguaje natural.

Toda la configuración se lee de variables de entorno (ver .env.example).
"""
import hmac
import json
import os
import sys
import xmlrpc.client
from functools import lru_cache

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


def _env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and not value:
        sys.exit(f"Falta la variable de entorno obligatoria: {name} (revisa .env.example)")
    return value


# ─── Configuración ───────────────────────────────────────────────────────────
ODOO_URL = _env("ODOO_URL", required=True)
ODOO_DB = _env("ODOO_DB", required=True)
ODOO_USER = _env("ODOO_USER", required=True)
ODOO_API_KEY = _env("ODOO_API_KEY", required=True)
ALLOW_DELETE = _env("ODOO_ALLOW_DELETE", "false").lower() == "true"

TRANSPORT = _env("MCP_TRANSPORT", "stdio")  # stdio | sse
HOST = _env("MCP_HOST", "127.0.0.1")
PORT = int(_env("MCP_PORT", "8001"))
AUTH_TOKEN = _env("MCP_AUTH_TOKEN", "")  # opcional, protege el modo SSE
ALLOWED_HOSTS = [h.strip() for h in _env("MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]

# Campos devueltos por modelo (evita respuestas enormes)
FIELD_MAP = {
    "project.project": ["id", "name", "user_id"],
    "project.task": ["id", "name", "project_id", "stage_id", "description"],
    "crm.lead": ["id", "name", "partner_id", "expected_revenue", "stage_id", "description"],
    "sale.order": ["id", "name", "partner_id", "amount_total", "state"],
    "res.partner": ["id", "name", "email", "phone"],
}

# Mantiene activa la protección contra DNS rebinding y solo permite los hosts indicados
security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"] + ALLOWED_HOSTS,
    allowed_origins=["http://127.0.0.1:*", "http://localhost:*"]
    + [f"https://{h}" for h in ALLOWED_HOSTS],
)

mcp = FastMCP("Odoo-MCP", host=HOST, port=PORT, transport_security=security)


# ─── Conexión con Odoo ───────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _connect():
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
    uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_API_KEY, {})
    if not uid:
        raise RuntimeError("Autenticación en Odoo fallida: revisa ODOO_DB, ODOO_USER y ODOO_API_KEY")
    models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")
    return uid, models


def _call(model: str, method: str, args: list, kwargs: dict | None = None):
    uid, models = _connect()
    return models.execute_kw(ODOO_DB, uid, ODOO_API_KEY, model, method, args, kwargs or {})


# ─── Herramientas MCP ────────────────────────────────────────────────────────
@mcp.tool()
def list_available_tables(search: str = "", limit: int = 30) -> str:
    """Lista los modelos de Odoo disponibles (ej: 'project.task'). Útil para explorar la estructura."""
    try:
        domain = [["model", "ilike", search]] if search else []
        res = _call("ir.model", "search_read", [domain], {"fields": ["model", "name"], "limit": limit})
        return json.dumps(res, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def query_odoo_model(model_name: str, filters: list | None = None,
                     fields: list | None = None, limit: int = 10) -> str:
    """Busca registros en Odoo. Modelos útiles: project.project, project.task, crm.lead, sale.order, res.partner.
    filters usa el formato domain de Odoo, p. ej. [["name", "ilike", "web"]]."""
    try:
        selected = fields or FIELD_MAP.get(model_name, ["id", "display_name"])
        res = _call(model_name, "search_read", [filters or []],
                    {"fields": selected, "limit": min(limit, 100)})
        return json.dumps(res, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def create_odoo_record(model_name: str, values: dict) -> str:
    """Crea un registro. Ejemplo CRM: model_name='crm.lead', values={'name': 'Nueva venta', 'type': 'opportunity'}."""
    try:
        new_id = _call(model_name, "create", [values])
        return f"OK: registro creado en {model_name} con ID {new_id}"
    except Exception as e:
        return f"ERROR: {e}"


@mcp.tool()
def manage_odoo_record(model_name: str, action: str, record_id: int, values: dict | None = None) -> str:
    """Modifica o elimina un registro. action='write' actualiza; action='unlink' borra (solo si ODOO_ALLOW_DELETE=true)."""
    try:
        if action == "write":
            _call(model_name, "write", [[record_id], values or {}])
            return f"Registro {record_id} actualizado en {model_name}."
        if action == "unlink":
            if not ALLOW_DELETE:
                return "Borrado deshabilitado. Activa ODOO_ALLOW_DELETE=true si realmente lo necesitas."
            _call(model_name, "unlink", [[record_id]])
            return f"Registro {record_id} eliminado de {model_name}."
        return f"ERROR: acción '{action}' no reconocida (usa 'write' o 'unlink')."
    except Exception as e:
        return f"ERROR: {e}"


@mcp.tool()
def get_chatter_messages(model_name: str, record_id: int, limit: int = 10) -> str:
    """Lee el Chatter (mensajes y notas) de un registro: tarea, proyecto, oportunidad..."""
    try:
        domain = [["res_id", "=", record_id], ["model", "=", model_name]]
        res = _call("mail.message", "search_read", [domain],
                    {"fields": ["author_id", "body", "date", "subtype_id"], "limit": min(limit, 50)})
        return json.dumps(res, ensure_ascii=False, default=str)
    except Exception as e:
        return f"ERROR al leer el Chatter: {e}"


# ─── Arranque ────────────────────────────────────────────────────────────────
class BearerAuth:
    """Middleware ASGI mínimo: exige 'Authorization: Bearer <MCP_AUTH_TOKEN>' en modo SSE."""

    def __init__(self, app, token: str):
        self.app, self.token = app, token

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            supplied = headers.get(b"authorization", b"").decode()
            expected = f"Bearer {self.token}"
            if not hmac.compare_digest(supplied, expected):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json")]})
                await send({"type": "http.response.body", "body": b'{"error":"unauthorized"}'})
                return
        await self.app(scope, receive, send)


if __name__ == "__main__":
    if TRANSPORT == "sse":
        import uvicorn

        app = mcp.sse_app()
        if AUTH_TOKEN:
            app = BearerAuth(app, AUTH_TOKEN)
        else:
            print("AVISO: MCP_AUTH_TOKEN vacío; el endpoint SSE queda sin autenticación.", file=sys.stderr)
        uvicorn.run(app, host=HOST, port=PORT, log_level="info")
    else:
        mcp.run()  # stdio, para Claude Desktop en local
