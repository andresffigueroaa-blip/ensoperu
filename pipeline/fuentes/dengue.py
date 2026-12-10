"""
Fuente: dengue en el Perú, de la Sala Situacional Diaria de Dengue del CDC Perú
(Centro Nacional de Epidemiología, Prevención y Control de Enfermedades, MINSA).
    https://app7.dge.gob.pe/maps2/sala_diaria_dengue.html

La sala es una página que trae sus datos dentro (tablas y gráficos de R
htmlwidgets). Se leen tal cual, sin calcular nada nuevo, salvo dos cosas que se
rotulan como cálculo de ENSO Perú:
  - Lima: el CDC la separa en las 4 DIRIS de Lima Metropolitana y Lima Región; el
    departamento suma esas partes (casos y población que implica su incidencia).
  - el cruce de nombres de distrito con su código INEI (ver ALIAS).

Se actualiza de lunes a viernes, salvo feriados. Antes de bajar los ~20 MB se
mira la fecha de modificación: si no cambió, no se baja.

Escribe sitio/datos/salud/dengue.json (nacional, departamentos, curvas semanales)
y sitio/datos/unidades/dengue.json (valores por código INEI, para el mapa).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata

import requests

from comun import DATOS, ErrorFuente, ErrorValidacion, ahora_utc, escribir_json, leer_json, log

URL = "https://app7.dge.gob.pe/maps2/sala_diaria_dengue.html"
PORTAL = "https://www.dge.gob.pe/sala-situacional-dengue/"
SALIDA = DATOS / "salud" / "dengue.json"
UNIDADES = DATOS / "unidades" / "dengue.json"
UA = {"User-Agent": "Mozilla/5.0 (ensoperu; datos publicos)"}
DIAS_MAX = 7          # sin lectura nueva en más días (feriados largos incluidos), la fuente falla
FUENTE = "CDC Perú (MINSA), Sala Situacional Diaria de Dengue"

# Nombres del CDC que difieren del INEI: (departamento, provincia, distrito) normalizados
ALIAS_PROV = {("ica", "nazca"): "nasca"}
ALIAS_DIST = {"daniel alomias robles": "daniel alomia robles", "raymondi": "raimondi"}


def _n(x) -> str:
    x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", x)).strip()


def _num(v):
    try:
        return float(str(v).strip()) if v not in (None, "", "NA") else None
    except ValueError:
        return None


def _widgets(h: str) -> list[dict]:
    salida = []
    for body in re.findall(r'<script type="application/json" data-for="[^"]+">(.*?)</script>', h, flags=re.S):
        try:
            salida.append(json.loads(body).get("x", {}))
        except ValueError:
            continue
    return salida


def _tablas(ws):
    return [w["tag"]["attribs"]["data"] for w in ws if isinstance(w.get("tag"), dict) and "data" in w["tag"].get("attribs", {})]


def _curvas(ws) -> dict:
    """Gráficos 'Número de casos de dengue, <lugar> 2023 - 2026': {lugar: {serie: [valor por semana]}}."""
    salida = {}
    for w in ws:
        o = w.get("opts") or {}
        tit = o.get("title")
        tit = (tit[0] if isinstance(tit, list) and tit else tit or {}).get("text", "") if tit else ""
        m = re.match(r"N.{1,2}mero de casos de dengue, (.+?) \d{4} - \d{4}", tit)
        if not m:
            continue
        series = {}
        for se in o.get("series", []):
            vals = [_num(p["value"][1]) if isinstance(p, dict) else None for p in se.get("data", [])]
            series[se.get("name", "")] = vals
        salida[m.group(1).strip()] = series
    return salida


def _semanal(series: dict) -> dict:
    """Años anteriores tal cual; el año en curso, confirmados + probables (así lo grafica el CDC)."""
    out = {}
    for k, v in series.items():
        if re.fullmatch(r"\d{4}", k):
            out[k] = v
    conf = next((v for k, v in series.items() if k.endswith("Conf.")), None)
    prob = next((v for k, v in series.items() if k.endswith("Prob.")), None)
    if conf is not None:
        anio = next(k for k in series if k.endswith("Conf.")).split()[0]
        out[anio] = [None if a is None and b is None else (a or 0) + (b or 0) for a, b in zip(conf, prob or [None] * len(conf))]
    return out


def leer(h: str, unidades: list[dict]) -> tuple[dict, dict]:
    texto = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
    texto = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", texto))
    m = re.search(r"(\d{2})-(\d{2})-(\d{4}) Fecha de corte (\d{2}:\d{2}) Hora de corte", texto)
    if not m:
        raise ErrorValidacion("dengue: no encontré la fecha de corte; ¿cambió la página del CDC?")
    corte = f"{m[3]}-{m[2]}-{m[1]}"
    cifra = lambda rot: int(re.search(r"([\d ]+?) " + rot, texto)[1].replace(" ", ""))
    nacional = {"casos": cifra("Casos totales"), "confirmados": cifra("Casos confirmados"), "probables": cifra("Casos probables"),
                "fallecidos": cifra("Fallecidos por dengue"), "fallecidos_investigacion": cifra("Fallecidos en investigaci")}
    ws = _widgets(h)
    tablas = _tablas(ws)
    dep = next(t for t in tablas if any(c.startswith("Incidencia x 100") for c in t))
    dis = next(t for t in tablas if "Distrito" in t and any(c.startswith("Casos") for c in t))
    curvas = _curvas(ws)

    col = lambda t, pref: next(c for c in t if c.startswith(pref))
    # Departamentos (Lima = DIRIS de Lima Metropolitana + Lima Región)
    regiones = {_n(u["nombre"]): u for u in unidades if u["nivel"] == "region"}
    deps, lima = {}, []
    for i, nombre in enumerate(dep["Departamento"]):
        nb = _n(nombre)
        fila = {"casos": int(dep[col(dep, "Total de casos")][i] or 0), "confirmados": int(dep["Confirmados"][i] or 0),
                "probables": int(dep["Probables"][i] or 0), "incidencia": _num(dep[col(dep, "Incidencia")][i]),
                "fallecidos": int(dep[col(dep, "Total de fallecidos")][i] or 0), "letalidad": _num(dep[col(dep, "Letalidad")][i]),
                "en_investigacion": "*" in nombre}
        if nb == "total":
            continue
        if nb.startswith("diris lima") or nb.startswith("lima regi"):
            lima.append(fila)
            continue
        if nb in regiones:
            deps[regiones[nb]["id"]] = {"nombre": regiones[nb]["nombre"], **fila}
    if lima:
        pob = sum(f["casos"] * 1e5 / f["incidencia"] for f in lima if f["incidencia"])
        suma = {k: sum(f[k] for f in lima) for k in ("casos", "confirmados", "probables", "fallecidos")}
        deps[regiones["lima"]["id"]] = {"nombre": regiones["lima"]["nombre"], **suma, "incidencia": round(suma["casos"] / pob * 1e5, 2) if pob else None,
                                        "letalidad": round(suma["fallecidos"] / suma["casos"] * 100, 2) if suma["casos"] else None,
                                        "en_investigacion": False, "suma_lima": True}
    if len(deps) < 20:
        raise ErrorValidacion(f"dengue: solo crucé {len(deps)} departamentos")
    total_dep = sum(f["casos"] for f in deps.values())
    if abs(total_dep - nacional["casos"]) > 0.02 * nacional["casos"]:
        raise ErrorValidacion(f"dengue: la suma de departamentos ({total_dep}) no cuadra con el total nacional ({nacional['casos']})")

    # Distritos con casos, por código INEI
    dd = {(_n(u.get("region_nombre")), _n(u.get("provincia_nombre")), _n(u["nombre"])): u["id"] for u in unidades if u["nivel"] == "distrito"}
    distritos, sin_cruce = {}, []
    for i in range(len(dis["Distrito"])):
        d_, p_, x_ = _n(dis["Departamento"][i]), _n(dis["Provincia"][i]), _n(dis["Distrito"][i])
        p_ = ALIAS_PROV.get((d_, p_), p_)
        x_ = ALIAS_DIST.get(x_, x_)
        if (d_, p_) == ("ica", "nasca") and x_ == "nazca":
            x_ = "nasca"
        uid = dd.get((d_, p_, x_))
        if not uid:
            sin_cruce.append(f"{dis['Distrito'][i]} ({dis['Provincia'][i]}, {dis['Departamento'][i]})")
            continue
        distritos[uid] = {"casos": int(dis[col(dis, "Casos")][i] or 0), "incidencia": _num(dis[col(dis, "Incidencia")][i]),
                          "fallecidos": int(dis[col(dis, "Fallecidos")][i] or 0)}

    # Curvas semanales: la nacional y la de cada departamento que el CDC grafica
    nombres_curva = {_n(k): k for k in curvas}
    sem_nac = _semanal(curvas.get(next((k for k in curvas if _n(k) == "peru"), ""), {}))
    for uid, fila in deps.items():
        nombre = next(u["nombre"] for u in unidades if u["id"] == uid)
        k = nombres_curva.get(_n(nombre)) or (nombres_curva.get("lima metropolitana") if _n(nombre) == "lima" else None)
        if k:
            fila["semanal"] = _semanal(curvas[k])
            if _n(nombre) == "lima":
                fila["semanal_de"] = "Lima Metropolitana"
    semana = max((i + 1 for i, v in enumerate(sem_nac.get(corte[:4], [])) if v), default=None)
    dengue = {"_": "Generado por pipeline/fuentes/dengue.py desde la sala diaria del CDC Perú. No editar a mano.",
              "fuente": FUENTE, "url": PORTAL, "url_datos": URL, "corte": corte, "hora_corte": m[4], "semana": semana,
              "anio": int(corte[:4]), "nacional": nacional, "semanal": sem_nac, "departamentos": deps,
              "distritos_con_casos": len(distritos), "sin_cruce": sin_cruce}
    valores = {**{k: {"casos": v["casos"], "incidencia": v["incidencia"], "fallecidos": v["fallecidos"]} for k, v in deps.items()}, **distritos}
    unid = {"_": "Dengue por código INEI (departamento y distrito). Generado por pipeline/fuentes/dengue.py.",
            "fuente": FUENTE, "corte": corte, "valores": valores}
    return dengue, unid


def ejecutar(estado: dict) -> dict:
    previo = leer_json(SALIDA) or {}
    try:
        cab = requests.head(URL, headers=UA, timeout=60, allow_redirects=True)
        modificado = cab.headers.get("Last-Modified", "")
        if modificado and modificado == previo.get("modificado") and UNIDADES.exists():
            return {"estado": "sin_cambios", "ultimo_dato": previo.get("corte")}
        r = requests.get(URL, headers=UA, timeout=180)
        r.raise_for_status()
    except requests.RequestException as e:
        if previo:
            dias = (dt.date.today() - dt.date.fromisoformat(previo["corte"])).days
            if dias > DIAS_MAX:
                raise ErrorFuente(f"el CDC no responde y el dato guardado tiene {dias} días") from e
            log("  CDC sin respuesta desde este equipo; se conserva el dato guardado")
            return {"estado": "sin_cambios", "ultimo_dato": previo.get("corte"), "aviso": "CDC sin respuesta desde este equipo"}
        raise ErrorFuente(f"CDC no responde: {e}") from e
    unidades = leer_json(DATOS / "geo" / "unidades.json")["unidades"]
    try:
        dengue, unid = leer(r.content.decode("utf-8", errors="replace"), unidades)
    except (StopIteration, KeyError, TypeError, ValueError) as e:
        raise ErrorValidacion(f"dengue: no pude leer la sala del CDC ({type(e).__name__}: {e}); ¿cambió la página?") from e
    dengue["modificado"] = modificado
    dengue["leido"] = ahora_utc()
    escribir_json(SALIDA, dengue)
    escribir_json(UNIDADES, unid, compacto=True)
    n = dengue["nacional"]
    log(f"  corte {dengue['corte']} (SE {dengue['semana']}): {n['casos']} casos, {n['fallecidos']} fallecidos; "
        f"{dengue['distritos_con_casos']} distritos, {len(dengue['sin_cruce'])} sin cruce")
    return {"estado": "ok", "ultimo_dato": dengue["corte"], "fuente": FUENTE}
