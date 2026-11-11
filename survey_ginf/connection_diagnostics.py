"""Connection diagnostics without exception messages, arguments or local variables."""
from pathlib import Path
import json
import traceback
import uuid


def record_connection_failure(directory: Path, stage: str, exc: Exception):
    incident = uuid.uuid4().hex[:12]
    frames = [{"file": Path(f.filename).name, "function": f.name, "line": f.lineno}
              for f in traceback.extract_tb(exc.__traceback__)]
    try:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"conexion-{incident}.json").write_text(json.dumps({
            "incident": incident, "stage": stage, "exception": type(exc).__name__,
            "frames": frames,
        }, indent=2), encoding="utf-8")
    except OSError:
        pass  # A logging failure must not mask the connection failure.
    message = str(exc).casefold()
    if stage == "list_surveys":
        detail = "ArcGIS aceptó el inicio de sesión, pero no permitió consultar los formularios. Revise los permisos de la cuenta o vuelva a intentar."
    elif "invalid username or password" in message or "invalid credentials" in message:
        detail = "ArcGIS rechazó las credenciales. Revise el usuario, la contraseña y el portal de su organización."
    elif "ssl" in message or "certificate" in message:
        detail = "No se pudo verificar la conexión segura con ArcGIS. Revise los certificados y la configuración de red del equipo."
    elif "timeout" in message or "timed out" in message:
        detail = "ArcGIS no respondió dentro del tiempo esperado. Revise la conexión y vuelva a intentar."
    elif "mfa" in message or "multi-factor" in message or "saml" in message:
        detail = "La cuenta requiere autenticación adicional o corporativa. Utilice un perfil de ArcGIS configurado para ese inicio de sesión."
    else:
        detail = "No fue posible completar el inicio de sesión en ArcGIS. Se registró un diagnóstico técnico para identificar la causa; no se confirmó la conexión."
    return incident, detail
