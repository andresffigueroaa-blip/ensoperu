"""
Fuente: avisos meteorológicos del SENAMHI (oficiales).
    https://observatorio.senamhi.gob.pe/avisos/avisos-meteorologicos

Desde diciembre de 2026 el SENAMHI publica los avisos en su Observatorio, que
los toma de servicios.senamhi.gob.pe. De ahí se lee, tal cual:
  - la lista de avisos vigentes o por empezar (número, título, nivel, fechas),
  - el texto de cada aviso,
  - la lista oficial de distritos que alcanza cada aviso, con su nivel, por día.
Con esa lista, cada región, provincia y distrito recibe el nivel que el SENAMHI
le asigna, no el nivel más alto del aviso. Si la lista de distritos de un aviso
no está, se deducen las zonas del texto (costa norte, sierra sur...) como antes
y el aviso se marca con "distritos_oficiales": false.

Niveles: el SENAMHI los nombra Moderada, Fuerte y Extrema (amarillo, naranja y
rojo); aquí se guardan con el color y con el nombre.

Puede no responder fuera del Perú: si falla la red se conserva lo último, salvo
que tenga más de DIAS_MAX días.
"""
from __future__ import annotations

import datetime as dt
import re

import requests

from comun import DATOS, ErrorFuente, ErrorValidacion, ahora_utc, escribir_json, hoy, leer_catalogo, leer_json, log

API = "https://servicios.senamhi.gob.pe/api"
URL = "https://observatorio.senamhi.gob.pe/avisos/avisos-meteorologicos"
SALIDA = DATOS / "senamhi" / "avisos.json"
UA = {"User-Agent": "Mozilla/5.0 (ensoperu; datos publicos)"}
DIAS_MAX = 3
NIVELES = {"AMARILLO": 2, "NARANJA": 3, "ROJO": 4}
COLOR = {2: "AMARILLO", 3: "NARANJA", 4: "ROJO"}


def _fecha(s: str) -> str:
    """'30/12/2026 00:00 horas' -> '2026-12-30'."""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", str(s))
    if not m:
        raise ValueError(f"fecha no reconocida: {s!r}")
    return f"{m[3]}-{m[2]}-{m[1]}"


def _json(ruta: str) -> dict:
    r = requests.get(f"{API}/{ruta}", headers=UA, timeout=60)
    r.raise_for_status()
    return r.json()


ZONAS = {  # palabra en el texto -> zonas de catalogo/regiones.yaml
    "costa norte": ["Costa norte"], "costa centro": ["Costa centro"], "costa sur": ["Costa sur"],
    "sierra norte": ["Sierra norte"], "sierra centro": ["Sierra centro"], "sierra sur": ["Sierra sur"],
    "selva norte": ["Selva norte"], "selva centro": [], "selva sur": ["Selva sur"],
    "costa": ["Costa norte", "Costa centro", "Costa sur"],
    "sierra": ["Sierra norte", "Sierra centro", "Sierra sur"],
    "selva": ["Selva norte", "Selva sur"],
}


def zonas_de(titulo: str, cuerpo: str) -> tuple[list[str], list[str]]:
    """Zonas nombradas y regiones nombradas en el título y el texto del aviso."""
    t = (titulo + " " + cuerpo).lower()
    # "costa centro y sur" -> "costa centro y costa sur", para que se reconozcan las dos
    t = re.sub(r"\b(costa|sierra|selva) (norte|centro|sur) y (norte|centro|sur)\b", r"\1 \2 y \1 \3", t)
    zonas = set()
    for clave, valor in ZONAS.items():
        if re.search(rf"\b{clave}\b", t):
            zonas.update(valor)
    # si nombra una parte (costa norte) no cuenta la genérica "costa" del título
    for gen in ("costa", "sierra", "selva"):
        partes = [z for z in ZONAS if z.startswith(gen + " ") and re.search(rf"\b{z}\b", t)]
        if partes:
            zonas -= set(ZONAS[gen]) - {v for z in partes for v in ZONAS[z]}
    regiones = [n for n in leer_catalogo("regiones") if re.search(rf"\b{re.escape(n.lower())}\b", t)]
    # La selva central no es una zona del catálogo: son Ucayali y la vertiente oriental de Huánuco, Pasco y Junín
    if re.search(r"\bselva centr", t):
        regiones = sorted(set(regiones) | {"Ucayali", "Huanuco", "Pasco", "Junin"})
    return sorted(zonas), regiones


def distritos_de(numero: int, indice: dict) -> dict[str, int] | None:
    """Nivel más alto que el aviso da a cada distrito (código INEI), sobre todos sus días. None si no está publicado."""
    ficha = next((a for a in indice.get("avisos", []) if a.get("aviso") == numero), None)
    if not ficha or not ficha.get("mapas"):
        return None
    maximo: dict[str, int] = {}
    for mapa in ficha["mapas"]:
        if not mapa.get("distritos"):
            return None
        for nivel, filas in _json(f"tiles/avisos/meteorologicos/{mapa['distritos']}").get("niveles", {}).items():
            if int(nivel) not in COLOR:
                continue
            for fila in filas:
                ubigeo = str(fila[3]).zfill(6)
                maximo[ubigeo] = max(maximo.get(ubigeo, 0), int(nivel))
    return maximo


def ejecutar(estado: dict) -> dict:
    previo = leer_json(SALIDA)
    try:
        lista = _json("risks/weather-warnings").get("data")
        if not isinstance(lista, list):
            raise ErrorValidacion("SENAMHI: la lista de avisos no tiene el formato esperado; ¿cambió el servicio?")
        activos = []
        for a in lista:
            try:
                fila = {"id": a["id"], "numero": int(a["number"]), "anio": int(a["year"]), "situacion": str(a.get("status", "")).lower(),
                        "titulo": str(a["title"]).strip(), "emitido": _fecha(a["emissionDate"]), "inicio": _fecha(a["startDate"]),
                        "fin": _fecha(a["endDate"]), "nivel": COLOR[int(a["level"]["code"])], "severidad": a["level"].get("name"),
                        "enlace": f"{URL}/{a['id']}"}
            except (KeyError, ValueError, TypeError) as e:
                raise ErrorValidacion(f"SENAMHI: no pude leer un aviso ({type(e).__name__}: {e}); ¿cambió el servicio?") from e
            if not a.get("cancelled") and fila["situacion"] != "finalizado" and fila["fin"] >= hoy().isoformat():
                activos.append(fila)
        activos.sort(key=lambda f: (-NIVELES[f["nivel"]], f["inicio"]))
        clave = {u["id"]: u.get("clave") for u in leer_json(DATOS / "geo" / "unidades.json")["unidades"] if u["nivel"] == "region"}
        indices: dict[int, dict] = {}
        for a in activos:
            detalle = _json(f"risks/weather-warnings/{a['id']}").get("data", {}).get("weatherWarning", {})
            a["texto"] = re.sub(r"\s+", " ", str(detalle.get("description") or "")).strip()[:900]
            if a["anio"] not in indices:
                try:
                    indices[a["anio"]] = _json(f"tiles/avisos/meteorologicos/indice-{a['anio']}.json")
                except (requests.RequestException, ValueError):
                    indices[a["anio"]] = {}
            try:
                dist = distritos_de(a["numero"], indices[a["anio"]])
            except (requests.RequestException, ValueError, IndexError, TypeError):
                dist = None
            if dist:
                a["distritos_oficiales"] = True
                a["distritos"] = {COLOR[n]: sorted(u for u, x in dist.items() if x == n) for n in (4, 3, 2) if n in dist.values()}
                por_region: dict[str, int] = {}
                for u, n in dist.items():
                    c = clave.get(u[:2])
                    if c:
                        por_region[c] = max(por_region.get(c, 0), n)
                a["regiones_nivel"] = {c: COLOR[n] for c, n in sorted(por_region.items())}
                a["regiones"], a["zonas"] = sorted(por_region), []
            else:
                a["distritos_oficiales"] = False
                a["zonas"], a["regiones"] = zonas_de(a["titulo"], a["texto"])
    except (requests.RequestException, ValueError) as e:
        if isinstance(e, ErrorValidacion):
            raise
        if previo:
            dias = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(previo["leido"].replace("Z", "+00:00"))).days
            if dias > DIAS_MAX:
                raise ErrorFuente(f"SENAMHI no responde desde este equipo y los avisos guardados tienen {dias} días") from e
            log("  SENAMHI no responde; se conservan los avisos guardados")
            return {"estado": "sin_cambios", "aviso": "SENAMHI sin respuesta desde este equipo"}
        raise ErrorFuente(f"SENAMHI no responde: {e}") from e

    escribir_json(SALIDA, {"_": "Generado por pipeline/fuentes/senamhi.py. Avisos oficiales vigentes o por empezar, con los distritos que el SENAMHI asigna a cada uno.",
                           "fuente": "SENAMHI, avisos meteorológicos", "url": URL, "leido": ahora_utc(), "avisos": activos}, compacto=True)
    rojos = sum(a["nivel"] == "ROJO" for a in activos)
    sin_lista = sum(not a["distritos_oficiales"] for a in activos)
    log(f"  {len(activos)} avisos activos, {rojos} en rojo; {sin_lista} sin lista oficial de distritos")
    return {"estado": "ok", "ultimo_dato": hoy().isoformat(), "avisos": len(activos), "rojos": rojos,
            "fuente": "SENAMHI, avisos meteorológicos"}
