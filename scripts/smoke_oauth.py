"""Prueba end-to-end OAuth + MCP. Uso: python scripts/smoke_oauth.py [BASE_URL]"""

import base64
import hashlib
import json
import secrets
import sys
from urllib.parse import parse_qs, urlparse

import httpx

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
REDIRECT = "http://localhost:9999/callback"
fallos: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("OK   " if ok else "FALLA ") + msg)
    if not ok:
        fallos.append(msg)


def main() -> None:
    h = httpx.Client(timeout=30, follow_redirects=False)
    r = h.post(f"{BASE}/mcp", json={"jsonrpc": "2.0", "id": 0, "method": "ping"})
    www = r.headers.get("www-authenticate", "")
    print("401 /mcp:", r.status_code, www)
    check(r.status_code == 401 and "resource_metadata" in www, "401 con resource_metadata")
    rm_url = www.split('resource_metadata="')[1].split('"')[0]
    prm = h.get(rm_url).json()
    print("protected-resource:", prm)
    asm_base = prm["authorization_servers"][0].rstrip("/")
    meta = h.get(f"{asm_base}/.well-known/oauth-authorization-server").json()
    for k in ("authorization_endpoint", "token_endpoint", "registration_endpoint"):
        check(meta[k].startswith(BASE), f"metadata {k} = {meta[k]}")

    reg = h.post(meta["registration_endpoint"], json={
        "client_name": "smoke", "redirect_uris": [REDIRECT],
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    })
    check(reg.status_code in (200, 201), f"DCR {reg.status_code}")
    cid = reg.json()["client_id"]

    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    r = h.get(meta["authorization_endpoint"], params={
        "response_type": "code", "client_id": cid, "redirect_uri": REDIRECT,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz",
        "resource": f"{BASE}/mcp",
    })
    loc = r.headers["location"]
    check(r.status_code == 302 and "/login" in loc, f"/authorize -> {loc}")
    req = parse_qs(urlparse(loc).query)["req"][0]

    r = h.post(f"{BASE}/login", data={"req": req, "email": "ana@uno.example", "codigo": "mala"})
    check(r.status_code in (200, 401) and "incorrectos" in r.text, "login con código malo rechazado")
    r = h.post(f"{BASE}/login", data={"req": req, "email": "ana@uno.example", "codigo": "UNO-DEMO-2026"})
    loc = r.headers.get("location", "")
    check(r.status_code == 302 and loc.startswith(REDIRECT), f"login ok -> {loc[:60]}")
    q = parse_qs(urlparse(loc).query)
    check(q.get("state") == ["xyz"], "state devuelto")

    r = h.post(meta["token_endpoint"], data={
        "grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": REDIRECT,
        "client_id": cid, "code_verifier": verifier, "resource": f"{BASE}/mcp",
    })
    check(r.status_code == 200, f"/token {r.status_code} {r.text[:80]}")
    tok = r.json()
    # refresh
    r2 = h.post(meta["token_endpoint"], data={
        "grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": cid})
    check(r2.status_code == 200, f"refresh {r2.status_code}")
    access = r2.json()["access_token"]

    hdr = {"Authorization": f"Bearer {access}", "Accept": "application/json, text/event-stream",
           "Content-Type": "application/json", "MCP-Protocol-Version": "2025-06-18"}
    n = [0]

    def rpc(method, params=None, notif=False):
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notif:
            n[0] += 1
            body["id"] = n[0]
        resp = h.post(f"{BASE}/mcp", headers=hdr, json=body)
        if notif:
            return None
        txt = resp.text
        if resp.headers.get("content-type", "").startswith("text/event-stream"):
            txt = [ln[5:] for ln in txt.splitlines() if ln.startswith("data:")][-1]
        return json.loads(txt)

    ini = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                             "clientInfo": {"name": "smoke", "version": "1"}})
    check("result" in ini, f"initialize {str(ini)[:100]}")
    rpc("notifications/initialized", notif=True)
    lt = rpc("tools/list")
    nombres = sorted(t["name"] for t in lt["result"]["tools"])
    check(nombres == ["cotizar", "mis_cargas", "pedir_camion", "rastrear"], f"tools {nombres}")

    def call(name, args):
        res = rpc("tools/call", {"name": name, "arguments": args})["result"]
        txt = "".join(c.get("text", "") for c in res.get("content", []))
        print(f"--- {name} {args}\n{txt[:1500]}")
        sc = res.get("structuredContent")
        return txt, (sc if sc is not None else json.loads(txt))

    txt, d = call("mis_cargas", {"estado": "En tránsito"})
    folios = sorted(int(c.get("folio")) for c in d["cargas"])
    check(folios == [20418], f"mis_cargas folios={folios}")
    txt, d = call("rastrear", {"folio": "20431"})
    check(d.get("mensaje") == "No encuentro esa carga en tu cuenta.", "rastrear 20431 ajeno")
    txt, d = call("rastrear", {"folio": "20418"})
    for prohibido in ("interno", "costo_proveedor", "Transportes Alfa", "Factura del proveedor"):
        check(prohibido not in txt, f"20418 sin '{prohibido}'")
    txt, d = call("cotizar", {"origen": "Guadalajara", "destino": "Ensenada", "equipo": "seco"})
    check(d.get("precio_mxn") == 75000, "cotizar = 75000")
    txt, d = call("cotizar", {"origen": "Hermosillo", "destino": "Tijuana", "equipo": "refri"})
    check(d.get("precio_mxn") == 50000, "cotizar refri HMO->TIJ = 50000")
    txt, d = call("cotizar", {"origen": "Culiacán", "destino": "Ensenada", "equipo": "Seco"})
    check(d.get("ok") is False and "manual" in txt, "cotizar con <3 costos -> manual")
    for prohibido in ("Alfa", "Beta", "Gamma", "costo", "margen", "0.12"):
        check(prohibido not in txt, f"cotizar sin '{prohibido}'")
    txt, d = call("mis_cargas", {})
    folios = sorted(int(c.get("folio")) for c in d["cargas"])
    check(folios == [20390, 20402, 20418, 20425], f"mis_cargas todas de Ana = {folios}")
    for prohibido in ("interno", "costo_proveedor", "proveedor", "Empaques Demo Dos", "20431"):
        check(prohibido not in txt, f"mis_cargas sin '{prohibido}'")

    if "--pedir" in sys.argv:  # dispara el webhook real
        txt, d = call("pedir_camion", {"origen": "Hermosillo", "destino": "Tijuana", "fecha": "2026-12-07",
                                       "equipo": "refrigerado", "producto": "Uva de mesa"})
        check(d.get("ok") is True and str(d.get("referencia", "")).startswith("SF-"), f"pedir_camion {d.get('referencia')}")
        check(d.get("aviso_enviado") is True, "aviso enviado al webhook")
        check(d.get("empresa") == "Agrícola Demo Uno", "empresa sale del token")

    if fallos:
        print("\nFALLOS:", *fallos, sep="\n - ")
        sys.exit(1)
    print("\nTODO OK")


main()
