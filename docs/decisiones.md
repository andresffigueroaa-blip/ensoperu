# Decisiones técnicas

Registro de por qué las cosas están como están. Una entrada por decisión,
con fecha. Si cambias una de estas, agrega una entrada nueva en vez de
borrar la vieja.

---

### 2026-10-01 · Estructura en tres zonas: `sitio/`, `catalogo/`, `pipeline/`

**Qué:** `sitio/` es lo único que se publica; `sitio/datos/` lo escribe solo
el pipeline; `catalogo/` (YAML) es lo único que edita el equipo a mano.

**Por qué:** antes `data/` mezclaba archivos editados a mano con archivos
generados, y un cambio humano podía ser pisado por el pipeline. El catálogo
en YAML permite comentarios para quien no programa, y el pipeline lo valida
antes de publicar: un error de tipeo se detecta en vez de romper la página.

### 2026-10-01 · OISST: archivo anual de PSL, no OPeNDAP ni NCEI

**Qué:** se descarga `sst.day.anom.<año>.nc` de `downloads.psl.noaa.gov`
(~400 MB por año) y se guarda solo el promedio por caja en un CSV.

**Por qué:**
- Es el mismo producto que usa el notebook del equipo, así los números coinciden.
- La anomalía de PSL es respecto de **1991-2020**; la de NCEI/ERDDAP es
  respecto de 1971-2000. No se pueden mezclar.
- OPeNDAP de PSL se probó y no respondió en más de 7 minutos: no es confiable
  para una corrida diaria.
- Antes de descargar se consulta la fecha de modificación (`Last-Modified`):
  si NOAA no cambió el archivo, no se baja.
- Se revisan el año en curso y el anterior, porque NOAA reemplaza los datos
  preliminares por los definitivos unas dos semanas después.

### 2026-10-01 · Promedio por caja ponderado por coseno de la latitud

**Qué:** el índice de cada caja Niño pondera cada celda por cos(lat).

**Por qué:** es la práctica estándar (el área de una celda de 0,25° se achica
con la latitud). Dentro de ±10° la diferencia con el promedio simple del
notebook es de centésimas de °C.

### 2026-10-01 · Niño 4 desde 160°E

**Qué:** el recuadro Niño 4 del mapa iba de 160°W a 150°W (10° de ancho).
Se corrigió a 160°E a 150°W (50°), la definición del CPC. Las cajas se leen
de `catalogo/cajas_nino.yaml`, la misma fuente que usa el cálculo.

### 2026-10-01 · Orquestador en Python plano, sin Prefect

**Qué:** `pipeline/run.py` corre los pasos en orden, cada uno en su
`try/except`, y registra el resultado en `_meta.json`.

**Por qué:** con unas seis fuentes y una corrida diaria, Prefect agrega un
servidor, una base de datos y conceptos nuevos que dos personas no van a
mantener. GitHub Actions ya da programación, historial, reintentos manuales
y correo en caso de fallo.

### 2026-10-01 · Los datos generados se guardan en el repo

**Qué:** cada corrida hace commit de `sitio/datos/` si algo cambió.

**Por qué:** son pocos KB al día; el historial de git queda como archivo
auditable de qué se publicó y cuándo (útil para el campo `entradas` de los
análisis de IA), y si una fuente falla, el último dato bueno ya está en el
repo. Los rásters pesados de la Fase 2 **no** van al repo: van a Cloudflare R2.

### 2026-10-01 · Titular y colores de magnitud fuera de los datos

**Qué:** el titular de la portada se deduce de la anomalía Niño 1+2 (≥ +0,5:
"más caliente"; ≤ −0,5: "más frío"; si no, "cerca de lo normal"). Los colores
de las magnitudes del ENFEN pasaron de `estado.json` a `app.js`.

**Por qué:** el titular estaba escrito a mano y habría sido falso con La Niña.
Los colores son decisión de diseño, no dato: si los escribe el pipeline, el
equipo de datos pisa al de diseño.

### 2026-10-12 · RONI se lee de la tabla HTML del CPC

**Qué:** el CPC publica el ONI como texto plano, pero el RONI solo como
tabla HTML (`/products/analysis_monitoring/enso/roni/`). `fuentes/cpc.py`
quita las etiquetas y lee cada año seguido de sus 12 valores.

**Por qué:** no existe archivo de texto para el RONI. Si el CPC cambia la
tabla, la lectura falla de forma visible (menos de 100 valores) y la página
conserva el último CSV bueno.

### 2026-10-12 · ICEN desde el IGP, versión oficial

**Qué:** `http://met.igp.gob.pe/datos/ICEN.txt`, la versión que sigue la
Nota Técnica ENFEN 2024 (trimestre móvil de la anomalía ERSST en Niño 1+2).
Los otros archivos del IGP (ICEN_81_10, ICEN_91_20, ICENr) usan otras
climatologías y no se mezclan.

### 2026-10-12 · TSM costera por región: franja de 110 km

**Qué:** para cada departamento con litoral, la anomalía OISST se promedia
sobre las celdas marinas cuyo vértice de polígono más cercano pertenece a
ese departamento y está a menos de 1° (~110 km). Los vértices salen de
`sitio/datos/geo/litoral.json` (lo genera `herramientas/build_geo.py`).

**Por qué:** es simple, no necesita librerías geoespaciales y se puede
explicar en una frase. La anchura de 110 km cubre la plataforma y la zona de
pesca artesanal. Para los meses de pronóstico la capa queda sin dato hasta
que entre el pronóstico estacional: mejor "sin dato" que un valor inventado.

### 2026-10-12 · Campo de TSM como imagen en la misma proyección

**Qué:** `productos/mapa_tsm.py` dibuja el campo del último día (150°E a
65°W, 25°S a 15°N) con matplotlib, en la misma proyección Mercator de
`build_geo.py` y con la misma escala de colores de `app.js`. El navegador
solo coloca la imagen (`<image>`) en las coordenadas que indica
`campos/tsm_anom.json`.

**Por qué:** da un mapa real hoy, sin MapLibre ni servidor. Cuando llegue el
bloque 6 la misma imagen se puede servir como ráster georreferenciado.

### 2026-10-12 · Meses del selector generados, no escritos a mano

**Qué:** `catalogo/meses.yaml` solo indica el horizonte (6). El pipeline
genera "Ahora" más los próximos seis meses a partir del mes actual.

**Por qué:** la lista a mano quedaba vieja (en octubre todavía decía enero a
abril). El pronóstico estacional llega a 6 meses; no tiene sentido más.

**Peso en el repo:** la imagen pesa ~150 KB y cambia a diario, unos 50 MB
al año en el historial de git. Aceptable por ahora; si estorba, en el
bloque 13 los campos pasan a Cloudflare R2 y el repo guarda solo el JSON.

### 2026-10-12 · IA: piloto con Gemini, proveedor intercambiable

**Qué:** el generador de análisis (`productos/analisis_ia.py`) habla con el
modelo a través de `ia/proveedores.py`, donde cada proveedor es una clase
con `disponible()` y `generar()`. El piloto es Gemini (`gemini-2.5-flash`,
nivel gratuito de Google AI Studio, clave `GEMINI_API_KEY` en *Secrets*).
Claude ya está implementado; cambiar es editar `catalogo/ia.yaml`.

**Por qué:** el equipo decidió no gastar nada por ahora. Se intentó primero
GitHub Models (gratis con el token del propio Actions), pero GitHub lo
retiró el 30 de julio de 2026: su API respondía "OK" en texto plano a todo.
El proveedor como pieza intercambiable es justamente lo que permitió cambiar
en minutos.

### 2026-10-12 · Los textos de IA nacen en borrador

**Qué:** `ia.yaml: modo: borrador` escribe los análisis en
`sitio/datos/analisis/_borrador/`, carpeta que la página no lee. Cuando el
equipo revise los textos en GitHub, cambia a `modo: publicar`.

**Por qué:** es un servicio público; el primer lote de textos redactados por
un modelo lo tienen que leer meteorólogos antes de que lo vea la gente. La
validación automática (números presentes en las entradas, forma del JSON)
atrapa invenciones de cifras, no errores de criterio.

### 2026-10-12 · Un análisis por región y periodo, no por mes

**Qué:** se generan dos textos por región: "ahora" (observado) y
"temporada" (el periodo que cubre el ENFEN con sus probabilidades). El de
temporada se escribe en cada mes del selector.

**Por qué:** las entradas son las mismas para todos los meses futuros
(no hay pronóstico mensual todavía); generar 6 textos distintos con los
mismos datos sería inventar diferencias. Cuando entre el pronóstico
estacional por mes (bloque 5), cada mes tendrá sus propias entradas.

### 2026-10-12 · Dónde se guarda cada cosa

**Qué:** tres lugares, según el tamaño y quién lo usa.

| Qué | Dónde | Límite gratuito |
|---|---|---|
| Código, catálogo, JSON y CSV pequeños (< 5 MB), imagen diaria del campo | GitHub (este repo) | repo hasta ~1 GB; Pages hasta 1 GB y 100 GB/mes de tráfico |
| Datos pesados: CHIRPS, rásters, NetCDF, PMTiles de provincias y cuencas, histórico OISST completo | Cloudflare R2, bucket `ensoperu-datos`, lectura pública | 10 GB y sin cobro por descarga (egreso) |
| Documentos del equipo: bibliografía, PDF del ENFEN, borradores de texto | Google Drive compartido | el de la cuenta |

GitHub Actions escribe en R2 con la API S3 (dos secretos: `R2_ACCESS_KEY_ID`
y `R2_SECRET_ACCESS_KEY`); el servidor propio, con `rclone`. La página lee R2
por URL pública. No hay base de datos con servidor: la "base de datos" son
archivos CSV y Parquet con su catálogo; si hace falta consultar, DuckDB lee
Parquet directamente desde R2.

**Por qué:** R2 es el único almacén gratuito que no cobra por descarga, que
es lo que dispara costos en un sitio público. Mantener el repo liviano
protege la publicación diaria. Drive evita obligar a quien no programa a
pasar por git. Se activa cuando entre el primer dato pesado (bloque 7).

### 2026-10-12 · Vista Monitoreo: solo datos, sin interpretación

**Qué:** una vista aparte con las series tal cual salen del pipeline (OISST
diario por caja Niño, TSM costera por región, ICEN/ONI/RONI mensuales), un
selector de período y la tabla de archivos abiertos para descargar. Los CSV
se leen directo en el navegador (decenas de KB).

**Por qué:** separa el dato del texto interpretado (portada y mapa), permite
auditar lo que la IA recibió, y cumple el pedido de "dashboards puros".

### 2026-10-15 · Mapa interactivo con MapLibre GL, sin servidor

**Qué:** `sitio/assets/mapa.js` reemplaza el mapa SVG. Mapa base oscuro de
OpenFreeMap (sin clave), relieve sombreado de los mosaicos Terrarium de AWS,
el campo de TSM como imagen georreferenciada (`tsm_anom_ml.png`, recortado
en 180°W), coropletas por región, provincia y distrito desde GeoJSON
simplificados (59, 194 y 696 KB), puntos de OpenStreetMap con íconos
dibujados en SVG y focos de calor como mapa de calor de lejos y puntos de
cerca.

**Por qué:** el pedido es un mapa que invite a entrar y que sirva para
decidir por provincia o distrito; eso exige zoom, relieve y miles de puntos,
que el SVG no aguanta. MapLibre es libre y va por CDN: sigue sin npm ni
compilación. Los GeoJSON caben en el repo; si crecen (cuencas, centros
poblados) pasan a PMTiles en R2.

### 2026-10-15 · Fuente de límites: juaneladio/peru-geojson, con reparaciones

**Qué:** los límites INEI simplificados de ese repositorio. Se fusionan
unidades partidas con el mismo código (Piura 2001 venía como "PIURA" y
"PUIRA"; Víctor Fajardo 0510), los nombres de provincias y regiones salen de
la tabla de distritos, y 8 distritos sin geometría se omiten (Amantaní, El
Parco, La Punta, Santa Anita, Goyllarisquizga, Acopampa, Trita, Bellavista
de Sullana).

**Por qué:** es lo mejor disponible sin clave hoy. Tiene 1834 distritos y el
Perú tiene ~1890: se reemplaza cuando el equipo consiga los límites vigentes
del INEI (tarea de Durand y Quintana).

### 2026-10-15 · Lugares desde OpenStreetMap (Overpass), con límites claros

**Qué:** presas, embalses con nombre, lagunas con nombre y glaciares desde
OpenStreetMap, ubicados en su distrito por código INEI. Licencia ODbL,
atribución "© colaboradores de OpenStreetMap" en el mapa.

**Por qué:** es el único inventario gratuito y descargable hoy. Es
colaborativo, no oficial: la ficha lo dice y los inventarios de la ANA
(lagunas, presas) y del INAIGEM (glaciares) lo reemplazarán.

### 2026-10-15 · Lluvia a 16 días de Open-Meteo e incendios de NASA FIRMS

**Qué:** Open-Meteo (sin clave, uso no comercial) da lluvia diaria a 16 días
por punto; se promedian hasta 5 puntos dentro de cada región y provincia. NASA
FIRMS da los focos VIIRS de 7 días de Sudamérica en un CSV público.

**Por qué:** dan "qué viene" y "qué pasa ahora" sin costo ni cuenta. Ninguno
es fuente oficial peruana: la página remite al SENAMHI para avisos y aclara
que un foco de calor no siempre es un incendio forestal. Open-Meteo se
consulta como máximo cada 6 horas para respetar su nivel gratuito.

### 2026-10-15 · Niveles de atención por amenaza, con la regla a la vista

**Qué:** `catalogo/atencion.yaml` define cortes para mar cálido (anomalía
costera), incendios (focos en 7 días) y lluvia próxima (días con más de
20 mm). La ficha muestra el nivel con la regla que lo produjo.

**Por qué:** una persona necesita una lectura rápida, pero un índice que
mezcle amenazas sería opaco y discutible. Un nivel por amenaza y la regla
visible es auditable y lo puede afinar el equipo sin tocar código. El de
lluvia es provisional hasta tener la normal climática de cada lugar.

### 2026-10-15 · Umbrales del ICEN: solo los verificados

**Qué:** en la gráfica histórica se dibuja únicamente el umbral de condición
cálida débil (ICEN >= +0,5), confirmado en el Comunicado Oficial ENFEN
N° 07-2026 que cita la Nota Técnica 01-2024. Los demás cortes de la nota
(moderada, fuerte, La Niña) no se dibujan hasta leer el PDF original.

**Por qué:** antes había cortes escritos de memoria. Preferible mostrar menos
a mostrar algo que el ENFEN no dice.

**Peso en el repo:** `campos/incendios.geojson` (~550 KB) cambia entero cada día, unos 200 MB al año en el historial. Se tolera hasta que exista el bucket R2 (bloque 7); entonces los focos diarios van a R2 y el repo guarda solo los conteos por unidad.

## 2026-11-04 · Robot horario y figuras del mapa

- **Cada hora, pero cada fuente a su ritmo.** El robot corre cada hora; `HORAS_ENTRE_LECTURAS` en `run.py` evita pedir cada hora lo que cambia cada 6 h o más, y respeta el límite de 10 000 consultas diarias de Open-Meteo. Actualizar no vuelve más nuevo un dato que la fuente publica una vez al día.
- **Robot local para SENAMHI y ENFEN.** No responden desde GitHub. `pipeline/herramientas/robot_local.py` corre en una PC del equipo, en un clon propio que nunca toca la carpeta de trabajo. Si la PC está apagada no corre, y la portada avisa del atraso.
- **Ficha de cada figura.** Lo fijo sale de `geo/lugares.geojson`; clima y caudal se piden en vivo a Open-Meteo solo para el punto abierto. Estaciones: 980 de la red pública del SENAMHI. Cumbres: sobre 4000 m o con artículo.
- **Wikipedia solo si OpenStreetMap enlaza el artículo.** Buscar por nombre traería homónimos ("Laguna Negra") y diría algo falso del lugar.
- **Noticias con imagen.** Canales RSS de los medios, filtrados por tema. Las imágenes se muestran desde el servidor del medio, con enlace a la nota; sin imagen, un dibujo por tema.

## 2026-12-29 · Dos fuentes oficiales cambiaron de sitio; avisos por distrito; fuente y fecha en la ficha

Auditoría de la ficha de región, provincia y distrito (cotejo contra las fuentes en vivo en 8 distritos). Los valores coinciden; se encontraron lecturas detenidas y datos sin fuente visible.

- **Avisos del SENAMHI.** El SENAMHI mudó sus avisos al Observatorio (`observatorio.senamhi.gob.pe`), que los toma de `servicios.senamhi.gob.pe/api`. La página vieja redirige y el lector falló desde el 29-nov. `pipeline/fuentes/senamhi.py` lee ahora la lista de avisos, su texto y **la lista oficial de distritos de cada aviso con su nivel** (un archivo por día del aviso). Con eso, cada región, provincia y distrito recibe el nivel que el SENAMHI le asigna (el más alto de sus distritos y de los días del aviso), no el nivel máximo del aviso ni una zona deducida del texto. Si un aviso no trae la lista, se usa el texto como antes y se marca `distritos_oficiales: false`. Un aviso «Finalizado» ya no se muestra aunque su fecha de fin sea hoy.
- **Capa «Avisos de lluvia».** Ahora por región, provincia y distrito (`unidades/aviso.json`, que escribe `panorama.py`). Regla: el aviso vigente de mayor nivel; si ninguno empezó, el próximo de mayor nivel.
- **Tipo de aviso.** «Incremento de temperatura nocturna» se clasificaba como frío; es calor.
- **Dengue.** El CDC cambió la sala diaria por una aplicación interactiva (R Shiny) en `app7.dge.gob.pe/maps2/shiny_sala_diaria_web/`; la dirección vieja redirige y el dato quedó en el corte del 10-dic. `dengue.py` mira la fecha de corte en la página y, si cambió, pide las tablas por la misma conexión que usa el navegador (WebSocket; nueva dependencia `websocket-client`). Controles: suma de departamentos y de distritos contra el total nacional. La suma de Lima coincide con la que el CDC da por departamento en su tabla semanal.
- **Fallecidos por dengue.** Las columnas de «fallecidos» del CDC por departamento y distrito suman *fallecidos por dengue* y *en investigación*, y su letalidad usa esa suma. Antes la página los mostraba como «fallecidos» a secas. Ahora: por departamento, las dos columnas separadas; por distrito, «fallecidos (por dengue o en investigación)», que es lo único que da el CDC.
- **Distritos nuevos.** Santa Rosa de Loreto (creado en 2025) no está en los límites del mapa: sus casos están en los totales y la página lo dice.
- **Datos atrasados.** Si la última lectura de avisos tiene más de 36 h, las fichas lo dicen en vez de mostrar «0 avisos». Lo que reporta el Estado en la ficha (CENEPRED, quebradas, emergencias, preparación, cortes de agua) lleva la fecha de su lectura y la marca «lectura atrasada». El dengue avisa si el corte tiene más de 7 días.
- **Fuente y fecha en «Ahora».** Mar, focos, lluvia, temperatura y ola llevan su fuente y fecha. «Temperatura máxima» pasa a «máxima media» (es el promedio de las máximas diarias en puntos de la provincia). La población cita al INEI.
- **ENFEN.** El titular del comunicado en dos líneas se leía cortado; ahora se unen las líneas en mayúsculas.
- **Pendiente (decisión del autor).** Lluvia de 1982-83 según MERRA-2 (no es fiable para ese año); distrito de glaciares y lagunas asignado por cercanía y no por polígono; zona única por región (distritos de sierra en regiones «de costa»); cita del escenario del CENEPRED (su servicio ya pide credenciales).

## 2026-12-10 · Dengue: sala diaria del CDC Perú

- **Fuente.** `pipeline/fuentes/dengue.py` lee la Sala Situacional Diaria de Dengue del CDC Perú (MINSA), `app7.dge.gob.pe/maps2/sala_diaria_dengue.html`, que se actualiza de lunes a viernes. Los datos van dentro de la página (gráficos y tablas en JSON); los widgets se reconocen por sus columnas y títulos, no por su id, que cambia en cada versión.
- **Por qué no datos abiertos.** El conjunto de vigilancia de dengue de datosabiertos.gob.pe responde 418 a programas automáticos. No se fuerza: la sala diaria es pública y más reciente.
- **Frecuencia.** Se consulta cada 3 h, primero con un HEAD: si `Last-Modified` no cambió, no se descarga la página (unos 11 MB comprimida). La corre el robot local (desde el Perú) y también Actions; si la red falla se conserva lo último hasta 7 días.
- **Lima.** El CDC publica por separado las cuatro DIRIS de Lima Metropolitana y Lima Región. ENSO Perú las suma para el departamento de Lima y lo marca con *; la población sale de casos ÷ incidencia de cada parte. La curva semanal de Lima es la de Lima Metropolitana.
- **Controles.** Al menos 20 departamentos y la suma de departamentos dentro del 2 % del total nacional; si no, la lectura falla y queda la anterior. Distritos: cruce por departamento, provincia y distrito con alias para nombres distintos (Nazca/Nasca, Raymondi/Raimondi, Alomías/Alomía).
- **Alcance.** Se muestran los datos como los publica el CDC (casos confirmados y probables, incidencia, fallecidos). La página no atribuye casos a El Niño; lo dice en pantalla.

## 2026-11-09 · Auditoría de trazabilidad: cada cifra con su documento

Regla: toda cifra o afirmación visible lleva fuente, fecha del dato y enlace; lo que calcula la página se rotula «cálculo ENSO Perú» con su regla; lo propio no se presenta como oficial. Tres auditores independientes cotejaron contra las fuentes en vivo (ENFEN, IGP, DHN, SENAMHI, ANA, CENEPRED, CPC, JMA, PSL coinciden; las 144 celdas de probabilidad del ENFEN coinciden con sus figuras).

- **«Lo más importante hoy» y el boletín**: cada frase es `{t, fuente, fecha, url}` (panorama.py) y se pinta con su cita; impresa, muestra la dirección del enlace. El boletín dice la fecha y hora absolutas de los datos, no «hace 2 horas».
- **Avisos**: «descenso de temperatura» era calor y «viento… friaje» era frío (orden del patrón); la «selva centro» caía en Amazonas y Loreto. La tabla muestra el número y el enlace del aviso.
- **Nivel de lluvia**: ya no se sube con el aviso del SENAMHI (mezclaba criterio propio con dato oficial). Los niveles se rotulan «criterio propio de ENSO Perú, no oficial»; los días sobre 20 mm se cuentan en cualquiera de los 3 puntos y no son la categoría del SENAMHI.
- **Mar**: la portada dice que es cálculo con NOAA OISST y muestra al lado el valor oficial semanal del CPC; nuestra serie de Niño 3.4 queda +0,1 a +0,2 °C sobre el CPC (climatología diaria de PSL frente a la semanal del CPC) y la verificación ahora publica ese sesgo con signo. La DHN usa OSTIA, otra climatología: se aclara.
- **Rótulos**: CENEPRED «habitantes en esos distritos, suma de escenarios»; estado de emergencia con su decreto y peligro (hoy es déficit hídrico, no lluvias); SUNASS con su regla de conteo; ríos como cálculo con lecturas de ANA y SENAMHI; GloFAS con percentil anual; IGP sin fecha de emisión dice cuándo se consultó; OMM con su mes; galería con enlace al original; ficha de lugar «según modelos»; Wikipedia con licencia CC BY-SA y «no es fuente oficial».
- **Escenario del CENEPRED vencido**: la página lo descarta aunque el robot se detenga; en Actions, un bloque «solo desde el Perú» de más de 36 h queda marcado como atrasado.
- **Textos a mano con su artículo**: recarga y descarga (Meinen y McPhaden 2000), norte húmedo y sur seco solo en Niños fuertes (Lavado y Espinoza 2014), glaciares (Rabatel et al. 2013); temas Norte y Sur del mapa citan textual el comunicado vigente del ENFEN; índice de alisios (no «viento zonal»); ICEN débil «mayor que 0,5» (NT 01-2024). Estudios: autor y año del IGP 2017, URL del informe ENFEN 2017, sin «20 cordilleras» no verificado; antecedentes con la cita propia de los US$ 3500 millones (CAF).
- **Noticias**: fuera publirreportajes y contenido de marca, deportes, relleno de EE. UU., posts de Facebook, la página fija de la ONU y el almanaque; el ámbito sale del titular (Ecuador o Florida ya no son «nacional»); de fuera del Perú solo entran las que nombran El Niño.
- La tabla de plantillas (sin fuentes) ya no se descarga en la página: solo la usa el borrador de la IA.

Pendiente: fecha propia del reporte de la ANA (`RPT_PERIODO`), mes de inicialización de SEAS5, RONI con 2 decimales, MEI rotulado bimestral, GloFAS frente al percentil del mes, «Quiénes somos» (lo decide el equipo).

## 2026-11-06 · Auditoría independiente (datos, comunicación de riesgo, interfaz)

Tres revisores sin acceso a mis supuestos. La parte visual (tercer informe), corregida:
- **Escala del mar centrada en 0.** Tenía el blanco en +2 °C (mapa) y +1 °C (portada e imagen del mar): +0,5 a +1 °C, ya El Niño, se veía azul, como si fuera frío.
- **Menú en celular** en varias filas (antes solo se veían 4 de 11 pestañas); **gráficos al tamaño real** (en celular los rótulos medían 3 px); **Comparar** cabe en la pantalla; **leyenda flotante** sobre el mapa; el texto de ayuda habla de la capa elegida.
- **Capa de avisos solo de lluvia**: el de calor pintaba de rojo toda la costa y la sierra.
- Colores de gráficos según tema claro u oscuro; rótulos del eje X sin cortarse; series diarias del mar hasta 3 años (con «Todo» se pegaban años sueltos).
 Lo verificado contra la fuente y correcto: temperatura del mar (CPC y Marina), ICEN, ONI, RONI, alerta y probabilidades del ENFEN N° 19, avisos del SENAMHI, caudales y umbrales de la ANA, escenario del CENEPRED, emergencias del COEN, focos FIRMS.

Corregido:
- **Retirado el SPI** del mapa, fichas, tabla, Comparar y boletín: un solo punto de reanálisis de ~50 km por unidad; frente al SPI-3 del SENAMHI, correlación de 0,3 y sesgo a seco (42 provincias en sequía frente a 24). El archivo se sigue generando, sin mostrarse.
- **Retirada la capa «lluvia frente a lo normal»**: pronóstico de modelos frente a la normal de otra fuente; daba más lluvia de lo normal en 127 de 142 provincias, contra el ENFEN. En su lugar, la tendencia estacional (comparada con su propia historia).
- **Ríos**: sin lectura en 30 h ya no es «normal» (estado «sin lectura reciente»); el nivel bajo es un estado propio; «sin estación» en gris; la crecida y el nivel bajo se cuentan aparte. GloFAS se presenta como modelo, no comparable con la medición de la ANA.
- **Avisos**: cada región muestra el tipo de peligro (calor, lluvia, viento) y si el aviso aún no empieza; se reconocen zonas como «costa centro y sur». Si hay aviso de lluvia, el nivel de lluvia del modelo no puede decir «bajo».
- **Días de lluvia fuerte**: el punto más lluvioso, no el promedio (salían fracciones).
- **Cortes de agua**: solo en curso y uno por empresa y distrito (antes 246 cortes y 1,36 millones de conexiones; ahora 66 y 494 mil).
- **CENEPRED**: fuera los escenarios de avisos cancelados; «Sin escenario» en lugar de 0.
- **IGP**: su probabilidad de El Niño fuerte se rotula como modelo experimental, no oficial.
- **Noticias**: tema obligatorio y sin casi duplicados.
- **Análisis con IA**: usaba una estructura de probabilidades que ya no existía; habría fallado al poner la clave.

## 2026-11-06 · SPI con su límite, y el sur con la tendencia de la temporada

- **El SPI-3 publicado era de julio a septiembre**, temporada seca: en zonas áridas unos milímetros de más daban valores extremos (Nazca +1,8) y se presentaba como sequía actual. Ahora no se muestra donde lo normal de esos tres meses es menor de 30 mm (la OMM advierte que el SPI no es fiable en zonas y temporadas secas) y se rotula «Lluvia pasada» con su período.
- **El tema «Sur» usaba ese dato.** Pasa a la tendencia estacional del modelo europeo, que se compara contra su propia historia y coincide con el ENFEN.
- **«Lluvia próxima frente a lo normal» mezcla dos fuentes** (pronóstico Open-Meteo, normal NASA POWER): queda como aproximada, con su advertencia.
- **Focos por día**: el día en curso está incompleto y aparentaba una caída; se excluye. Se anota el cambio de satélite del 2 de noviembre.
- Eje vertical de los gráficos: el paso se calcula para cualquier escala (con más de 1000 focos salían 130 marcas encimadas).

## 2026-11-06 · Ríos de la ANA y capas oficiales de agua

- Datos entregados por el equipo (DATA_INGRESO, 6-nov): ríos y quebradas y cuencas de la ANA, inventario 2020 del INAIGEM (glaciares y lagunas glaciares), lagunas de la ANA, población del censo 2025 y centros poblados. `herramientas/build_hidro.py` los convierte; se corre a mano con geopandas.
- **Seguimiento por río, no por tramo.** La ANA parte cada río en tramos; se agrupan por nombre y cuenca (780 ríos de 1154 tramos).
- **Estaciones asociadas por nombre y cercanía** (ANA y SENAMHI a menos de 3 km del cauce; GloFAS hasta 8 km si coincide el nombre). 105 ríos quedan con estaciones; el resto se dibuja gris: no hay medición para seguirlo.
- **Estado con regla visible** (productos/rios_monitoreo.py). El nivel bajo va aparte: un aviso por descenso, o en un río cuya estación de la ANA usa umbrales de estiaje, no es crecida.
- **Historial** diario por estación (ANA) y por río, para ver la evolución desde el 6 de noviembre.
- Glaciares y lagunas: los inventarios oficiales reemplazan a OpenStreetMap. Quija_triangle repite el inventario de glaciares: no se usa.
- Población del censo 2025 y centros poblados vienen redistribuidos por GeoGPS Perú: se citan así.

## 2026-11-06 · Boletín por región, con gráficos

- Selector Perú o región. Cuatro partes fijas: la región hoy, el país hoy, noticias (de la región, nacionales, internacionales) y lo que viene.
- El pronóstico del SENAMHI va por sus 13 sectores; `herramientas/build_sectores.py` calcula una vez qué sectores tocan a cada región (centro de cada distrito en los polígonos). Los polígonos pesan 68 MB: no se piden cada hora.
- Noticias de la región: titulares que nombran la región o una de sus provincias, sin palabras vagas ("Santa", "General").
- El regional es siempre el de hoy; el nacional se archiva uno por día.
- El robot de la PC también actualiza las noticias cada hora.

## 2026-11-06 · Unificar lo oficial: «El Estado hoy» y «Pronósticos»

- Sondeo en tres frentes (Estado, instituciones científicas, centros internacionales), con cada servicio abierto y probado. Se integran solo servicios legibles por máquina y abiertos: `pipeline/fuentes/peru_oficial.py` (19 bloques) e `internacional.py`.
- **Se respetan los bloqueos.** Australia (BoM) prohíbe el acceso automático; el MTC, IMARPE y los PDF de la DHN responden con antibot. No se fuerzan: quedan como enlaces.
- **Datos sucios, corregidos en la lectura y dichos en pantalla.** SUNASS deja abiertos cortes viejos y repite filas: solo cortes de 30 días, sin reposición vencida y sin duplicados. La ANA marca alerta también por nivel bajo: se dice «nivel bajo». Un escenario de 2019 del CENEPRED trae una fecha mal escrita: se descarta.
- **Semanas 2 y 3.** Las zonas del CPC se cruzan con 18 ciudades: decir «cerca del Perú» con una caja era vago y contradictorio.
- Cada bloque se lee aparte; si falla se conserva el último dato con su hora de lectura.

## 2026-11-04 · Focos de calor: varios satélites

S-NPP dejó de entregar el 2 de noviembre y los focos quedaron congelados. Se lee el primer satélite al día, en orden NOAA-20, NOAA-21, S-NPP. No se suman porque ven el mismo fuego. La serie diaria puede mostrar un pequeño salto al cambiar de satélite.

## 2026-11-04 · Plataforma de situación

- **Portada de situación.** Barra de alerta, lectura del día armada con datos (sin IA), avisos, texto del ENFEN por tema, probabilidades, tabla de 25 regiones y rankings. Vistas nuevas: Comparar, Boletín (archivo diario en `datos/boletines/`) y Noticias.
- **Riesgo en región o provincia.** No se muestra un solo nivel: heredaría el de su peor distrito (Piura y Puno saldrían iguales). Se dice cuántos distritos hay en alto y muy alto.
- **Lluvia frente a lo normal.** Sin porcentaje si la normal del periodo es menor de 15 mm: en meses secos daba cifras como 1409 %, que asustan y no informan.
- **Avisos por zona.** El SENAMHI publica zonas amplias, así que el aviso de cada región es el más alto que nombra su zona, no su área exacta. Se dice en pantalla.
- **Antecedentes.** Cada cifra con fuente y alcance en `catalogo/antecedentes.yaml`. Las de sectores productivos (5,3 % y 2,9 % del PBI) y las de daños totales no se comparan entre sí.
- **Mapa del mar.** `mapa_tsm` no reemplaza una imagen por otra más vieja: la caché local puede estar atrasada.
- **Números.** Miles con espacio (1 044), decimales con coma.

