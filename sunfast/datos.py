"""Acceso a datos de demo y el candado de visibilidad por cliente."""

import copy
import hmac
import json
import unicodedata
from functools import lru_cache

from . import config
from .modelos import Usuario


@lru_cache(maxsize=1)
def cargar() -> dict:
    with config.DATA_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def normalizar(texto: str) -> str:
    s = unicodedata.normalize("NFKD", str(texto))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


def ciudades() -> list[str]:
    d = cargar()
    out = set()
    for fila in list(d.get("viajes", [])) + list(d.get("costos_proveedor", [])):
        for k in ("origen", "destino"):
            if fila.get(k):
                out.add(fila[k])
    return sorted(out)


def resolver_ciudad(texto: str) -> str | None:
    if not texto:
        return None
    t = normalizar(texto)
    if not t:
        return None
    lista = ciudades()
    for c in lista:
        n = normalizar(c)
        if t == n or t == n.split(",")[0].strip():
            return c
    if len(t) >= 3:
        cand = [c for c in lista if normalizar(c).startswith(t)]
        if len(cand) == 1:
            return cand[0]
    return None


def resolver_equipo(texto: str) -> str | None:
    t = normalizar(texto or "")
    if t in ("seco", "caja seca", "dry"):
        return "Seco"
    if t in ("refrigerado", "refrigerada", "refri", "reefer", "thermo", "termo") or t.startswith("refri"):
        return "Refrigerado"
    return None


def buscar_usuario(email: str, codigo: str) -> Usuario | None:
    e = (email or "").strip().lower()
    c = (codigo or "").strip()
    for u in cargar().get("usuarios", []):
        if u["email"].strip().lower() == e:
            if hmac.compare_digest(u["codigo"].encode(), c.encode()):
                return Usuario(u["email"], u["nombre"], u.get("empresa"), u["rol"])
            return None
    return None


def para_cliente(viaje: dict, usuario: Usuario) -> dict:
    """El candado: se aplica en el servidor antes de devolver nada."""
    v = copy.deepcopy(viaje)
    if usuario.es_equipo:
        return v
    v.pop("interno", None)
    if "documentos" in v:
        v["documentos"] = [
            {k: val for k, val in d.items() if k != "interno"}
            for d in v["documentos"]
            if isinstance(d, dict) and not d.get("interno")
        ]
    if "precio_cliente" in v:
        v["precio_mxn_sin_iva"] = v.pop("precio_cliente")
    return v


def _visibles(usuario: Usuario) -> list[dict]:
    viajes = cargar().get("viajes", [])
    if usuario.es_equipo:
        return list(viajes)
    return [v for v in viajes if usuario.empresa and v.get("empresa") == usuario.empresa]


def mis_cargas(usuario: Usuario, estado: str | None = None) -> list[dict]:
    res = _visibles(usuario)
    if estado:
        ne = normalizar(estado)
        res = [v for v in res if normalizar(v.get("estado", "")) == ne]
    return [para_cliente(v, usuario) for v in res]


def rastrear(usuario: Usuario, folio: str) -> dict | None:
    f = str(folio or "").strip().lstrip("#").strip()
    for v in _visibles(usuario):
        if str(v.get("folio")) == f:
            return para_cliente(v, usuario)
    return None
