"""
Fuente: dengue en el Perú, de la Sala Situacional Diaria del CDC Perú
(Centro Nacional de Epidemiología, Prevención y Control de Enfermedades, MINSA).
    https://app7.dge.gob.pe/maps2/shiny_sala_diaria_web/?enf=dengue

Desde diciembre de 2026 la sala es una aplicación interactiva (R Shiny): la
página trae la fecha de corte y el resto llega por la misma conexión que usa el
navegador (WebSocket). Se piden cuatro salidas y se leen tal cual:
  - tabla por DIRIS/GERESA/DIRESA (casos, incidencia, fallecidos),
  - tabla por distrito,
  - gráfico nacional de casos por semana (2023 al año en curso),
  - pie de tabla (hora de corte).
No se calcula nada nuevo, salvo dos cosas que se rotulan como cálculo de ENSO Perú:
  - Lima: el CDC la separa en las 4 DIRIS de Lima Metropolitana y Lima Región; el
    departamento suma esas partes (casos y población que implica su incidencia).
  - el cruce de nombres de distrito con su código INEI (ver ALIAS).

Fallecidos: el CDC distingue «fallecido por dengue» y «en investigación». Por
departamento da los dos; por distrito solo la suma, y su letalidad usa la suma.
Aquí se guardan con nombres distintos para que la página no los confunda.

Se actualiza de lunes a viernes, salvo feriados. Primero se mira la fecha de
corte de la página (60 KB): si es la ya guardada, no se abre la conexión.

Escribe sitio/datos/salud/dengue.json (nacional, departamentos, curva semanal)
y sitio/datos/unidades/dengue.json (valores por código INEI, para el mapa).
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
import string
import time
import unicodedata

import requests

from comun import DATOS, ErrorFuente, ErrorValidacion, ahora_utc, escribir_json, leer_json, log

APP = "app7.dge.gob.pe/maps2/shiny_sala_diaria_web/"
URL = f"https://{APP}?enf=dengue"
SALIDAS = ["tab-tbl_dep", "tab-tbl_dis", "tab-fig_tendencia", "tab-foot_tbl_dep"]
ESQUEMA = 2          # sube cuando cambia lo que se guarda, para forzar una lectura nueva
SALIDA = DATOS / "salud" / "dengue.json"
UNIDADES = DATOS / "unidades" / "dengue.json"
UA = {"User-Agent": "Mozilla/5.0 (ensoperu; datos publicos)"}
DIAS_MAX = 7          # sin lectura nueva en más días (feriados largos incluidos), la fuente falla
FUENTE = "CDC Perú (MINSA), Sala Situacional Diaria de Dengue"

# Nombres del CDC que difieren del INEI: (departamento, provincia, distrito) normalizados
ALIAS_PROV = {("ica", "nazca"): "nasca"}
ALIAS_DIST = {"daniel alomias robles": "daniel alomia robles", "raymondi": "raimondi"}
ALIAS_TRIO = {("ica", "nasca", "nazca"): "nasca", ("apurimac", "grau", "mariscal gamarra"): "gamarra",
              ("junin", "huancayo", "san pedro de sano"): "sano"}


def _n(x) -> str:
    x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", x)).strip()


def _num(v):
    try:
        return float(str(v).strip()) if v not in (None, "", "NA") else None
    except ValueError:
        return None


def _corte(h: str) -> str | None:
    m = re.search(r"Corte diario:\s*(\d{2})-(\d{2})-(\d{4})", h)
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def pedir(salidas: list[str], espera: int = 150) -> dict:
    """Abre la sesión de la aplicación como lo hace el navegador y devuelve {salida: valor}."""
    try:
        import websocket
    except ImportError as e:
        raise ErrorFuente("falta la librería websocket-client (pip install -r requirements.txt)") from e
    al = lambda n, abc: "".join(random.choice(abc) for _ in range(n))
    url = (f"wss://{APP}__sockjs__/n={al(18, string.ascii_letters + string.digits)}/"
           f"{al(3, string.digits)}/{al(8, string.ascii_lowercase)}/websocket")
    datos = {"tab-sel_enf": "DENGUE", "tab-tabs_main": "Indicadores", "tab-pills_tendencias": "Tendencia general",
             "tab-pills_indicadores": "pill_dep", "tab-pills_matrices": "casos_sem", "tab-tend_modo": "SEMANAL",
             "tab-edad_tipo": "CASOS", "tab-run:shiny.action": 0, "tab-sel_dep": "TODOS", "tab-sel_prov": "TODAS",
             "tab-sel_dist": "TODOS", "tab-sel_ambito": "DEP",
             ".clientdata_pixelratio": 1, ".clientdata_url_protocol": "https:", ".clientdata_url_hostname": APP.split("/")[0],
             ".clientdata_url_port": "", ".clientdata_url_pathname": "/" + APP.split("/", 1)[1],
             ".clientdata_url_search": "?enf=dengue", ".clientdata_url_hash_initial": "", ".clientdata_url_hash": "",
             ".clientdata_singletons": ""}
    for q in salidas:      # la aplicación solo calcula lo que el navegador dice tener a la vista
        datos.update({f".clientdata_output_{q}_hidden": False, f".clientdata_output_{q}_width": 1059,
                      f".clientdata_output_{q}_height": 600})
    valores, fin, n = {}, time.time() + espera, 1
    try:
        ws = websocket.create_connection(url, timeout=40, header=[f"User-Agent: {UA['User-Agent']}"],
                                         origin="https://" + APP.split("/")[0])
        try:
            while time.time() < fin and not all(q in valores for q in salidas):
                t = ws.recv()
                if t == "o":
                    ws.send(json.dumps(["0#0|o|"]))
                    ws.send(json.dumps([f"{n:X}#0|m|" + json.dumps({"method": "init", "data": datos})]))
                    n += 1
                    continue
                if not t.startswith("a"):
                    continue
                for x in json.loads(t[1:]):
                    m = re.match(r"^([0-9A-F]+)#\d+\|m\|(.*)$", x, flags=re.S)
                    if not m:
                        continue
                    ws.send(json.dumps([f"ACK {int(m[1], 16) + 1:X}"]))
                    valores.update(json.loads(m[2]).get("values") or {})
        finally:
            ws.close()
    except (websocket.WebSocketException, OSError) as e:
        raise ErrorFuente(f"la sala del CDC no respondió: {type(e).__name__}: {e}") from e
    faltan = [q for q in salidas if q not in valores]
    if faltan:
        raise ErrorValidacion(f"dengue: la sala del CDC no entregó {', '.join(faltan)}; ¿cambió la aplicación?")
    return valores


def _tabla(w: dict) -> tuple[dict, dict]:
    """Datos y pies de columna de una tabla (reactable)."""
    a = w["x"]["tag"]["attribs"]
    return a["data"], {c["id"]: c.get("footer") for c in a.get("columns", [])}


def _serie(w: dict) -> dict:
    """Gráfico de casos por semana: {serie: [valor por semana]}."""
    return {se.get("name", ""): [_num(p["value"][1]) if isinstance(p, dict) else None for p in se.get("data", [])]
            for se in w["x"]["opts"].get("series", [])}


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


def leer(corte: str, v: dict, unidades: list[dict]) -> tuple[dict, dict]:
    dep, pie = _tabla(v["tab-tbl_dep"])
    dis, pie_dis = _tabla(v["tab-tbl_dis"])
    col = lambda t, pref: next(c for c in t if c.startswith(pref))
    ent = lambda x: int(float(str(x).replace(" ", "") or 0)) if x not in (None, "") else 0
    c_inv, c_den, c_tot = col(dep, "En investigaci"), col(dep, "Relacionados a dengue"), col(dep, "Total de fallecidos")
    nacional = {"casos": ent(pie[col(dep, "Total de casos")]), "confirmados": ent(pie["Confirmados"]), "probables": ent(pie["Probables"]),
                "fallecidos": ent(pie[c_den]), "fallecidos_investigacion": ent(pie[c_inv])}
    hora = re.search(r"Hora de corte:\s*(\d{2}:\d{2})", str(v.get("tab-foot_tbl_dep", "")))

    # Departamentos (Lima = DIRIS de Lima Metropolitana + Lima Región)
    regiones = {_n(u["nombre"]): u for u in unidades if u["nivel"] == "region"}
    deps, lima = {}, []
    for i, nombre in enumerate(dep["Unidad"]):
        nb = _n(nombre)
        fila = {"casos": ent(dep[col(dep, "Total de casos")][i]), "confirmados": ent(dep["Confirmados"][i]),
                "probables": ent(dep["Probables"][i]), "incidencia": _num(dep[col(dep, "Incidencia")][i]),
                "fallecidos": ent(dep[c_den][i]), "fallecidos_investigacion": ent(dep[c_inv][i]),
                "fallecidos_total": ent(dep[c_tot][i]), "letalidad": _num(dep[col(dep, "Letalidad")][i])}
        if nb.startswith("diris lima") or nb.startswith("lima regi"):
            lima.append(fila)
        elif nb in regiones:
            deps[regiones[nb]["id"]] = {"nombre": regiones[nb]["nombre"], **fila}
    if lima:
        pob = sum(f["casos"] * 1e5 / f["incidencia"] for f in lima if f["incidencia"])
        suma = {k: sum(f[k] for f in lima) for k in ("casos", "confirmados", "probables", "fallecidos", "fallecidos_investigacion", "fallecidos_total")}
        deps[regiones["lima"]["id"]] = {"nombre": regiones["lima"]["nombre"], **suma, "incidencia": round(suma["casos"] / pob * 1e5, 2) if pob else None,
                                        "letalidad": round(suma["fallecidos_total"] / suma["casos"] * 100, 2) if suma["casos"] else None,
                                        "suma_lima": True}
    if len(deps) < 20:
        raise ErrorValidacion(f"dengue: solo crucé {len(deps)} departamentos")
    for rot, total in (("casos", "casos"), ("fallecidos", "fallecidos")):
        suma = sum(f[rot] for f in deps.values())
        if abs(suma - nacional[total]) > 0.02 * max(nacional[total], 50):
            raise ErrorValidacion(f"dengue: la suma de {rot} por departamento ({suma}) no cuadra con el total nacional ({nacional[total]})")

    # Distritos con casos, por código INEI. «fallecidos_total» = por dengue + en investigación (así lo da el CDC)
    dd = {(_n(u.get("region_nombre")), _n(u.get("provincia_nombre")), _n(u["nombre"])): u["id"] for u in unidades if u["nivel"] == "distrito"}
    distritos, sin_cruce = {}, []
    for i in range(len(dis["Distrito"])):
        d_, p_, x_ = _n(dis["Departamento"][i]), _n(dis["Provincia"][i]), _n(dis["Distrito"][i])
        p_ = ALIAS_PROV.get((d_, p_), p_)
        x_ = ALIAS_DIST.get(x_, x_)
        x_ = ALIAS_TRIO.get((d_, p_, x_), x_)
        uid = dd.get((d_, p_, x_))
        if not uid:
            lugar = re.sub(r" (De|Del|La|Las|Los|El|Y) ", lambda mm: mm[0].lower(),
                           f"{dis['Distrito'][i]} ({dis['Provincia'][i]}, {dis['Departamento'][i]})".replace("*", "").title())
            sin_cruce.append(f"{lugar}: {ent(dis[col(dis, 'Casos')][i])} casos")
            continue
        distritos[uid] = {"casos": ent(dis[col(dis, "Casos")][i]), "incidencia": _num(dis[col(dis, "Incidencia")][i]),
                          "fallecidos_total": ent(dis[col(dis, "Fallecidos")][i])}
    casos_dis = sum(ent(x) for x in dis[col(dis, "Casos")])
    if abs(casos_dis - nacional["casos"]) > 0.02 * nacional["casos"]:
        raise ErrorValidacion(f"dengue: la suma de distritos ({casos_dis}) no cuadra con el total nacional ({nacional['casos']})")

    sem_nac = _semanal(_serie(v["tab-fig_tendencia"]))
    semana = max((i + 1 for i, x in enumerate(sem_nac.get(corte[:4], [])) if x), default=None)
    dengue = {"_": "Generado por pipeline/fuentes/dengue.py desde la sala diaria del CDC Perú. No editar a mano.",
              "esquema": ESQUEMA, "fuente": FUENTE, "url": URL, "corte": corte, "hora_corte": hora[1] if hora else None,
              "semana": semana, "anio": int(corte[:4]), "nacional": nacional, "semanal": sem_nac, "departamentos": deps,
              "distritos_con_casos": len(distritos), "sin_cruce": sin_cruce}
    valores = {**{k: {"casos": f["casos"], "incidencia": f["incidencia"], "fallecidos_total": f["fallecidos_total"]} for k, f in deps.items()}, **distritos}
    unid = {"_": "Dengue por código INEI (departamento y distrito). fallecidos_total = por dengue + en investigación. Generado por pipeline/fuentes/dengue.py.",
            "fuente": FUENTE, "corte": corte, "valores": valores}
    return dengue, unid


def ejecutar(estado: dict) -> dict:
    previo = leer_json(SALIDA) or {}

    def sin_red(e: Exception) -> dict:
        if previo:
            dias = (dt.date.today() - dt.date.fromisoformat(previo["corte"])).days
            if dias > DIAS_MAX:
                raise ErrorFuente(f"el CDC no responde y el dato guardado tiene {dias} días") from e
            log("  CDC sin respuesta desde este equipo; se conserva el dato guardado")
            return {"estado": "sin_cambios", "ultimo_dato": previo.get("corte"), "aviso": "CDC sin respuesta desde este equipo"}
        raise ErrorFuente(f"CDC no responde: {e}") from e

    try:
        r = requests.get(URL, headers=UA, timeout=90)
        r.raise_for_status()
    except requests.RequestException as e:
        return sin_red(e)
    corte = _corte(r.content.decode("utf-8", errors="replace"))
    if not corte:
        raise ErrorValidacion("dengue: no encontré la fecha de corte; ¿cambió la página del CDC?")
    if corte == previo.get("corte") and previo.get("esquema") == ESQUEMA and UNIDADES.exists():
        return {"estado": "sin_cambios", "ultimo_dato": corte}
    try:
        v = pedir(SALIDAS)
    except ErrorFuente as e:
        return sin_red(e)
    unidades = leer_json(DATOS / "geo" / "unidades.json")["unidades"]
    try:
        dengue, unid = leer(corte, v, unidades)
    except (StopIteration, KeyError, TypeError, ValueError) as e:
        raise ErrorValidacion(f"dengue: no pude leer la sala del CDC ({type(e).__name__}: {e}); ¿cambió la aplicación?") from e
    dengue["leido"] = ahora_utc()
    escribir_json(SALIDA, dengue)
    escribir_json(UNIDADES, unid, compacto=True)
    n = dengue["nacional"]
    log(f"  corte {dengue['corte']} (SE {dengue['semana']}): {n['casos']} casos, {n['fallecidos']} fallecidos por dengue y "
        f"{n['fallecidos_investigacion']} en investigación; {dengue['distritos_con_casos']} distritos, {len(dengue['sin_cruce'])} sin cruce")
    return {"estado": "ok", "ultimo_dato": dengue["corte"], "fuente": FUENTE}
