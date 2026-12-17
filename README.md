# 🤖 TFG-Servidor-MCP

Servidor **MCP (Model Context Protocol)** en Python que conecta una IA (Claude, Gemini…) con **Odoo** para gestionar proyectos, tareas, CRM y contactos **en lenguaje natural**, sin tocar la interfaz.

> *"Crea una tarea en el proyecto Web con fecha de entrega el viernes"* → la IA llama a la herramienta MCP → el servidor traduce la petición a XML-RPC → Odoo la ejecuta.

![Python](https://img.shields.io/badge/Python-3.12-blue) ![Docker](https://img.shields.io/badge/Docker-ready-2496ED) ![MCP](https://img.shields.io/badge/MCP-FastMCP-black) ![Odoo](https://img.shields.io/badge/Odoo-19-714B67)

## ¿Qué problema resuelve?

Odoo habla XML-RPC; las IAs hablan lenguaje natural y MCP. Este servidor es el **traductor** entre ambos: expone las operaciones de Odoo como *tools* que cualquier cliente MCP puede descubrir y usar.

```mermaid
flowchart LR
    U[Usuario] -->|lenguaje natural| IA[Claude / Gemini]
    IA -->|MCP: stdio o SSE| S[Servidor MCP<br/>Python + FastMCP]
    S -->|XML-RPC| O[(Odoo 19)]
    S -.->|opcional| P[Proxy inverso HTTPS<br/>Nginx Proxy Manager]
```

## Herramientas disponibles

| Tool | Descripción |
|------|-------------|
| `list_available_tables` | Explora los modelos disponibles en Odoo |
| `query_odoo_model` | Busca registros con filtros (dominios de Odoo), campos y límite |
| `create_odoo_record` | Crea registros (tareas, oportunidades, contactos…) |
| `manage_odoo_record` | Actualiza (`write`) o elimina (`unlink`, deshabilitado por defecto) |
| `get_chatter_messages` | Lee mensajes y notas del Chatter de cualquier registro |

## Inicio rápido

### Opción A: local con Claude Desktop (stdio)

```bash
git clone https://github.com/<tu-usuario>/mcp-odoo-server.git
cd mcp-odoo-server
python -m venv .venv && source .venv/bin/activate   # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env    # rellena tus datos de Odoo
```

Añade el servidor a la configuración de Claude Desktop (`Settings → Developer → Edit Config`), usando [`claude_desktop_config.example.json`](claude_desktop_config.example.json) como plantilla, y reinicia Claude Desktop. Verás el servidor *running* y ya podrás pedirle cosas sobre tu Odoo.

### Opción B: laboratorio completo con Docker (Odoo + PostgreSQL + MCP)

```bash
cp .env.example .env     # define POSTGRES_PASSWORD y, tras crear la BD en Odoo, ODOO_*
docker compose up -d --build
docker compose logs -f mcp
```

1. Abre `http://localhost:8069`, crea la base de datos y activa los módulos **Ventas** y **Proyecto**.
2. En Odoo, genera una **clave API** (*Perfil → Seguridad de la cuenta*) y ponla en `.env`.
3. `docker compose up -d` de nuevo para que el MCP use las credenciales.

### Opción C: servidor remoto con URL (SSE)

Para que el MCP viva en un VPS y se acceda por URL:

- `MCP_TRANSPORT=sse`, `MCP_AUTH_TOKEN=<token largo>` y `MCP_ALLOWED_HOSTS=mcp.tudominio.com`.
- Publícalo detrás de un proxy inverso con **HTTPS** (yo usé Nginx Proxy Manager en Docker).
- El cliente debe enviar `Authorization: Bearer <token>`.

## Seguridad

- **Sin secretos en el código**: todo va por variables de entorno (`.env` está en `.gitignore`).
- **Borrado deshabilitado** por defecto (`ODOO_ALLOW_DELETE=false`): una IA no debería poder eliminar datos sin que lo decidas tú.
- **Token Bearer** en modo SSE comparado en tiempo constante.
- **Protección DNS rebinding activa** con lista blanca de hosts (ver abajo).
- Usa un **usuario de Odoo con permisos mínimos** para la clave API, no un administrador.
- El contenedor no corre como root.

## Lecciones aprendidas

Problemas reales que aparecieron al pasar el servidor de local a un VPS (más detalle en [`docs/troubleshooting.md`](docs/troubleshooting.md)):

- **stdio vs SSE**: en local Claude Desktop lanza el script por stdio; en un VPS hace falta un protocolo de red (SSE sobre HTTP).
- **`Invalid Host header`**: FastMCP solo acepta `localhost` por defecto. En una primera versión desactivé la protección con `sed`; en esta versión lo resuelvo bien con `TransportSecuritySettings` y una lista blanca de hosts.
- **Caché `.pyc`**: tras parchear librerías, Python seguía usando código antiguo hasta borrar `__pycache__`.
- **Sesiones que caducan** al reiniciar el contenedor cuando los tokens viven solo en memoria.

## Estructura

```
.
├── server.py                  # Servidor MCP
├── Dockerfile
├── docker-compose.yml         # Odoo + PostgreSQL + MCP
├── .env.example               # Plantilla de configuración
├── claude_desktop_config.example.json
├── requirements.txt
└── docs/
    ├── arquitectura.md
    ├── troubleshooting.md
    └── img/                   # capturas
```

## Hoja de ruta

- [ ] Más herramientas (facturas, empleados, búsqueda por fechas en el Chatter)
- [ ] Integración con otros servicios de monitorización/seguridad (Zabbix, Wazuh)
- [ ] Tests automáticos con un Odoo en Docker
- [ ] Límite de peticiones y registro de auditoría

## Autor

**Lucas Trolle Valle** — SysAdmin · Cloud & DevOps · Ciberseguridad  
[LinkedIn](https://www.linkedin.com/in/TU-PERFIL) · [GitHub](https://github.com/TU-USUARIO)

Licencia [MIT](LICENSE).
