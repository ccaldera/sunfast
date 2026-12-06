"""Datos de demo, normalización de nombres y el candado de visibilidad por cliente."""

import copy
import hmac
import json
import re
import unicodedata
from functools import lru_cache

from sunfast import config
from sunfast.modelos import Usuario

# Candado por lista blanca: un cliente solo recibe estos campos de un viaje. Cualquier campo
# nuevo en los datos queda oculto hasta que se agregue aquí a propósito (falla cerrado).
CAMPOS_CLIENTE = (
    "folio", "empresa", "estado", "origen", "destino", "equipo", "producto",
    "fecha_carga", "fecha_entrega", "unidad", "operador", "gps_url", "factura",
)
CAMPOS_DOCUMENTO = ("nombre", "url")

_EQUIPOS = {
    "Seco": ("seco", "caja seca", "dry", "dry van"),
    "Refrigerado": ("refrigerado", "refrigerada", "refri", "reefer", "thermo", "termo", "frio"),
}


@lru_cache(maxsize=1)
def cargar() -> dict:
    with config.DATA_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def normalizar(texto: str) -> str:
    """Minúsculas, sin acentos y con espacios colapsados."""
    s = unicodedata.normalize("NFKD", str(texto))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


def _palabras(texto: str) -> str:
    """Normaliza y cambia la puntuación por espacios: 'Tijuana, B.C.' -> 'tijuana b c'."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", normalizar(texto)).split())


# ---------- ciudades y equipo ----------

def ciudades() -> list[str]:
    d = cargar()
    filas = d.get("viajes", []) + d.get("costos_proveedor", [])
    return sorted({f[k] for f in filas for k in ("origen", "destino") if f.get(k)})


def resolver_ciudad(texto: str) -> str | None:
    """Nombre canónico ('Guadalajara, Jal.') a partir de 'guadalajara', 'Guadalajara, Jalisco',
    'Tijuana B.C.' o un prefijo único ('ensen'). None si no hay una coincidencia única."""
    entrada = _palabras(texto)
    if not entrada:
        return None
    exactas, prefijos = [], []
    for canon in ciudades():
        nombre = _palabras(canon.split(",")[0])  # 'guadalajara'
        if entrada in (nombre, _palabras(canon)) or entrada.startswith(nombre + " "):
            exactas.append(canon)
        elif len(entrada) >= 3 and nombre.startswith(entrada):
            prefijos.append(canon)
    candidatos = exactas or prefijos
    return candidatos[0] if len(candidatos) == 1 else None


def resolver_equipo(texto: str) -> str | None:
    t = normalizar(texto)
    for canon, alias in _EQUIPOS.items():
        if t in alias or (t.startswith("refri") and canon == "Refrigerado"):
            return canon
    return None


# ---------- usuarios ----------

def buscar_usuario(email: str, codigo: str) -> Usuario | None:
    """Valida correo + código contra `usuarios` (comparación de tiempo constante)."""
    e, c = email.strip().lower(), codigo.strip()
    for u in cargar().get("usuarios", []):
        if u["email"].strip().lower() == e:
            if hmac.compare_digest(u["codigo"].encode(), c.encode()):
                return Usuario(u["email"], u["nombre"], u.get("empresa"), u["rol"])
            return None
    return None


# ---------- viajes y candado ----------

def para_cliente(viaje: dict, usuario: Usuario) -> dict:
    """El candado. Se aplica en el servidor antes de devolver cualquier viaje.

    El rol `equipo` ve el viaje completo. Un cliente recibe solo CAMPOS_CLIENTE, el precio que
    paga a Sunfast y los documentos no internos: nunca proveedor ni costo del proveedor.
    """
    if usuario.es_equipo:
        return copy.deepcopy(viaje)
    visible = {k: viaje[k] for k in CAMPOS_CLIENTE if k in viaje}
    if "precio_cliente" in viaje:
        visible["precio_mxn_sin_iva"] = viaje["precio_cliente"]
    visible["documentos"] = [
        {k: d[k] for k in CAMPOS_DOCUMENTO if k in d}
        for d in viaje.get("documentos", [])
        if not d.get("interno")
    ]
    return visible


def _visibles(usuario: Usuario) -> list[dict]:
    """Viajes que el usuario puede ver. La empresa sale del token, nunca de un argumento."""
    viajes = cargar().get("viajes", [])
    if usuario.es_equipo:
        return list(viajes)
    return [v for v in viajes if usuario.empresa and v.get("empresa") == usuario.empresa]


def _coincide_estado(buscado: str, estado: str) -> bool:
    """'en transito', 'tránsito' y 'Transito' coinciden con 'En tránsito'; 'entregadas' con
    'Entregado' (se compara la raíz de cada palabra)."""
    b, e = normalizar(buscado), normalizar(estado)
    if b == e or b in e:
        return True
    raices = {w[:6] for w in e.split() if len(w) >= 5}
    return any(w[:6] in raices for w in b.split() if len(w) >= 5)


def mis_cargas(usuario: Usuario, estado: str | None = None) -> list[dict]:
    viajes = _visibles(usuario)
    if estado:
        viajes = [v for v in viajes if _coincide_estado(estado, v.get("estado", ""))]
    return [para_cliente(v, usuario) for v in viajes]


def rastrear(usuario: Usuario, folio: str | int) -> dict | None:
    """Detalle de un folio solo si es visible para el usuario. None si no existe o es ajeno
    (sin distinguir, para no revelar que existe)."""
    buscado = str(folio).strip().lstrip("#").strip()
    for v in _visibles(usuario):
        if str(v.get("folio")) == buscado:
            return para_cliente(v, usuario)
    return None
