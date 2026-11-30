"""
app.py — SIMOTD SSMOCC v11 — Formato Tipo completo
Navegación sin sidebar para evitar problema de colapso en Streamlit Cloud
"""
import streamlit as st
import hashlib, json, datetime, io, base64, csv
from pathlib import Path
import urllib.request, urllib.error
from minsal_formato import render_complement, completeness, generate_docx, format_tables, date_value, text, render_readonly, submission_issues, record_review_pending, render_review_status

class PersistenceError(RuntimeError):
    pass

st.set_page_config(
    page_title="SIMOTD — SSMOCC",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
#MainMenu {visibility:hidden;}
footer {visibility:hidden;}
header {visibility:hidden;}
[data-testid="stSidebarNavItems"]{display:none!important;}
[data-testid="stSidebarNav"]{display:none!important;}
[data-testid="collapsedControl"]{display:none!important;}
section[data-testid="stSidebar"]{display:none!important;}
.block-container{padding-top:0!important;padding-bottom:2rem!important;max-width:100%!important;}
/* Navbar top */
.topbar{background:#0A3964;padding:0;margin-bottom:0;position:sticky;top:0;z-index:999;}
.topbar-inner{display:flex;align-items:center;gap:0;padding:0 8px;}
.topbar-logo{padding:8px 12px;border-right:3px solid #C0392B;display:flex;align-items:center;}
.topbar-logo img{height:38px;border-radius:3px;}
.topbar-title{padding:0 16px;flex:1;}
.topbar-title .t1{font-size:14px;font-weight:700;color:#fff;}
.topbar-title .t2{font-size:10px;color:rgba(255,255,255,.5);}
.topbar-user{padding:8px 14px;border-left:1px solid rgba(255,255,255,.15);text-align:right;}
.topbar-user .u1{font-size:12px;font-weight:600;color:#fff;}
.topbar-user .u2{font-size:10px;color:rgba(255,255,255,.45);}
/* Nav pills */
.navpills{background:#1F3864;display:flex;gap:4px;padding:6px 16px;flex-wrap:wrap;align-items:center;}
.stButton>button{border-radius:6px!important;font-size:12px!important;padding:5px 14px!important;}
/* Cards */
.kcard{background:white;border:0.5px solid #e2e8f0;border-radius:10px;padding:14px 16px;border-top:3px solid #1F3864;}
.kcard .lbl{font-size:10px;text-transform:uppercase;letter-spacing:.06em;color:#64748b;margin-bottom:5px;}
.kcard .val{font-size:22px;font-weight:700;line-height:1;}
.kcard .note{font-size:11px;color:#94a3b8;margin-top:4px;}
/* Niveles */
.nr{background:#FEF2F2;color:#991B1B;border:1px solid #FECACA;padding:2px 10px;border-radius:5px;font-size:11px;font-weight:700;}
.na{background:#FFFBEB;color:#92400E;border:1px solid #FDE68A;padding:2px 10px;border-radius:5px;font-size:11px;font-weight:700;}
.nv{background:#F0FDF4;color:#166534;border:1px solid #BBF7D0;padding:2px 10px;border-radius:5px;font-size:11px;font-weight:700;}
</style>
""", unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════
# DATOS
# ═══════════════════════════════════════════════════════════════════════
# ── ALMACENAMIENTO PERSISTENTE ──────────────────────────────────────────
# Usa GitHub como backend para persistencia real en Streamlit Cloud
# Configura st.secrets con:
#   [github]
#   token = "ghp_..."
#   repo  = "barolaro/ssmoc_td"
#   branch = "main"

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)
USERS_FILE   = DATA_DIR / "users.json"
REPORTS_FILE = DATA_DIR / "reports.json"
DATOS_FILE   = DATA_DIR / "datos_minsal.json"
DATOS_PERIODOS_FILE = DATA_DIR / "datos_periodos.json"

def _gh_cfg():
    """Retorna config de GitHub desde secrets si está disponible."""
    try:
        s = st.secrets.get("github", {})
        if s.get("token") and s.get("repo"):
            return s
    except Exception:
        pass
    return None

def _gh_read(filename: str):
    """Lee un archivo JSON desde GitHub. Nunca lanza excepción."""
    cfg = _gh_cfg()
    if not cfg:
        return None, ""
    url = f"https://api.github.com/repos/{cfg['repo']}/contents/data/{filename}"
    req = urllib.request.Request(url, headers={
        "Authorization": f"token {cfg['token']}",
        "Accept": "application/vnd.github.v3+json"
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
            content_b64 = data.get("content","").replace("\n","")
            return json.loads(base64.b64decode(content_b64).decode("utf-8")), data.get("sha","")
    except Exception:
        # 404 = archivo no existe aún, otros errores = red o token
        return None, ""

def _gh_write(filename: str, content_obj, sha: str = ""):
    """Escribe un archivo JSON en GitHub."""
    cfg = _gh_cfg()
    if not cfg: return False
    url = f"https://api.github.com/repos/{cfg['repo']}/contents/data/{filename}"
    content_bytes = json.dumps(content_obj, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    payload = {
        "message": f"Update {filename} via SSMOCC platform",
        "content": base64.b64encode(content_bytes).decode("utf-8"),
        "branch": cfg.get("branch", "main"),
    }
    if sha: payload["sha"] = sha
    req = urllib.request.Request(url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"token {cfg['token']}",
                 "Accept": "application/vnd.github.v3+json",
                 "Content-Type": "application/json"},
        method="PUT")
    try:
        with urllib.request.urlopen(req, timeout=15):
            return True
    except Exception:
        return False

def _load_json_persistent(local_path: Path, filename: str, default):
    """Carga JSON: primero GitHub, luego local, luego default. Nunca lanza excepción."""
    try:
        result = _gh_read(filename)
        if result and result[0] is not None:
            data, sha = result
            try:
                local_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            except Exception:
                pass
            return data
    except Exception:
        pass
    # Try local cache
    try:
        if local_path.exists():
            return json.loads(local_path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default

def _save_json_persistent(local_path: Path, filename: str, data):
    """Confirma la escritura remota antes de actualizar la copia local o mostrar éxito."""
    if not _gh_cfg():
        raise PersistenceError("No hay almacenamiento persistente configurado. Solicite al administrador revisar la configuración; los antecedentes no se han enviado.")
    result = _gh_read(filename)
    sha = result[1] if result and result[1] else ""
    if not _gh_write(filename, data, sha):
        raise PersistenceError("No fue posible guardar los antecedentes de forma permanente. Conserve el formulario y vuelva a intentar; el envío no se confirmó.")
    verified, _ = _gh_read(filename)
    if verified != json.loads(json.dumps(data, ensure_ascii=False, default=str)):
        raise PersistenceError("La escritura no pudo verificarse. Revise el estado del reporte antes de intentar nuevamente; no se confirmó el envío.")
    try:
        local_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    except OSError:
        pass  # La copia remota ya fue confirmada.


def _hash(p): return hashlib.sha256(p.encode()).hexdigest()

ESTABLECIMIENTOS = {
    "traumatologico": {"nombre":"Instituto Traumatológico Dr. Teodoro Gebauer","nombre_corto":"Inst. Traumatológico","rut":"61.608.203-5","codigo_deis":"110110","pct_2026":62.17,"pct_2025":37.78,"brecha":46.17,"variacion":24.39,"nivel":"rojo","denominador":5868063249,"numerador":3648430684},
    "direccion":      {"nombre":"Dirección del Servicio Metropolitano Occidente","nombre_corto":"Dir. SSMOCC","rut":"61.608.200-0","codigo_deis":"110010","pct_2026":37.16,"pct_2025":5.30,"brecha":21.16,"variacion":31.86,"nivel":"rojo","denominador":5835193133,"numerador":2168191360},
    "felix_bulnes":   {"nombre":"Hospital Dr. Félix Bulnes Cerda","nombre_corto":"H. Félix Bulnes","rut":"61.608.205-1","codigo_deis":"110120","pct_2026":26.44,"pct_2025":21.59,"brecha":10.44,"variacion":4.85,"nivel":"rojo","denominador":19487598854,"numerador":5152786649},
    "san_juan":       {"nombre":"Hospital San Juan de Dios","nombre_corto":"H. San Juan de Dios","rut":"61.608.204-3","codigo_deis":"110100","pct_2026":11.61,"pct_2025":10.70,"brecha":-4.39,"variacion":0.91,"nivel":"amarillo","denominador":39066763291,"numerador":4535664841},
    "crs_allende":    {"nombre":"Centro de Referencia Salud Occidente Salvador Allende","nombre_corto":"CRS Salvador Allende","rut":"61.933.400-0","codigo_deis":"110300","pct_2026":7.07,"pct_2025":4.76,"brecha":-8.93,"variacion":2.31,"nivel":"amarillo","denominador":1954204231,"numerador":138204661},
    "melipilla":      {"nombre":"Hospital San José (Melipilla)","nombre_corto":"H. Melipilla","rut":"61.602.122-2","codigo_deis":"110150","pct_2026":6.60,"pct_2025":8.29,"brecha":-9.40,"variacion":-1.69,"nivel":"verde","denominador":6908126647,"numerador":455863218},
    "penaflor":       {"nombre":"Hospital de Peñaflor","nombre_corto":"H. Peñaflor","rut":"61.602.121-4","codigo_deis":"110140","pct_2026":6.89,"pct_2025":17.58,"brecha":-9.11,"variacion":-10.69,"nivel":"verde","denominador":1677287316,"numerador":115598031},
    "curacavi":       {"nombre":"Hospital de Curacaví","nombre_corto":"H. Curacaví","rut":"61.602.125-7","codigo_deis":"110160","pct_2026":5.62,"pct_2025":14.42,"brecha":-10.38,"variacion":-8.80,"nivel":"verde","denominador":1001068453,"numerador":56257312},
    "talagante":      {"nombre":"Hospital Adalberto Steeger (Talagante)","nombre_corto":"H. Talagante","rut":"61.602.121-4","codigo_deis":"110130","pct_2026":3.21,"pct_2025":10.63,"brecha":-12.79,"variacion":-7.42,"nivel":"verde","denominador":7242041556,"numerador":232416794},
}

# Copia base para poder cambiar de período sin arrastrar datos del período anterior.
BASE_ESTABLECIMIENTOS = json.loads(json.dumps(ESTABLECIMIENTOS))

# Mapa de DEIS → clave interna (para actualización desde CSV MINSAL)
DEIS_MAP = {
    "110110": "traumatologico",
    "110010": "direccion",
    "110120": "felix_bulnes",
    "110100": "san_juan",
    "110300": "crs_allende",
    "110150": "melipilla",
    "110140": "penaflor",
    "110160": "curacavi",
    "110130": "talagante",
}

def load_datos_minsal():
    """Carga datos MINSAL desde GitHub/local. Nunca se pierden."""
    saved = _load_json_persistent(DATOS_FILE, "datos_minsal.json", {})
    if saved:
        for eid, vals in saved.items():
            if eid in ESTABLECIMIENTOS:
                ESTABLECIMIENTOS[eid].update(vals)

def save_datos_minsal(updates: dict):
    """Guarda datos MINSAL en GitHub + local. Persiste entre reinicios."""
    _save_json_persistent(DATOS_FILE, "datos_minsal.json", updates)

def load_datos_periodos():
    """Carga la base histórica: año → período → establecimientos."""
    return _load_json_persistent(DATOS_PERIODOS_FILE, "datos_periodos.json", {})

def save_datos_periodo(year: int, reporte_id: str, updates: dict, fuente: str = "CSV MINSAL"):
    """Guarda una carga oficial MINSAL asociada a un año y período específico."""
    data = load_datos_periodos()
    y = str(year)
    data.setdefault(y, {})
    data[y][reporte_id] = {"metadata": {"year": year, "reporte_id": reporte_id, "fuente": fuente, "fecha_carga": datetime.datetime.now().isoformat(timespec="seconds"), "establecimientos": len(updates)}, "establecimientos": updates}
    _save_json_persistent(DATOS_PERIODOS_FILE, "datos_periodos.json", data)

def get_periodo_info(reporte_id: str):
    return next((p for p in PERIODOS if p["id"] == reporte_id), PERIODOS[0])

def periodo_display(year: int, reporte_id: str):
    p = get_periodo_info(reporte_id)
    return f"{year} · {p['label']} · {p['periodo']}"

def periodo_tiene_datos(year: int = None, reporte_id: str = None) -> bool:
    """Indica si el año/período seleccionado tiene una carga oficial MINSAL registrada."""
    year = year or st.session_state.get("selected_year", 2026)
    reporte_id = reporte_id or st.session_state.get("selected_report", "R1")
    data = load_datos_periodos()
    return bool(data.get(str(year), {}).get(reporte_id, {}).get("establecimientos"))

def periodos_cargados(year: int = None) -> list:
    """Retorna los períodos con carga oficial MINSAL para el año indicado, respetando el orden R1-R4."""
    year = year or st.session_state.get("selected_year", 2026)
    data = load_datos_periodos().get(str(year), {})
    orden = [p["id"] for p in PERIODOS]
    return [rid for rid in orden if data.get(rid, {}).get("establecimientos")]

def periodo_bloqueado_msg(year: int, reporte_id: str):
    """Mensaje breve para tarjetas de períodos no habilitados."""
    pinfo = get_periodo_info(reporte_id)
    st.warning(f"{pinfo['label']} no está habilitado porque aún no existe carga oficial MINSAL para ese período.")

def mensaje_periodo_sin_datos(year: int = None, reporte_id: str = None, detalle: bool = True):
    """Mensaje institucional cuando el período aún no tiene carga oficial."""
    year = year or st.session_state.get("selected_year", 2026)
    reporte_id = reporte_id or st.session_state.get("selected_report", "R1")
    pinfo = get_periodo_info(reporte_id)
    texto_detalle = ""
    if detalle:
        texto_detalle = "<br>Para evitar distorsiones, no se muestran indicadores, semáforos, reportes, boletines ni exportaciones hasta cargar el CSV oficial MINSAL del período seleccionado."
    st.markdown(f"""
    <div style="background:#FFFBEB;border:1px solid #FDE68A;border-left:5px solid #F59E0B;border-radius:0 10px 10px 0;padding:18px 20px;margin:14px 0;color:#92400E;line-height:1.6">
        <div style="font-size:15px;font-weight:800;margin-bottom:4px">⚠️ Período sin carga oficial MINSAL</div>
        <div style="font-size:13px">Aún no se han cargado datos para <strong>{year} · {pinfo['label']} · {pinfo['periodo']}</strong>.{texto_detalle}</div>
    </div>
    """, unsafe_allow_html=True)

def apply_period_context(year: int = None, reporte_id: str = None):
    """Actualiza ESTABLECIMIENTOS solo si existe carga del período. No arrastra datos de otros períodos."""
    year = year or st.session_state.get("selected_year", 2026)
    reporte_id = reporte_id or st.session_state.get("selected_report", "R1")
    ESTABLECIMIENTOS.clear()
    ESTABLECIMIENTOS.update(json.loads(json.dumps(BASE_ESTABLECIMIENTOS)))
    data = load_datos_periodos()
    period_data = data.get(str(year), {}).get(reporte_id, {}).get("establecimientos", {})
    for eid, vals in period_data.items():
        if eid in ESTABLECIMIENTOS:
            ESTABLECIMIENTOS[eid].update(vals)

def selected_year_report_controls():
    """Selector global Año + Período. Solo permite trabajar períodos con carga oficial."""
    st.session_state.setdefault("selected_year", 2026)
    st.session_state.setdefault("selected_report", "R1")
    years = list(range(2026, 2031))
    c1, c2, c3 = st.columns([1, 2, 4])
    with c1:
        year = st.selectbox("Año", years, index=years.index(st.session_state.selected_year), key="sel_year_widget")

    cargados = periodos_cargados(year)
    if not cargados:
        # No hay base cargada: no se habilita navegación a ningún período real.
        st.session_state.selected_year = year
        st.session_state.selected_report = "R1"
        apply_period_context(year, "R1")
        with c2:
            st.selectbox("Período de trabajo", ["SIN_CARGA"], format_func=lambda x: "Sin períodos cargados", disabled=True, key="sel_report_empty")
        with c3:
            st.markdown("<div style='padding-top:28px;font-size:12px;color:#92400E'>⚠️ No hay períodos habilitados. Primero cargue el CSV oficial en <b>Carga MINSAL</b>.</div>", unsafe_allow_html=True)
        return

    # Si el período actual no está cargado, vuelve automáticamente al primer período disponible.
    if st.session_state.selected_report not in cargados or year != st.session_state.selected_year:
        st.session_state.selected_year = year
        st.session_state.selected_report = cargados[0]

    with c2:
        rid = st.selectbox(
            "Período de trabajo",
            cargados,
            index=cargados.index(st.session_state.selected_report),
            format_func=lambda x: f"{get_periodo_info(x)['label']} — {get_periodo_info(x)['periodo']}",
            key="sel_report_widget"
        )

    if year != st.session_state.selected_year or rid != st.session_state.selected_report:
        st.session_state.selected_year = year
        st.session_state.selected_report = rid
        apply_period_context(year, rid)
        st.rerun()

    apply_period_context(year, rid)
    with c3:
        st.markdown(f"<div style='padding-top:28px;font-size:12px;color:#64748b'>Base activa: <b>{periodo_display(year, rid)}</b> &nbsp;·&nbsp; <b style='color:#166534'>✅ Con carga oficial</b></div>", unsafe_allow_html=True)

def parse_csv_minsal(file_bytes) -> dict:
    """
    Parsea el CSV oficial MINSAL con columnas:
    Codigo DEIS | RUT | Establecimiento | Servicio de Salud |
    Denominador | Numerador | % Trato Directo 2026 |
    % Trato Directo periodo equivalente 2025 | Brecha vs meta |
    Variacion vs 2025 | Nivel de riesgo
    Retorna dict con clave = eid_interno, valor = campos actualizados.
    """
    import io as _io
    content_str = file_bytes.decode("utf-8-sig")
    reader = csv.DictReader(_io.StringIO(content_str), delimiter=";")
    updates = {}
    errors = []
    rows_found = 0

    for row in reader:
        # Normalizar claves (strip espacios)
        row = {k.strip(): v.strip() for k, v in row.items() if k}
        deis = row.get("Codigo DEIS","").strip().zfill(6)
        eid = DEIS_MAP.get(deis)
        if not eid:
            # Intentar por nombre
            nombre_csv = row.get("Establecimiento","").lower()
            for k, e in ESTABLECIMIENTOS.items():
                if e["nombre"].lower() in nombre_csv or nombre_csv in e["nombre"].lower():
                    eid = k; break

        if not eid:
            errors.append(f"DEIS {deis} no reconocido: {row.get('Establecimiento','')}")
            continue

        rows_found += 1
        try:
            def parse_float(v):
                v = v.replace(",",".").replace(" ","").replace("$","").replace("%","")
                return float(v) if v else 0.0

            pct_2026 = parse_float(row.get("% Trato Directo 2026", "0"))
            pct_2025 = parse_float(row.get("% Trato Directo periodo equivalente 2025", "0"))
            brecha   = parse_float(row.get("Brecha vs meta", "0"))
            variacion= parse_float(row.get("Variacion vs 2025", "0"))
            den      = int(float(row.get("Denominador","0").replace(",",".").replace(" ","")))
            num      = int(float(row.get("Numerador","0").replace(",",".").replace(" ","")))
            nivel_raw= row.get("Nivel de riesgo","verde").strip().lower()
            nivel    = nivel_raw if nivel_raw in ["rojo","amarillo","verde"] else "verde"

            updates[eid] = {
                "pct_2026":  pct_2026,
                "pct_2025":  pct_2025,
                "brecha":    brecha,
                "variacion": variacion,
                "denominador": den,
                "numerador":   num,
                "nivel":       nivel,
                "rut":  row.get("RUT", ESTABLECIMIENTOS[eid].get("rut","")),
                "codigo_deis": deis,
                "ultima_actualizacion": datetime.datetime.now().isoformat()[:10],
                "fuente_csv": row.get("Establecimiento",""),
            }
        except Exception as ex:
            errors.append(f"{eid}: {ex}")

    return updates, errors, rows_found

# Cargar datos actualizados al iniciar
load_datos_minsal()
PERIODOS = [
    {"id":"R1","label":"1° Reporte","periodo":"Enero–Marzo 2026",     "fecha_limite":"2026-07-31","fecha_txt":"31 Jul 2026"},
    {"id":"R2","label":"2° Reporte","periodo":"Abril–Junio 2026",     "fecha_limite":"2026-08-31","fecha_txt":"31 Ago 2026"},
    {"id":"R3","label":"3° Reporte","periodo":"Jul–Sep 2026",         "fecha_limite":"2026-11-30","fecha_txt":"30 Nov 2026"},
    {"id":"R4","label":"4° Reporte","periodo":"Oct–Dic 2026",         "fecha_limite":"2027-02-28","fecha_txt":"28 Feb 2027"},
]
CAUSALES = ["Proveedor único / exclusividad","Emergencia o urgencia debidamente calificada","Licitación desierta (2° vez)","Confidencialidad / seguridad nacional","Continuidad de servicios en ejecución","Derechos de propiedad intelectual (software/licencias)","Equipamiento especializado sin equivalente","Convenio con otro organismo público (CENABAST, etc.)","Compra ágil (< 30 UTM)","Otra causal — especificar en observaciones"]

def _default_users():
    raw = {
        "admin":         ("Administrador SSMOCC",            "admin",          "abastecimiento@ssmocc.cl",         None,             "Admin2026*"),
        "bayron":        ("Bayron Retamal González",         "admin",          "bayron.retamal@ssmocc.cl",         None,             "Ssmoc2026*"),
        "traumatologico":("Miguel Jara",                    "establecimiento","miguel.jara@intraumatologico.cl",  "traumatologico", "Trauma2026*"),
        "direccion":     ("Referente Dir. SSMOCC",           "establecimiento","abast.direccion@ssmocc.cl",        "direccion",      "Dir2026*"),
        "felix_bulnes":  ("Carolina Castro",                "establecimiento","carolina.castroj@redsalud.gob.cl", "felix_bulnes",   "Felix2026*"),
        "san_juan":      ("Rodrigo Bravo Gajardo",          "establecimiento","rodrigo.bravog@redsalud.gob.cl",   "san_juan",       "Sjd2026*"),
        "crs_allende":   ("Eric Cubillo Antúnez",           "establecimiento","eric.cubillo@redsalud.gob.cl",     "crs_allende",    "Crs2026*"),
        "melipilla":     ("María de los Ángeles Morales",   "establecimiento","maria.moralesj@redsalud.gob.cl",   "melipilla",      "Meli2026*"),
        "penaflor":      ("Gissela Salvo",                  "establecimiento","gissela.salvo@redsalud.gob.cl",    "penaflor",       "Pen2026*"),
        "curacavi":      ("Pablo Yévenes Olivares",         "establecimiento","pablo.yevenes@redsalud.gob.cl",    "curacavi",       "Cura2026*"),
        "talagante":     ("María Andrea Villegas Albarrán", "establecimiento","mandrea.villegas@redsalud.gob.cl", "talagante",      "Tala2026*"),
    }
    return {uid:{"nombre":n,"rol":r,"email":e,"establecimiento":est,"password_hash":_hash(p),"activo":True} for uid,(n,r,e,est,p) in raw.items()}

def load_users():
    data = _load_json_persistent(USERS_FILE, "users.json", None)
    if data is None:
        u = _default_users()
        save_users(u)
        return u
    return data

def save_users(u):
    _save_json_persistent(USERS_FILE, "users.json", u)

def load_reports():
    return _load_json_persistent(REPORTS_FILE, "reports.json", [])

def save_reports(r):
    _save_json_persistent(REPORTS_FILE, "reports.json", r)
def upsert_report(data):
    rpts=load_reports()
    data.setdefault("year", st.session_state.get("selected_year", 2026))
    for i,r in enumerate(rpts):
        same_year = r.get("year", 2026) == data.get("year", 2026)
        if same_year and r["establecimiento_id"]==data["establecimiento_id"] and r["reporte_id"]==data["reporte_id"]:
            rpts[i]=data; save_reports(rpts); return
    rpts.append(data); save_reports(rpts)
def delete_report(eid,rid,year=None):
    year = year or st.session_state.get("selected_year", 2026)
    save_reports([r for r in load_reports() if not(r.get("year", 2026)==year and r["establecimiento_id"]==eid and r["reporte_id"]==rid)])

def _append_audit_entry(report: dict, accion: str, detalle: str = "") -> dict:
    """Agrega trazabilidad al reporte sin romper compatibilidad con registros antiguos."""
    user = st.session_state.get("user", {}) or {}
    entry = {
        "fecha": datetime.datetime.now().isoformat(timespec="seconds"),
        "usuario": user.get("username", "sistema"),
        "nombre": user.get("nombre", ""),
        "accion": accion,
        "detalle": detalle,
    }
    bitacora = list(report.get("bitacora", []) or [])
    bitacora.append(entry)
    report["bitacora"] = bitacora
    return report

def habilitar_edicion_reporte(report: dict, motivo: str) -> dict:
    """Devuelve un reporte enviado a borrador para corrección excepcional por administrador."""
    user = st.session_state.get("user", {}) or {}
    report["estado"] = "borrador"
    report["bloqueado"] = False
    report["habilitado_edicion"] = True
    report["habilitado_por"] = user.get("username", "admin")
    report["habilitado_nombre"] = user.get("nombre", "Administrador")
    report["fecha_habilitacion"] = datetime.datetime.now().isoformat(timespec="seconds")
    report["motivo_habilitacion"] = (motivo or "Habilitación excepcional para corrección.").strip()
    return _append_audit_entry(report, "Habilita edición", report["motivo_habilitacion"])

def cerrar_reporte_enviado(report: dict, accion: str = "Envía reporte") -> dict:
    """Marca el reporte como enviado y bloqueado para edición del establecimiento."""
    report["estado"] = "enviado"
    report["bloqueado"] = True
    report["habilitado_edicion"] = False
    report["fecha_envio"] = datetime.datetime.now().isoformat(timespec="seconds")
    record_review_pending(report)
    detail = "Reporte recibido por SSMOCC con antecedentes pendientes de revisión." if report["revision_pendiente"] else "Reporte cerrado para edición del establecimiento."
    return _append_audit_entry(report, accion, detail)

def authenticate(u,p):
    users=load_users(); usr=users.get(u.strip().lower())
    if usr and usr.get("activo") and usr["password_hash"]==_hash(p): return {**usr,"username":u.strip().lower()}
    return None

def get_logo():
    p=Path(__file__).parent/"logo_ssmocc.jpg"
    if p.exists(): return base64.b64encode(p.read_bytes()).decode()
    return None
LOGO=get_logo()
def logo_img(h=38):
    if LOGO: return f'<img src="data:image/jpeg;base64,{LOGO}" style="height:{h}px;border-radius:3px">'
    return '<span style="font-size:26px">🏥</span>'

# Session
for k,v in [("user",None),("page","dashboard")]:
    if k not in st.session_state: st.session_state[k]=v

# ═══════════════════════════════════════════════════════════════════════
# LOGIN
# ═══════════════════════════════════════════════════════════════════════
def page_login():
    st.markdown(f"""
    <div style="text-align:center;margin:50px auto 24px;max-width:400px">
        {logo_img(90)}
        <div style="font-size:22px;font-weight:700;color:#1F3864;margin-top:12px">SIMOTD</div><div style="font-size:13px;font-weight:700;color:#0A3964;margin-top:4px">Sistema de Monitoreo del Indicador de Trato Directo</div>
        <div style="font-size:13px;color:#64748b;margin-top:4px">Servicio de Salud Metropolitano Occidente</div>
        <div style="font-size:11px;color:#94a3b8;margin-top:2px">Lineamiento MINSAL v1.0 · Junio 2026</div>
    </div>""", unsafe_allow_html=True)
    _,col,_ = st.columns([1,1,1])
    with col:
        with st.form("lf"):
            u=st.text_input("👤 Usuario",placeholder="Ingrese su usuario")
            p=st.text_input("🔒 Contraseña",type="password",placeholder="Ingrese su contraseña")
            if st.form_submit_button("Ingresar",use_container_width=True,type="primary"):
                usr=authenticate(u,p)
                if usr: st.session_state.user=usr; st.session_state.page="dashboard"; st.rerun()
                else: st.error("Usuario o contraseña incorrectos.")
        st.markdown('<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:8px;padding:11px 14px;margin-top:12px;font-size:12px;color:#1E40AF">Acceso restringido — sistema exclusivo para referentes de abastecimiento SSMOCC.</div>', unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════
# TOPBAR + NAV (reemplaza al sidebar)
# ═══════════════════════════════════════════════════════════════════════
        st.caption("Formato Tipo completo MINSAL · actualización 02-10-2026")

def render_topbar():
    user=st.session_state.user
    reports=load_reports()
    year_act = st.session_state.get("selected_year", 2026)
    rid_act = st.session_state.get("selected_report", "R1")
    if periodo_tiene_datos(year_act, rid_act):
        apply_period_context(year_act, rid_act)
        r1_req=len([e for e in ESTABLECIMIENTOS.values() if e["nivel"] in ["rojo","amarillo"]])
        r1_done=len([r for r in reports if r.get("year", 2026)==year_act and r.get("reporte_id")==rid_act and r.get("estado")=="enviado"])
    else:
        r1_req, r1_done = 0, 0
    pct=int(r1_done/r1_req*100) if r1_req else 0
    col_pct="#4ade80" if r1_req and r1_done==r1_req else "#fbbf24" if r1_done>0 else "#f87171"
    etiqueta_avance = get_periodo_info(rid_act)["label"] if rid_act else "Sin carga"
    texto_avance = f"{r1_done}/{r1_req}"
    if user["rol"] != "admin":
        eid = user.get("establecimiento")
        datos = load_datos_periodos().get(str(year_act), {}).get(rid_act, {}).get("establecimientos", {})
        reporte = next((r for r in reports if r.get("year", 2026) == year_act and r.get("reporte_id") == rid_act and r.get("establecimiento_id") == eid), None)
        estado = estado_reporte_periodo(datos, eid, reporte)
        texto_avance = {"sin_carga":"Sin carga oficial", "no_requiere_informe":"No requiere informe", "pendiente":"Pendiente", "borrador":"Borrador", "enviado":"Enviado"}.get(estado, "Pendiente")
        pct = 100 if estado in ("enviado", "no_requiere_informe") else 0
        col_pct = "#4ade80" if pct == 100 else "#fbbf24" if estado in ("pendiente", "borrador") else "#cbd5e1"
        if estado == "enviado" and reporte.get("revision_pendiente"):
            texto_avance, col_pct = "Recibido con pendientes", "#fbbf24"
    estab=ESTABLECIMIENTOS.get(user.get("establecimiento"),{})
    rol_txt="🔑 Admin" if user["rol"]=="admin" else f"🏥 {estab.get('nombre_corto','')}"

    st.markdown(f"""
    <div class="topbar">
      <div class="topbar-inner">
        <div class="topbar-logo">{logo_img(38)}</div>
        <div class="topbar-title">
          <div class="t1">SIMOTD — Sistema de Monitoreo del Indicador de Trato Directo</div>
          <div class="t2">Lineamiento MINSAL v1.0 · Subsecretaría de Redes Asistenciales</div>
        </div>
        <div style="padding:6px 14px;border-left:1px solid rgba(255,255,255,.15);text-align:center;min-width:120px">
          <div style="font-size:10px;color:rgba(255,255,255,.4);text-transform:uppercase;letter-spacing:.06em">{etiqueta_avance}</div>
          <div style="font-size:14px;font-weight:700;color:{col_pct}">{texto_avance}</div>
          <div style="background:rgba(255,255,255,.15);border-radius:3px;height:3px;margin-top:4px">
            <div style="width:{pct}%;height:100%;background:{col_pct};border-radius:3px"></div>
          </div>
        </div>
        <div class="topbar-user">
          <div class="u1">{user['nombre']}</div>
          <div class="u2">{rol_txt}</div>
        </div>
      </div>
    </div>""", unsafe_allow_html=True)

    # Nav pills
    nav=[("📊","Dashboard","dashboard"),("📋","Mis reportes","mis_reportes")]
    if user["rol"]=="admin":
        nav+=[("📁","Todos los reportes","todos_reportes"),("📤","Exportar MINSAL","exportar"),("📰","Boletines","boletines"),("📈","Histórico","historico"),("📂","Carga MINSAL","actualizar_datos"),("👥","Usuarios","usuarios"),("⚙️","Config.","configuracion")]
    nav.append(("🚪","Cerrar sesión","__logout__"))

    cols=st.columns(len(nav))
    for i,(icon,label,pid) in enumerate(nav):
        active=st.session_state.page==pid
        with cols[i]:
            if st.button(f"{icon} {label}",key=f"nav_{pid}",use_container_width=True,
                        type="primary" if active else "secondary"):
                if pid=="__logout__":
                    st.session_state.user=None; st.session_state.page="dashboard"; st.rerun()
                else:
                    st.session_state.page=pid; st.rerun()
    st.markdown("<hr style='margin:0 0 12px;border-color:#e2e8f0'>",unsafe_allow_html=True)
    selected_year_report_controls()
    st.markdown('''<div style="text-align:right;font-size:10px;color:#94a3b8;margin-top:-10px;padding-right:4px;margin-bottom:4px">
        Desarrollado por <strong style="color:#64748b">Bayron Retamal González</strong> &nbsp;·&nbsp; Subdirección RRFF &nbsp;·&nbsp; SSMOCC 2026
    </div>''', unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════
# HELPERS UI
# ═══════════════════════════════════════════════════════════════════════
def page_header(title,sub=""):
    st.markdown(f"""
    <div style="background:#1F3864;padding:12px 20px;border-radius:10px;margin-bottom:16px;display:flex;align-items:center;gap:12px">
        {logo_img(36)}
        <div style="width:4px;background:#C0392B;border-radius:2px;align-self:stretch;min-height:30px"></div>
        <div>
            <div style="font-size:16px;font-weight:700;color:white">{title}</div>
            <div style="font-size:11px;color:rgba(255,255,255,.5);margin-top:2px">{sub}</div>
        </div>
    </div>""", unsafe_allow_html=True)

def kpi_card(col,label,value,note,color="#1F3864"):
    col.markdown(f"""
    <div class="kcard" style="border-top-color:{color}">
        <div class="lbl">{label}</div>
        <div class="val" style="color:{color}">{value}</div>
        <div class="note">{note}</div>
    </div>""", unsafe_allow_html=True)

def nivel_pill(nivel):
    cls={"rojo":"nr","amarillo":"na","verde":"nv"}.get(nivel,"nv")
    return f'<span class="{cls}">{nivel.capitalize()}</span>'

def estado_reporte_periodo(establecimientos, eid, reporte=None):
    """La obligación depende del riesgo histórico, nunca del trimestre activo."""
    if eid not in establecimientos:
        return "sin_carga"
    nivel = str(establecimientos[eid].get("nivel", "")).strip().lower()
    if nivel == "verde":
        return "no_requiere_informe"
    if nivel not in ("rojo", "amarillo"):
        return "sin_carga"
    return (reporte or {}).get("estado", "pendiente")


def cal_cards(reports, eid_filter=None):
    hoy=datetime.date.today()
    year = st.session_state.get("selected_year", 2026)
    historico = load_datos_periodos().get(str(year), {})
    cols=st.columns(4)
    for i,p in enumerate(PERIODOS):
        fl=datetime.date.fromisoformat(p["fecha_limite"])
        dias=(fl-hoy).days
        establecimientos_p = historico.get(p["id"], {}).get("establecimientos", {})
        requeridos = {eid for eid, e in establecimientos_p.items() if str(e.get("nivel", "")).strip().lower() in ("rojo", "amarillo")}
        req = len(requeridos)
        if eid_filter:
            cargado = periodo_tiene_datos(year, p["id"])
            r=next((x for x in reports if x.get("year", 2026)==year and x.get("establecimiento_id")==eid_filter and x.get("reporte_id")==p["id"]),None)
            est = estado_reporte_periodo(establecimientos_p, eid_filter, r)
            if est=="sin_carga":   bg,tc,bc,tag="#F8FAFC","#94A3B8","#E2E8F0","🔒 SIN CARGA"
            elif est=="no_requiere_informe": bg,tc,bc,tag="#F0FDF4","#166534","#BBF7D0","🟢 NO REQUIERE INFORME"
            elif est=="enviado" and r.get("revision_pendiente"): bg,tc,bc,tag="#FFFBEB","#92400E","#FDE68A","📥 RECIBIDO CON PENDIENTES"
            elif est=="enviado":     bg,tc,bc,tag="#F0FDF4","#166534","#BBF7D0","✅ ENVIADO"
            elif est=="borrador":  bg,tc,bc,tag="#FFFBEB","#92400E","#FDE68A","📝 BORRADOR"
            elif dias<0:           bg,tc,bc,tag="#FEF2F2","#991B1B","#FECACA","⛔ VENCIDO"
            elif dias<=14:         bg,tc,bc,tag="#FEF2F2","#991B1B","#FECACA",f"⚠️ {dias}d"
            elif dias<=30:         bg,tc,bc,tag="#FFFBEB","#92400E","#FDE68A",f"🔔 {dias}d"
            else:                  bg,tc,bc,tag="#F8FAFC","#475569","#E2E8F0",f"📅 {dias}d"
            sub = "Nivel verde en este período" if est == "no_requiere_informe" else f"Estado: <b>{est.replace('_', ' ').upper()}</b>"
        else:
            cargado = periodo_tiene_datos(year, p["id"])
            env=len({r.get("establecimiento_id") for r in reports if r.get("year", 2026)==year and r.get("reporte_id")==p["id"] and r.get("estado")=="enviado" and r.get("establecimiento_id") in requeridos})
            if not cargado:        bg,tc,bc,tag="#F8FAFC","#94A3B8","#E2E8F0","🔒 SIN CARGA"
            elif req==0:             bg,tc,bc,tag="#F0FDF4","#166534","#BBF7D0","🟢 NO REQUIERE INFORMES"
            elif env==req:           bg,tc,bc,tag="#F0FDF4","#166534","#BBF7D0","✅ COMPLETO"
            elif dias<0:           bg,tc,bc,tag="#FEF2F2","#991B1B","#FECACA","⛔ VENCIDO"
            elif dias<=14:         bg,tc,bc,tag="#FEF2F2","#991B1B","#FECACA",f"⚠️ {dias}d"
            elif dias<=30:         bg,tc,bc,tag="#FFFBEB","#92400E","#FDE68A",f"🔔 {dias}d"
            else:                  bg,tc,bc,tag="#F8FAFC","#475569","#E2E8F0",f"📅 {dias}d"
            sub=f"{env}/{req} informes requeridos enviados"
        with cols[i]:
            st.markdown(f"""
            <div style="background:{bg};border:1px solid {bc};border-top:3px solid {tc};
                        border-radius:8px;padding:10px;text-align:center;height:110px;display:flex;flex-direction:column;justify-content:center">
                <div style="font-size:14px;font-weight:800;color:{tc}">{p['label']}</div>
                <div style="font-size:10px;color:{tc};margin:2px 0">{p['periodo']}</div>
                <div style="font-size:11px;font-weight:600;color:{tc}">{p['fecha_txt']}</div>
                <div style="background:rgba(0,0,0,.07);border-radius:4px;padding:2px 6px;margin-top:5px;font-size:10px;color:{tc};font-weight:700">{tag}</div>
                <div style="font-size:10px;color:{tc};margin-top:2px">{sub}</div>
            </div>""", unsafe_allow_html=True)



# ═══════════════════════════════════════════════════════════════════════
# HELPERS ANEXO N°1 MINSAL
# ═══════════════════════════════════════════════════════════════════════
def _anexo_texto_causas(r: dict) -> str:
    actions = r.get("formato_tipo", {}).get("acciones", [])
    if actions:
        return "\n".join(a.get("causa", "") for a in actions)
    causas = "; ".join(r.get("causas_sel", []) or [])
    desc = (r.get("causas_desc", "") or "").strip()
    return (causas + (" | " if causas and desc else "") + desc).strip() or "—"

def _anexo_texto_medidas(r: dict) -> str:
    actions = r.get("formato_tipo", {}).get("acciones", [])
    if actions:
        return "\n".join(a.get("medida", "") for a in actions)
    med = r.get("medidas", {}) or {}
    med_labels = {
        "pac": "Actualización Plan Anual de Compras",
        "lic": "Inicio procesos licitatorios",
        "cm": "Migración a Convenio Marco",
        "cenabast": "Gestión CENABAST",
        "cap": "Capacitación equipo (Ley 21.634, actualiza Ley 19.886)",
        "venc": "Control vencimiento contratos",
    }
    txt = "; ".join(lbl for k, lbl in med_labels.items() if med.get(k))
    desc = (r.get("med_desc", "") or "").strip()
    return (txt + (" | " if txt and desc else "") + desc).strip() or "—"

def build_anexo_minsal_row(r: dict, year: int = None, pinfo: dict = None) -> dict:
    """Construye una fila exacta del Anexo N°1 MINSAL desde un reporte de establecimiento."""
    year = year or r.get("year", st.session_state.get("selected_year", 2026))
    if pinfo is None:
        pinfo = get_periodo_info(r.get("reporte_id", st.session_state.get("selected_report", "R1")))
    return {
        "Servicio de salud": "Servicio de Salud Metropolitano Occidente",
        "Establecimiento": r.get("establecimiento_nombre", ""),
        "Nivel de Riesgo": (r.get("nivel_riesgo", "") or "").capitalize(),
        "Período informado": f"{year} · {r.get('periodo', pinfo.get('periodo',''))}",
        "Principales causas": _anexo_texto_causas(r),
        "Medidas implementadas": _anexo_texto_medidas(r),
        "Compromisos": "\n".join(a.get("compromiso", "") for a in r.get("formato_tipo", {}).get("acciones", [])) or r.get("compromisos", "") or "—",
        "Responsable": ((r.get("resp_nombre", "") or "") + " - " + (r.get("resp_cargo", "") or "")).strip(" -") or "—",
        "Fecha comprometida": r.get("fecha_comp", "") or "—",
    }

def _format_fecha_chile(fecha: str) -> str:
    """Convierte YYYY-MM-DD a DD/MM/YYYY para una lectura más institucional."""
    try:
        return datetime.date.fromisoformat(str(fecha)).strftime("%d/%m/%Y")
    except Exception:
        return fecha or "—"


# ═══════════════════════════════════════════════════════════════════════
# CORRECTOR ORTOGRÁFICO BÁSICO
# ═══════════════════════════════════════════════════════════════════════
def corrector_ortografico_basico(texto: str) -> str:
    """
    Corrector básico sin servicios externos.
    Corrige espacios, puntuación, mayúsculas iniciales y términos frecuentes
    usados en reportes institucionales de compras/abastecimiento.
    """
    import re

    if texto is None:
        return ""

    t = str(texto).strip()
    if not t:
        return ""

    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *([,.;:]) *", r"\1 ", t)
    t = re.sub(r"\s+\n", "\n", t)
    t = re.sub(r"\n\s+", "\n", t)
    t = re.sub(r" {2,}", " ", t).strip()

    reemplazos = {
        "accion": "acción",
        "adquisicion": "adquisición",
        "adquisiciones": "adquisiciones",
        "analisis": "análisis",
        "a traves": "a través",
        "atraves": "a través",
        "autorizacion": "autorización",
        "capacitacion": "capacitación",
        "coordinacion": "coordinación",
        "correccion": "corrección",
        "ejecucion": "ejecución",
        "evaluacion": "evaluación",
        "gestion": "gestión",
        "implementacion": "implementación",
        "informacion": "información",
        "institucion": "institución",
        "licitacion": "licitación",
        "licitaciones": "licitaciones",
        "migracion": "migración",
        "observacion": "observación",
        "observaciones": "observaciones",
        "periodo": "período",
        "periodos": "períodos",
        "planificacion": "planificación",
        "recepcion": "recepción",
        "revision": "revisión",
        "servicio de salud": "Servicio de Salud",
        "subdireccion": "Subdirección",
        "trato directo": "Trato Directo",
    }

    for mal, bien in reemplazos.items():
        t = re.sub(rf"\b{re.escape(mal)}\b", bien, t, flags=re.IGNORECASE)

    expresiones = {
        r"\bno habia\b": "no había",
        r"\bno existia\b": "no existía",
        r"\bse realizo\b": "se realizó",
        r"\bse efectuo\b": "se efectuó",
        r"\bse envio\b": "se envió",
        r"\bse informo\b": "se informó",
        r"\bse solicito\b": "se solicitó",
        r"\bse comprometio\b": "se comprometió",
        r"\bdebera\b": "deberá",
        r"\bdeberia\b": "debería",
        r"\bpodra\b": "podrá",
        r"\bsera\b": "será",
        r"\btambien\b": "también",
        r"\bmas\b": "más",
    }
    for patron, bien in expresiones.items():
        t = re.sub(patron, bien, t, flags=re.IGNORECASE)

    def cap_sentence(match):
        return match.group(1) + match.group(2).upper()

    if t:
        t = t[0].upper() + t[1:]
    t = re.sub(r"(^|[.!?]\s+)([a-záéíóúñ])", cap_sentence, t)

    if re.search(r"[A-Za-zÁÉÍÓÚáéíóúÑñ0-9]$", t):
        t += "."

    return t

def aplicar_corrector_reporte(campos: dict) -> dict:
    """Aplica corrector básico a los campos libres del reporte."""
    corregido = dict(campos)
    for campo in ["causas_desc", "med_desc", "compromisos", "obs"]:
        corregido[campo] = corrector_ortografico_basico(corregido.get(campo, ""))
    return corregido

def _html_list_from_text(texto: str, icon: str = "•") -> str:
    """Convierte texto separado por ; o | en lista HTML limpia."""
    import html, re
    texto = str(texto or "").strip()
    if not texto or texto == "—":
        return "<span style='color:#94A3B8'>Sin información registrada.</span>"
    parts = [p.strip() for p in re.split(r"\s*[;|]\s*", texto) if p.strip()]
    if len(parts) <= 1:
        return f"<div style='line-height:1.55'>{html.escape(texto).replace(chr(10), '<br>')}</div>"
    return "".join(
        f"<div style='display:flex;gap:8px;margin:6px 0;align-items:flex-start'>"
        f"<span style='color:#1F3864;font-weight:800'>{icon}</span>"
        f"<span>{html.escape(p)}</span></div>" for p in parts
    )

def render_anexo_minsal_preview(r: dict, year: int = None, pinfo: dict = None):
    """Vista ejecutiva institucional del Anexo N°1.

    Se renderiza con components.html para evitar que Streamlit muestre el HTML como texto plano.
    El Excel oficial se mantiene como tabla MINSAL en el módulo de exportación.
    """
    import html
    import streamlit.components.v1 as components
    render_readonly(r)

    row = build_anexo_minsal_row(r, year, pinfo)
    nivel = (row.get("Nivel de Riesgo", "") or "").lower()
    nivel_cfg = {
        "rojo":     {"bg":"#FEF2F2", "bd":"#FCA5A5", "fg":"#991B1B", "dot":"#DC2626", "txt":"ROJO"},
        "amarillo": {"bg":"#FFFBEB", "bd":"#FDE68A", "fg":"#92400E", "dot":"#F59E0B", "txt":"AMARILLO"},
        "verde":    {"bg":"#F0FDF4", "bd":"#BBF7D0", "fg":"#166534", "dot":"#22C55E", "txt":"VERDE"},
    }.get(nivel, {"bg":"#F8FAFC", "bd":"#CBD5E1", "fg":"#334155", "dot":"#94A3B8", "txt":row.get("Nivel de Riesgo", "—").upper()})

    servicio = html.escape(row.get("Servicio de salud", "—"))
    establecimiento = html.escape(row.get("Establecimiento", "—"))
    periodo = html.escape(row.get("Período informado", "—"))
    responsable = html.escape(row.get("Responsable", "—"))
    fecha = html.escape(_format_fecha_chile(row.get("Fecha comprometida", "")))
    causas_html = _html_list_from_text(row.get("Principales causas", ""), "●")
    medidas_html = _html_list_from_text(row.get("Medidas implementadas", ""), "✓")
    compromisos_html = _html_list_from_text(row.get("Compromisos", ""), "→")

    html_doc = f"""
    <!doctype html>
    <html lang="es">
    <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            margin:0;
            padding:4px 2px 18px 2px;
            background:transparent;
            font-family: Arial, Helvetica, sans-serif;
            color:#0F172A;
        }}
        .anexo-card {{
            background:#FFFFFF;
            border:1px solid #E2E8F0;
            border-radius:18px;
            overflow:hidden;
            box-shadow:0 10px 28px rgba(15,23,42,.07);
            width:100%;
        }}
        .anexo-hero {{
            background:linear-gradient(135deg,#0A3964 0%,#1F3864 78%);
            color:white;
            padding:22px 26px;
            display:flex;
            justify-content:space-between;
            gap:18px;
            align-items:flex-start;
        }}
        .anexo-kicker {{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:rgba(255,255,255,.65);font-weight:700}}
        .anexo-title {{font-size:24px;font-weight:900;margin-top:4px;line-height:1.15}}
        .anexo-sub {{font-size:12px;color:rgba(255,255,255,.78);margin-top:6px;line-height:1.45;max-width:720px}}
        .risk-pill {{
            background:{nivel_cfg['bg']};
            color:{nivel_cfg['fg']};
            border:1px solid {nivel_cfg['bd']};
            border-radius:999px;
            padding:10px 14px;
            font-size:13px;
            font-weight:900;
            white-space:nowrap;
            box-shadow:0 4px 10px rgba(0,0,0,.08);
        }}
        .risk-dot {{display:inline-block;width:11px;height:11px;border-radius:50%;background:{nivel_cfg['dot']};margin-right:7px;vertical-align:-1px}}
        .anexo-body {{padding:22px 26px;background:#F8FAFC}}
        .identity-grid {{display:grid;grid-template-columns:1.2fr 1.4fr .9fr;gap:14px;margin-bottom:14px}}
        .mini-card {{background:white;border:1px solid #E2E8F0;border-radius:14px;padding:16px 18px;min-height:92px}}
        .mini-label {{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#64748B;font-weight:800;margin-bottom:7px}}
        .mini-value {{font-size:17px;color:#0F172A;font-weight:800;line-height:1.35}}
        .section-grid {{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}}
        .section-card {{background:white;border:1px solid #E2E8F0;border-radius:14px;padding:17px 18px}}
        .section-card.full {{grid-column:1 / -1}}
        .section-title {{font-size:14px;color:#1F3864;font-weight:900;margin-bottom:9px;display:flex;gap:8px;align-items:center}}
        .section-content {{font-size:14px;color:#1F2937;line-height:1.55}}
        .footer-note {{
            margin-top:14px;
            background:#EFF6FF;
            border:1px solid #BFDBFE;
            border-left:5px solid #1F3864;
            border-radius:0 12px 12px 0;
            padding:13px 16px;
            color:#1E3A8A;
            font-size:12px;
            line-height:1.55;
        }}
        @media (max-width: 900px) {{
            .anexo-hero {{display:block}}
            .risk-pill {{display:inline-block;margin-top:14px}}
            .identity-grid, .section-grid {{grid-template-columns:1fr}}
            .section-card.full {{grid-column:auto}}
        }}
    </style>
    </head>
    <body>
        <div class="anexo-card">
            <div class="anexo-hero">
                <div>
                    <div class="anexo-kicker">Vista previa institucional</div>
                    <div class="anexo-title">Anexo N°1 MINSAL</div>
                    <div class="anexo-sub">Formato de entrega de antecedentes por Servicio de Salud. Esta vista es referencial; el Excel se genera con la tabla oficial solicitada por MINSAL.</div>
                </div>
                <div class="risk-pill"><span class="risk-dot"></span>NIVEL {nivel_cfg['txt']}</div>
            </div>

            <div class="anexo-body">
                <div class="identity-grid">
                    <div class="mini-card">
                        <div class="mini-label">Servicio de salud</div>
                        <div class="mini-value">{servicio}</div>
                    </div>
                    <div class="mini-card">
                        <div class="mini-label">Establecimiento</div>
                        <div class="mini-value">{establecimiento}</div>
                    </div>
                    <div class="mini-card">
                        <div class="mini-label">Período informado</div>
                        <div class="mini-value">{periodo}</div>
                    </div>
                </div>

                <div class="section-grid">
                    <div class="section-card">
                        <div class="section-title">📌 Principales causas</div>
                        <div class="section-content">{causas_html}</div>
                    </div>
                    <div class="section-card">
                        <div class="section-title">✅ Medidas implementadas</div>
                        <div class="section-content">{medidas_html}</div>
                    </div>
                    <div class="section-card full">
                        <div class="section-title">🎯 Compromisos</div>
                        <div class="section-content">{compromisos_html}</div>
                    </div>
                    <div class="section-card">
                        <div class="section-title">👤 Responsable</div>
                        <div class="section-content"><strong>{responsable}</strong></div>
                    </div>
                    <div class="section-card">
                        <div class="section-title">📅 Fecha comprometida</div>
                        <div class="section-content"><strong>{fecha}</strong></div>
                    </div>
                </div>

                <div class="footer-note">
                    <strong>Integración automática:</strong> este antecedente será incorporado al Anexo N°1 consolidado que remitirá el Servicio de Salud Metropolitano Occidente al Ministerio de Salud.
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    # components.html evita que la ficha se vea como código HTML en pantalla.
    components.html(html_doc, height=760, scrolling=True)

# ═══════════════════════════════════════════════════════════════════════
# PÁGINA DASHBOARD
# ═══════════════════════════════════════════════════════════════════════
def pg_dashboard():
    import plotly.graph_objects as go
    import pandas as pd
    year = st.session_state.get("selected_year", 2026)
    rid = st.session_state.get("selected_report", "R1")
    apply_period_context(year, rid)
    if not periodo_tiene_datos(year, rid):
        page_header("SIMOTD — Red SSMOCC", "Sistema de Monitoreo del Indicador de Trato Directo · Dashboard ejecutivo por año y período")
        mensaje_periodo_sin_datos(year, rid)
        st.info("Ingrese al módulo **Carga MINSAL** para cargar el CSV oficial del período. Una vez cargado, se habilitarán automáticamente KPIs, semáforos, ranking, boletín y exportaciones.")
        return
    user=st.session_state.user
    es_admin=user["rol"]=="admin"
    eid_user=user.get("establecimiento")
    reports=load_reports()

    # ── VISTA ESTABLECIMIENTO ─────────────────────────────────────────
    if not es_admin and eid_user:
        e=ESTABLECIMIENTOS.get(eid_user,{})
        nivel=e.get("nivel","verde")
        nc={"rojo":"#E24B4A","amarillo":"#F59E0B","verde":"#22C55E"}.get(nivel,"#22C55E")
        nt={"rojo":"#991B1B","amarillo":"#92400E","verde":"#166534"}.get(nivel,"#166534")
        nb={"rojo":"#FEF2F2","amarillo":"#FFFBEB","verde":"#F0FDF4"}.get(nivel,"#F0FDF4")
        nbc={"rojo":"#FECACA","amarillo":"#FDE68A","verde":"#BBF7D0"}.get(nivel,"#BBF7D0")
        va=f"+{e.get('variacion',0):.2f}" if e.get("variacion",0)>0 else f"{e.get('variacion',0):.2f}"

        page_header(f"Mi establecimiento — {e.get('nombre_corto','')}",
                    "Datos oficiales MINSAL · Período enero–junio 2026 · Meta institucional ≤ 16%")

        c1,c2,c3,c4=st.columns(4)
        kpi_card(c1,"Numerador CLP",f"${e.get('numerador',0)/1e9:.1f} MM","Monto TD recepción conforme","#0C447C")
        kpi_card(c2,"Denominador CLP",f"${e.get('denominador',0)/1e9:.1f} MM","Total todas las modalidades","#0C447C")
        kpi_card(c3,"% TD 2026",f"{e.get('pct_2026',0):.2f}%",f"Brecha {'+' if e.get('brecha',0)>0 else ''}{e.get('brecha',0):.2f} pp vs meta",nt)
        kpi_card(c4,"% TD 2025 mismo período",f"{e.get('pct_2025',0):.2f}%",f"Variación: {va} pp","#0C447C")

        acciones={"rojo":"Elaborar plan de acción · Reunión técnica de seguimiento · Monitoreo mensual · Ingresar reporte con causas y compromisos.","amarillo":"Analizar causas del resultado · Identificar compras para migrar a mecanismos competitivos · Ingresar reporte con medidas implementadas.","verde":"Mantener buenas prácticas · No se requiere remitir antecedentes a la Subsecretaría."}
        titulo_e={"rojo":"Requiere plan de acción urgente","amarillo":"Monitoreo reforzado","verde":"Mantener buenas prácticas"}
        st.markdown(f"""
        <div style="background:{nb};border-left:5px solid {nc};border:1px solid {nbc};padding:12px 16px;border-radius:8px;margin:12px 0">
            <div style="font-size:13px;font-weight:700;color:{nt}">Nivel {nivel.upper()} — {titulo_e[nivel]}</div>
            <div style="font-size:12px;color:{nt};margin-top:4px;line-height:1.6">{acciones[nivel]}</div>
        </div>""", unsafe_allow_html=True)

        col_g,col_r=st.columns([1.2,1])
        with col_g:
            st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin-bottom:6px">Comparación % TD — 2025 vs 2026</div>',unsafe_allow_html=True)
            fig=go.Figure()
            fig.add_trace(go.Bar(name="% TD 2025",x=["Mismo período 2025"],y=[e.get("pct_2025",0)],marker_color="#CBD5E1",text=[f"{e.get('pct_2025',0):.1f}%"],textposition="outside"))
            fig.add_trace(go.Bar(name="% TD 2026",x=["Acumulado 2026"],y=[e.get("pct_2026",0)],marker_color=nc,text=[f"{e.get('pct_2026',0):.1f}%"],textposition="outside"))
            fig.add_hline(y=16,line_dash="dash",line_color="#1F3864",line_width=1.5,annotation_text="Meta 16%",annotation_position="top right")
            fig.update_layout(height=200,margin=dict(l=0,r=60,t=20,b=20),plot_bgcolor="white",paper_bgcolor="white",showlegend=True,legend=dict(orientation="h",y=1.1,x=0),yaxis=dict(range=[0,max(e.get("pct_2026",0)+15,30)],gridcolor="#f1f5f9"),font=dict(size=11,family="Arial"))
            st.plotly_chart(fig,use_container_width=True)
        with col_r:
            st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin-bottom:6px">Datos MINSAL oficiales</div>',unsafe_allow_html=True)
            st.markdown(f"""
            <div style="background:white;border:0.5px solid #e2e8f0;border-radius:8px;padding:12px">
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:12px">
                    <div><span style="color:#64748b">Código DEIS</span><br><b>{e.get('codigo_deis','')}</b></div>
                    <div><span style="color:#64748b">RUT</span><br><b>{e.get('rut','')}</b></div>
                    <div><span style="color:#64748b">Numerador</span><br><b>${e.get('numerador',0):,.0f}</b></div>
                    <div><span style="color:#64748b">Denominador</span><br><b>${e.get('denominador',0):,.0f}</b></div>
                    <div><span style="color:#64748b">% TD 2026</span><br><b style="color:{nt}">{e.get('pct_2026',0):.2f}%</b></div>
                    <div><span style="color:#64748b">Brecha vs meta</span><br><b style="color:{nt}">{'+' if e.get('brecha',0)>0 else ''}{e.get('brecha',0):.2f} pp</b></div>
                </div>
            </div>""", unsafe_allow_html=True)

        st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin:14px 0 8px">Estado de mis reportes</div>',unsafe_allow_html=True)
        cal_cards(reports, eid_filter=eid_user)

        st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin:14px 0 8px">📅 Plazos — Lineamiento MINSAL v1.0</div>',unsafe_allow_html=True)
        st.markdown('<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:6px;padding:9px 14px;font-size:11px;color:#1E40AF">Los antecedentes se remiten de manera consolidada por el SSMOCC, incluyendo únicamente establecimientos en categoría Amarilla y Roja.</div>',unsafe_allow_html=True)

        if nivel in ["rojo","amarillo"]:
            st.markdown("<br>",unsafe_allow_html=True)
            if st.button("📋  Ingresar mi reporte →",type="primary"):
                st.session_state.page="mis_reportes"; st.rerun()
        return

    # ── VISTA ADMIN ───────────────────────────────────────────────────
    page_header("SIMOTD — Red SSMOCC 2026",
                "Lineamiento MINSAL v1.0 · Junio 2026 · Fuente: ChileCompra — OC aceptadas con recepción conforme, monto neto CLP")

    total_num=sum(e["numerador"] for e in ESTABLECIMIENTOS.values())
    total_den=sum(e["denominador"] for e in ESTABLECIMIENTOS.values())
    pct_s=round(total_num/total_den*100,2)
    rojos=[e for e in ESTABLECIMIENTOS.values() if e["nivel"]=="rojo"]
    amarillos=[e for e in ESTABLECIMIENTOS.values() if e["nivel"]=="amarillo"]
    verdes=[e for e in ESTABLECIMIENTOS.values() if e["nivel"]=="verde"]
    r1_req=len(rojos)+len(amarillos)
    r1_done=len({r.get("establecimiento_id") for r in reports if int(r.get("year",2026))==int(year) and r.get("reporte_id")==rid and r.get("estado")=="enviado" and ESTABLECIMIENTOS.get(r.get("establecimiento_id"),{}).get("nivel") in ["rojo","amarillo"]})

    c1,c2,c3,c4=st.columns(4)
    kpi_card(c1,"Numerador SSMOCC",f"${total_num/1e12:.2f} MMM","TD con recepción conforme","#0C447C")
    kpi_card(c2,"Denominador SSMOCC",f"${total_den/1e12:.2f} MMM","Todas las modalidades","#0C447C")
    kpi_card(c3,"% TD SSMOCC 2026",f"{pct_s:.2f}%",f"Meta ≤ 16% · Brecha +{pct_s-16:.2f} pp","#A32D2D")
    kpi_card(c4,get_periodo_info(rid)["label"],f"{r1_done}/{r1_req}","Establecimientos enviados del período","#0F6E56")

    st.markdown("<br>",unsafe_allow_html=True)
    col_g,col_s=st.columns([3,1.2])
    with col_g:
        st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin-bottom:6px">% TD por establecimiento — comparación 2025 vs 2026</div>',unsafe_allow_html=True)
        df=pd.DataFrame([{"Establecimiento":e["nombre_corto"],"2025":e["pct_2025"],"2026":e["pct_2026"],"nivel":e["nivel"]} for e in ESTABLECIMIENTOS.values()]).sort_values("2026",ascending=True)
        cmap={"rojo":"#E24B4A","amarillo":"#F59E0B","verde":"#22C55E"}
        fig=go.Figure()
        fig.add_trace(go.Bar(name="% TD 2025",y=df["Establecimiento"],x=df["2025"],orientation="h",marker_color="#CBD5E1",opacity=0.7))
        fig.add_trace(go.Bar(name="% TD 2026",y=df["Establecimiento"],x=df["2026"],orientation="h",marker_color=[cmap[n] for n in df["nivel"]]))
        fig.add_vline(x=16,line_dash="dash",line_color="#1F3864",line_width=1.5,annotation_text="Meta 16%",annotation_font_color="#1F3864")
        fig.update_layout(barmode="overlay",height=280,margin=dict(l=0,r=20,t=10,b=20),legend=dict(orientation="h",yanchor="bottom",y=1.02,x=0,font=dict(size=10)),plot_bgcolor="white",paper_bgcolor="white",xaxis=dict(range=[0,70],gridcolor="#f1f5f9"),font=dict(size=10,family="Arial"))
        st.plotly_chart(fig,use_container_width=True)
    with col_s:
        st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin-bottom:6px">Semáforo de riesgo</div>',unsafe_allow_html=True)
        for nv,estabs,bg,tc,bc in [("🔴 Rojo",rojos,"#FEF2F2","#991B1B","#FECACA"),("🟡 Amarillo",amarillos,"#FFFBEB","#92400E","#FDE68A"),("🟢 Verde",verdes,"#F0FDF4","#166534","#BBF7D0")]:
            names="<br>".join(f"• {e['nombre_corto']}" for e in estabs)
            st.markdown(f'<div style="background:{bg};border:1px solid {bc};border-radius:8px;padding:8px 12px;margin-bottom:6px"><div style="font-size:11px;font-weight:700;color:{tc}">{nv} ({len(estabs)})</div><div style="font-size:10px;color:{tc};margin-top:3px;line-height:1.6">{names}</div></div>',unsafe_allow_html=True)

    st.markdown("<hr style='border-color:#f1f5f9;margin:12px 0'>",unsafe_allow_html=True)

    # Casos críticos
    st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin-bottom:8px">Establecimientos en nivel rojo</div>', unsafe_allow_html=True)
    rojos_ordenados = sorted(rojos, key=lambda x: -x.get("pct_2026", 0))

    if not rojos_ordenados:
        st.markdown('''
        <div style="background:#F0FDF4;border:1px solid #BBF7D0;border-left:5px solid #22C55E;
                    border-radius:0 10px 10px 0;padding:14px 16px;margin-bottom:8px;color:#166534">
            <div style="font-size:13px;font-weight:700">✅ Sin establecimientos en nivel rojo</div>
            <div style="font-size:12px;margin-top:3px">Para el período seleccionado no existen casos críticos en categoría roja.</div>
        </div>
        ''', unsafe_allow_html=True)
    else:
        # Máximo 3 tarjetas por fila para evitar columnas demasiado angostas.
        for start in range(0, len(rojos_ordenados), 3):
            grupo = rojos_ordenados[start:start+3]
            cols_r = st.columns(len(grupo))
            for i, e in enumerate(grupo):
                va = f"+{e.get('variacion', 0):.1f}" if e.get("variacion", 0) > 0 else f"{e.get('variacion', 0):.1f}"
                brecha = f"+{e.get('brecha', 0):.1f}" if e.get("brecha", 0) > 0 else f"{e.get('brecha', 0):.1f}"
                with cols_r[i]:
                    st.markdown(
                        f'<div style="background:white;border:1px solid #FECACA;border-top:4px solid #E24B4A;border-radius:8px;padding:12px;margin-bottom:8px">'
                        f'<div style="font-size:11px;font-weight:600;color:#991B1B">{e.get("nombre_corto", "")}</div>'
                        f'<div style="font-size:26px;font-weight:800;color:#A32D2D;line-height:1.1">{e.get("pct_2026", 0):.1f}%</div>'
                        f'<div style="font-size:10px;color:#DC2626;margin-top:3px">Brecha: {brecha} pp · Var.: {va} pp</div>'
                        f'</div>',
                        unsafe_allow_html=True
                    )

    st.markdown("<hr style='border-color:#f1f5f9;margin:12px 0'>",unsafe_allow_html=True)

    # Tabla estado
    st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin-bottom:6px">Estado de reportes</div>',unsafe_allow_html=True)
    rows=[]
    for eid,e in ESTABLECIMIENTOS.items():
        if e["nivel"]=="verde": continue
        row={"Establecimiento":e["nombre_corto"],"Nivel":f"{'🔴' if e['nivel']=='rojo' else '🟡'} {e['nivel'].capitalize()}","% TD":f"{e['pct_2026']:.1f}%"}
        for p in PERIODOS:
            r=next((x for x in reports if x.get("establecimiento_id")==eid and x.get("reporte_id")==p["id"]),None)
            row[p["label"]]="✅ Enviado" if r and r.get("estado")=="enviado" else "📝 Borrador" if r else "⬜ Pendiente"
        rows.append(row)
    st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)

    st.markdown("<hr style='border-color:#f1f5f9;margin:12px 0'>",unsafe_allow_html=True)
    st.markdown('<div style="font-size:12px;font-weight:600;color:#1F3864;margin-bottom:8px">📅 Calendario de reportes — Lineamiento MINSAL v1.0</div>',unsafe_allow_html=True)
    cal_cards(reports)
    st.markdown('<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:6px;padding:9px 14px;font-size:11px;color:#1E40AF;margin-top:8px"><strong>Nota MINSAL:</strong> Los antecedentes se remiten consolidados por el Servicio de Salud, incluyendo únicamente establecimientos en categoría Amarilla y Roja. Las fechas pueden ajustarse según disponibilidad de ChileCompra.</div>',unsafe_allow_html=True)

    with st.expander("📊 Contexto nacional — 224 establecimientos MINSAL"):
        nc1,nc2,nc3,nc4=st.columns(4)
        nc1.metric("Numerador nacional","$238,1 MMM"); nc2.metric("Denominador nacional","$1.434,9 MMM")
        nc3.metric("% TD nacional 2026","16,6%"); nc4.metric("Variación vs 2025","−4,3 pp")
        st.markdown("El **Instituto Traumatológico SSMOCC** (62,2%) ocupa el **5° lugar nacional** entre establecimientos con mayor % TD.")


# ═══════════════════════════════════════════════════════════════════════
# PÁGINA MIS REPORTES
# ═══════════════════════════════════════════════════════════════════════

def pg_todos_reportes():
    if st.session_state.user["rol"] != "admin":
        st.error("Solo administradores.")
        return
    import pandas as pd

    page_header("Todos los reportes", "Vista consolidada, desbloqueo excepcional y trazabilidad — solo administradores")
    year = st.session_state.get("selected_year", 2026)
    rid = st.session_state.get("selected_report", "R1")
    apply_period_context(year, rid)

    if not periodo_tiene_datos(year, rid):
        mensaje_periodo_sin_datos(year, rid)
        return

    reports_all = load_reports()
    # Importante: todo se filtra por año para evitar mezclar períodos/años antiguos.
    reports = [r for r in reports_all if int(r.get("year", 2026)) == int(year)]

    c1, c2, c3 = st.columns(3)
    fp = c1.selectbox(
        "Período",
        ["Todos"] + [p["id"] for p in PERIODOS if periodo_tiene_datos(year, p["id"])],
        format_func=lambda x: "Todos" if x == "Todos" else next(p["label"] + " — " + p["periodo"] for p in PERIODOS if p["id"] == x),
    )
    fn = c2.selectbox("Nivel", ["Todos", "Rojo", "Amarillo", "Verde"])
    fe = c3.selectbox("Estado", ["Todos", "Enviado", "Borrador", "Pendiente"])

    st.subheader("Estado consolidado del año/período seleccionado")
    rows = []
    for eid, e in ESTABLECIMIENTOS.items():
        if e["nivel"] == "verde":
            continue
        row = {
            "Establecimiento": e["nombre_corto"],
            "Nivel": e["nivel"].capitalize(),
            "% TD": f"{e['pct_2026']:.1f}%",
        }
        for pinfo in PERIODOS:
            if not periodo_tiene_datos(year, pinfo["id"]):
                row[pinfo["label"]] = "🔒 Sin carga"
                continue
            r = next((x for x in reports if x.get("establecimiento_id") == eid and x.get("reporte_id") == pinfo["id"]), None)
            if r and r.get("estado") == "enviado":
                row[pinfo["label"]] = "✅ Enviado / bloqueado"
            elif r and r.get("estado") == "borrador":
                row[pinfo["label"]] = "📝 Borrador / editable"
            else:
                row[pinfo["label"]] = "⬜ Pendiente"
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Detalle y administración de reportes")

    filtered = reports
    if fp != "Todos":
        filtered = [r for r in filtered if r.get("reporte_id") == fp]
    if fn != "Todos":
        filtered = [r for r in filtered if r.get("nivel_riesgo", "").lower() == fn.lower()]
    if fe != "Todos":
        filtered = [r for r in filtered if r.get("estado", "").lower() == fe.lower()]

    if not filtered:
        st.info("No hay reportes con los filtros seleccionados.")
        return

    for r in sorted(filtered, key=lambda x: (x.get("reporte_id", ""), x.get("nivel_riesgo", ""), x.get("establecimiento_nombre", ""))):
        estado = r.get("estado", "borrador")
        estado_txt = "✅ ENVIADO / BLOQUEADO" if estado == "enviado" else "📝 BORRADOR / EDITABLE"
        if estado == "enviado" and r.get("revision_pendiente"):
            estado_txt = "📥 RECIBIDO CON PENDIENTES / BLOQUEADO"
        icon = "✅" if estado == "enviado" else "📝"
        pinfo = get_periodo_info(r.get("reporte_id", rid))
        exp_label = f"{icon} {r.get('establecimiento_nombre','')[:55]} — {r.get('year', year)} · {r.get('periodo_label','')} — {estado_txt}"

        with st.expander(exp_label):
            render_review_status(r)
            ca, cb, cc, cd = st.columns(4)
            ca.metric("Nivel", r.get("nivel_riesgo", "").capitalize())
            cb.metric("% TD 2026", f"{r.get('pct_2026', 0):.2f}%")
            cc.metric("% TD período", f"{r.get('pct_per', 0):.2f}%")
            cd.metric("N° procesos TD", r.get("n_proc", "—"))

            if r.get("causas_sel"):
                st.markdown("**Causales:** " + ", ".join(r["causas_sel"]))
            if r.get("causas_desc"):
                st.markdown(f"**Descripción:** {r['causas_desc']}")
            if r.get("compromisos"):
                st.markdown(f"**Compromisos:** {r['compromisos']}")

            st.markdown(
                f"**Responsable:** {r.get('resp_nombre','')} · {r.get('resp_cargo','')} · {r.get('resp_email','')}  \n"
                f"**Meta próximo período:** {text(r.get('meta_prox')) + '%' if r.get('meta_prox') is not None else 'Pendiente de definir'} · **Fecha comprometida:** {_format_fecha_chile(r.get('fecha_comp') or '')}  \n"
                f"**Ingresado por:** {r.get('usuario','')} · {r.get('fecha_ingreso','')[:16]}"
            )

            if estado == "enviado":
                st.markdown(
                    """
                    <div style="background:#F0FDF4;border:1px solid #BBF7D0;border-left:5px solid #16A34A;border-radius:0 10px 10px 0;padding:12px 14px;margin:10px 0;color:#166534;font-size:12px;line-height:1.5">
                        <strong>🔒 Reporte bloqueado para el establecimiento.</strong><br>
                        Si el establecimiento informó un error, el administrador puede habilitarlo excepcionalmente para corrección. Al habilitarlo, el estado vuelve a <strong>Borrador</strong> y el establecimiento podrá editarlo y reenviarlo.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    """
                    <div style="background:#EFF6FF;border:1px solid #BFDBFE;border-left:5px solid #1F3864;border-radius:0 10px 10px 0;padding:12px 14px;margin:10px 0;color:#1E3A8A;font-size:12px;line-height:1.5">
                        <strong>📝 Reporte editable.</strong><br>
                        El establecimiento puede modificarlo desde “Mis reportes”. Una vez reenviado, quedará nuevamente bloqueado.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            # Vista previa institucional del Anexo N°1 que saldrá al Excel consolidado.
            with st.expander("📄 Vista previa Anexo N°1 MINSAL", expanded=False):
                render_anexo_minsal_preview(r, int(r.get("year", year)), pinfo)

            # Bitácora del reporte.
            bitacora = r.get("bitacora", []) or []
            if bitacora:
                with st.expander("🕓 Bitácora de trazabilidad", expanded=False):
                    bdf = pd.DataFrame(bitacora)
                    st.dataframe(bdf, use_container_width=True, hide_index=True)

            st.markdown("---")
            col1, col2, col3 = st.columns([1.3, 1.3, 2.4])

            with col1:
                if estado == "borrador":
                    if st.button("✅ Marcar como enviado", key=f"s_{r.get('year',year)}_{r['establecimiento_id']}_{r['reporte_id']}", use_container_width=True):
                        cerrar_reporte_enviado(r, "Administrador marca como enviado")
                        upsert_report(r)
                        st.success("Reporte marcado como enviado y bloqueado.")
                        st.rerun()
                else:
                    st.button("🔒 Enviado", key=f"locked_{r.get('year',year)}_{r['establecimiento_id']}_{r['reporte_id']}", disabled=True, use_container_width=True)

            with col2:
                if estado == "enviado":
                    with st.popover("🔓 Habilitar edición", use_container_width=True):
                        st.markdown("**Habilitación excepcional para corrección**")
                        motivo = st.text_area(
                            "Motivo de habilitación *",
                            key=f"motivo_{r.get('year',year)}_{r['establecimiento_id']}_{r['reporte_id']}",
                            placeholder="Ej.: El establecimiento informó por correo que debe corregir compromisos/fecha/responsable.",
                            height=90,
                        )
                        if st.button("Confirmar habilitación", key=f"b_{r.get('year',year)}_{r['establecimiento_id']}_{r['reporte_id']}", type="primary"):
                            if not motivo.strip():
                                st.error("Debe ingresar el motivo de habilitación.")
                            else:
                                habilitar_edicion_reporte(r, motivo)
                                upsert_report(r)
                                st.success("Edición habilitada. El reporte volvió a estado borrador.")
                                st.rerun()
                else:
                    st.button("🔓 Ya editable", key=f"editable_{r.get('year',year)}_{r['establecimiento_id']}_{r['reporte_id']}", disabled=True, use_container_width=True)

            with col3:
                with st.popover("🗑️ Eliminar reporte", use_container_width=True):
                    st.warning("Esta acción elimina el reporte del período seleccionado.")
                    confirmar = st.checkbox("Confirmo que deseo eliminar este reporte", key=f"confdel_{r.get('year',year)}_{r['establecimiento_id']}_{r['reporte_id']}")
                    if st.button("Eliminar definitivamente", key=f"d_{r.get('year',year)}_{r['establecimiento_id']}_{r['reporte_id']}", type="secondary", disabled=not confirmar):
                        delete_report(r["establecimiento_id"], r["reporte_id"], r.get("year", year))
                        st.warning("Reporte eliminado.")
                        st.rerun()


# ═══════════════════════════════════════════════════════════════════════
# PÁGINA EXPORTAR
# ═══════════════════════════════════════════════════════════════════════
def pg_exportar():
    if st.session_state.user["rol"]!="admin": st.error("Solo administradores."); return
    import pandas as pd
    page_header("Exportar reporte consolidado","Formato Anexo N°1 — Lineamiento MINSAL v1.0")
    reports=load_reports()
    ps=st.selectbox("Período",options=[p["id"] for p in PERIODOS],format_func=lambda x:next(f"{p['label']} — {p['periodo']} (plazo: {p['fecha_txt']})" for p in PERIODOS if p["id"]==x))
    pinfo=next(p for p in PERIODOS if p["id"]==ps)
    year = st.session_state.get("selected_year", 2026)
    if not periodo_tiene_datos(year, ps):
        mensaje_periodo_sin_datos(year, ps)
        return
    apply_period_context(year, ps)
    inc=st.radio("Incluir",["Solo enviados","Enviados y borradores"],horizontal=True)
    r_p=[r for r in reports if int(r.get("year", 2026)) == int(year) and r.get("reporte_id")==ps]
    if inc=="Solo enviados": r_p=[r for r in r_p if r.get("estado")=="enviado"]
    if not r_p:
        st.warning(f"No hay reportes para {pinfo['label']} con los filtros seleccionados.")
        pend=[eid for eid,e in ESTABLECIMIENTOS.items() if e["nivel"] in ["rojo","amarillo"]]
        for eid in pend:
            e=ESTABLECIMIENTOS[eid]; r=next((x for x in reports if int(x.get("year", 2026)) == int(year) and x.get("establecimiento_id")==eid and x.get("reporte_id")==ps),None)
            ic="✅" if r and r.get("estado")=="enviado" else "📝" if r else "⬜"
            st.markdown(f"{ic} {e['nombre']} — {e['nivel'].capitalize()}")
        return
    rows=[]
    for r in r_p:
        eid=r["establecimiento_id"]; estab_d=ESTABLECIMIENTOS.get(eid,{})
        med=r.get("medidas",{})
        med_labels={"pac":"Actualizacion Plan Anual Compras","lic":"Inicio procesos licitatorios","cm":"Migracion Convenio Marco","cenabast":"Gestion CENABAST","cap":"Capacitacion equipo Ley 21.634","venc":"Control vencimiento contratos"}
        med_txt="; ".join(lbl for k,lbl in med_labels.items() if med.get(k))
        if r.get("med_desc"): med_txt=(med_txt+" | " if med_txt else "")+r.get("med_desc","")
        causas_txt="; ".join(r.get("causas_sel",[]))
        if r.get("causas_desc"): causas_txt=(causas_txt+" | " if causas_txt else "")+r.get("causas_desc","")
        rows.append({
            "Servicio de salud":"Metropolitano Occidente",
            "Establecimiento":r.get("establecimiento_nombre",""),
            "Nivel de Riesgo":r.get("nivel_riesgo","").capitalize(),
            "Periodo informado":r.get("periodo",""),
            "Principales causas":causas_txt,
            "Medidas implementadas":med_txt,
            "Compromisos":r.get("compromisos",""),
            "Responsable":r.get("resp_nombre","")+" - "+r.get("resp_cargo",""),
            "Fecha comprometida":r.get("fecha_comp",""),
            "Codigo DEIS":estab_d.get("codigo_deis",""),
            "RUT":estab_d.get("rut",""),
            "Pct TD 2026":r.get("pct_2026",""),
            "Pct TD 2025":r.get("pct_2025",""),
            "Brecha pp":estab_d.get("brecha",""),
            "Variacion pp":estab_d.get("variacion",""),
            "Denominador CLP":estab_d.get("denominador",""),
            "Numerador CLP":estab_d.get("numerador",""),
            "Monto TD periodo CLP":r.get("monto_td",0),
            "N procesos TD":r.get("n_proc",0),
            "Correo responsable":r.get("resp_email",""),
            "Meta proximo periodo":r.get("meta_prox",""),
            "Observaciones":r.get("obs",""),
            "Estado reporte":r.get("estado","").upper(),
            "Fecha ingreso":r.get("fecha_ingreso","")[:16],
        })
    df=pd.DataFrame(rows)
    cols_minsal=["Servicio de salud","Establecimiento","Nivel de Riesgo","Periodo informado","Principales causas","Medidas implementadas","Compromisos","Responsable","Fecha comprometida"]
    st.markdown("**Vista previa Anexo N°1 MINSAL** (columnas exactas del lineamiento):")
    st.dataframe(df[cols_minsal],use_container_width=True,hide_index=True)
    st.markdown(f"**{len(rows)} establecimiento(s)** · Generado: {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')}")
    buf=io.BytesIO()
    with pd.ExcelWriter(buf,engine="openpyxl") as w:
        df[cols_minsal].to_excel(w,sheet_name="Anexo N1 MINSAL",index=False)
        df.to_excel(w,sheet_name="Datos completos",index=False)
        resumen=pd.DataFrame([{"Establecimiento":e["nombre"],"Nivel":e["nivel"].capitalize(),"Pct TD 2026":e["pct_2026"],"Pct TD 2025":e["pct_2025"],"Brecha pp":e["brecha"],"Variacion pp":e["variacion"],"Denominador":e["denominador"],"Numerador":e["numerador"],"Enviado":"Si" if any(int(r.get("year", 2026)) == int(year) and r.get("establecimiento_id")==eid and r.get("estado")=="enviado" and r.get("reporte_id")==ps for r in reports) else "No"} for eid,e in ESTABLECIMIENTOS.items()])
        resumen.to_excel(w,sheet_name="Resumen SSMOCC",index=False)
    buf.seek(0)
    fecha=datetime.datetime.now().strftime("%Y%m%d_%H%M")
    c1,c2=st.columns(2)
    c1.download_button("⬇️ Descargar Excel (.xlsx)",buf,f"SSMOCC_AnexoN1_{ps}_{fecha}.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",use_container_width=True,type="primary")
    c2.download_button("⬇️ Descargar CSV",df.to_csv(index=False,encoding="utf-8-sig").encode("utf-8-sig"),f"SSMOCC_AnexoN1_{ps}_{fecha}.csv","text/csv",use_container_width=True)
    pend=[eid for eid,e in ESTABLECIMIENTOS.items() if e["nivel"] in ["rojo","amarillo"] and not any(int(r.get("year", 2026)) == int(year) and r.get("establecimiento_id")==eid and r.get("estado")=="enviado" and r.get("reporte_id")==ps for r in reports)]
    if pend:
        st.warning(f"⚠️ {len(pend)} establecimiento(s) sin enviar para {pinfo['label']}:")
        for eid in pend: e=ESTABLECIMIENTOS[eid]; st.markdown(f"- **{e['nombre']}** — {e['nivel'].capitalize()} ({e['pct_2026']:.1f}%)")


# ═══════════════════════════════════════════════════════════════════════
# PÁGINA USUARIOS
# ═══════════════════════════════════════════════════════════════════════
def pg_usuarios():
    if st.session_state.user["rol"]!="admin": st.error("Solo administradores."); return
    import pandas as pd
    page_header("Gestión de usuarios","Alta, baja y restablecimiento de contraseñas")
    users=load_users()
    tab1,tab2=st.tabs(["📋 Usuarios","➕ Crear/Editar"])
    with tab1:
        rows=[{"Usuario":uid,"Nombre":u["nombre"],"Rol":u["rol"].capitalize(),"Establecimiento":ESTABLECIMIENTOS.get(u.get("establecimiento"),{}).get("nombre_corto","— Admin —"),"Email":u.get("email",""),"Activo":"✅" if u.get("activo") else "❌"} for uid,u in users.items()]
        st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
        ca,cb=st.columns(2)
        uid_sel=ca.selectbox("Usuario",list(users.keys()),format_func=lambda x:f"{x} — {users[x]['nombre']}")
        act=users.get(uid_sel,{}).get("activo",True)
        if cb.button(f"{'🔴 Desactivar' if act else '🟢 Activar'}",use_container_width=True):
            users[uid_sel]["activo"]=not act; save_users(users); st.success("Actualizado."); st.rerun()
        with st.expander("🔑 Restablecer contraseña"):
            ur=st.selectbox("Usuario",list(users.keys()),format_func=lambda x:f"{x} — {users[x]['nombre']}",key="ur")
            np=st.text_input("Nueva contraseña",type="password",key="np")
            if st.button("Restablecer"):
                if len(np)<8: st.error("Mínimo 8 caracteres.")
                else: users[ur]["password_hash"]=_hash(np); save_users(users); st.success(f"Contraseña restablecida para '{ur}'.")
        with st.expander("📋 Credenciales por defecto"):
            st.markdown("""| Usuario | Contraseña | Referente |\n|---------|-----------|----------|\n| `admin` | `Admin2026*` | Administrador |\n| `bayron` | `Ssmoc2026*` | Bayron Retamal |\n| `san_juan` | `Sjd2026*` | Rodrigo Bravo |\n| `traumatologico` | `Trauma2026*` | Miguel Jara |\n| `felix_bulnes` | `Felix2026*` | Carolina Castro |\n| `talagante` | `Tala2026*` | M.A. Villegas |\n| `penaflor` | `Pen2026*` | Gissela Salvo |\n| `melipilla` | `Meli2026*` | M.A. Morales |\n| `curacavi` | `Cura2026*` | Pablo Yévenes |\n| `crs_allende` | `Crs2026*` | Eric Cubillo |""")
    with tab2:
        modo=st.radio("Modo",["Crear nuevo","Editar existente"],horizontal=True)
        uid_e=None; u_e={}
        if modo=="Editar existente":
            uid_e=st.selectbox("Usuario a editar",list(users.keys()),format_func=lambda x:f"{x} — {users[x]['nombre']}",key="ue"); u_e=users.get(uid_e,{})
        with st.form("fu"):
            c1,c2=st.columns(2)
            nuevo_uid=c1.text_input("Nombre de usuario") if modo=="Crear nuevo" else st.text_input("Usuario",value=uid_e,disabled=True)
            nombre=c1.text_input("Nombre completo",value=u_e.get("nombre",""))
            email=c1.text_input("Correo",value=u_e.get("email",""))
            rol=c2.selectbox("Rol",["establecimiento","admin"],index=0 if u_e.get("rol","establecimiento")=="establecimiento" else 1)
            estab_ops={"":"— Solo admin —"}; estab_ops.update({eid:e["nombre_corto"] for eid,e in ESTABLECIMIENTOS.items()})
            estab_sel=c2.selectbox("Establecimiento",list(estab_ops.keys()),format_func=lambda x:estab_ops[x],index=list(estab_ops.keys()).index(u_e.get("establecimiento","") or ""))
            pwd=c2.text_input("Contraseña"+" (vacío=no cambiar)" if modo=="Editar existente" else "",type="password")
            activo=c2.checkbox("Activo",value=u_e.get("activo",True))
            if st.form_submit_button("💾 Guardar",use_container_width=True,type="primary"):
                uid_f=(nuevo_uid if modo=="Crear nuevo" else uid_e).strip().lower()
                errs=[]
                if not uid_f: errs.append("Usuario vacío.")
                if not nombre.strip(): errs.append("Nombre requerido.")
                if modo=="Crear nuevo" and uid_f in users: errs.append(f"'{uid_f}' ya existe.")
                if modo=="Crear nuevo" and not pwd: errs.append("Contraseña requerida.")
                if errs:
                    for e in errs: st.error(e)
                else:
                    if uid_f not in users: users[uid_f]={}
                    users[uid_f].update({"nombre":nombre.strip(),"rol":rol,"email":email.strip(),"establecimiento":estab_sel or None,"activo":activo})
                    if pwd: users[uid_f]["password_hash"]=_hash(pwd)
                    save_users(users); st.success(f"✅ Usuario '{uid_f}' guardado."); st.rerun()


# ═══════════════════════════════════════════════════════════════════════
# PÁGINA CONFIGURACIÓN
# ═══════════════════════════════════════════════════════════════════════
def pg_configuracion():
    if st.session_state.user["rol"]!="admin": st.error("Solo administradores."); return
    import pandas as pd
    page_header("Configuración del sistema","Estado y mantenimiento de la plataforma")
    reports=load_reports()

    # Estado de persistencia GitHub
    gh = _gh_cfg()
    if gh:
        st.markdown(f"""
        <div style="background:#F0FDF4;border:1px solid #BBF7D0;border-left:4px solid #22C55E;
                    border-radius:0 8px 8px 0;padding:10px 16px;margin-bottom:14px;display:flex;align-items:center;gap:10px">
            <span style="font-size:20px">✅</span>
            <div>
                <div style="font-size:13px;font-weight:700;color:#166534">GitHub conectado — datos persistentes</div>
                <div style="font-size:11px;color:#16a34a">
                    Repositorio: <strong>{gh.get("repo","")}</strong> · Branch: <strong>{gh.get("branch","main")}</strong><br>
                    Los reportes, usuarios y datos MINSAL se guardan automáticamente en GitHub y nunca se pierden.
                </div>
            </div>
        </div>""", unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="background:#FEF2F2;border:1px solid #FECACA;border-left:4px solid #E24B4A;
                    border-radius:0 8px 8px 0;padding:10px 16px;margin-bottom:14px">
            <div style="font-size:13px;font-weight:700;color:#991B1B">⚠️ GitHub no configurado — datos en riesgo</div>
            <div style="font-size:11px;color:#991B1B;margin-top:4px">
                Sin GitHub configurado, los datos se pierden cuando Streamlit Cloud reinicia la app.<br>
                <strong>Configura st.secrets en Streamlit Cloud para activar la persistencia.</strong>
            </div>
        </div>""", unsafe_allow_html=True)

        with st.expander("📋 Instrucciones para configurar GitHub"):
            st.markdown("""
            **Paso 1 — Crear token en GitHub:**
            1. Ve a github.com → tu foto → **Settings**
            2. **Developer settings** → **Personal access tokens** → **Tokens (classic)**
            3. **Generate new token** → marca **repo** → copia el token (`ghp_...`)

            **Paso 2 — Configurar en Streamlit Cloud:**
            1. Ve a [share.streamlit.io](https://share.streamlit.io) → tu app → **⋮** → **Settings**
            2. Sección **Secrets** → pegar esto:

            ```toml
            [github]
            token = "ghp_TU_TOKEN_AQUI"
            repo = "barolaro/ssmoc_td"
            branch = "main"
            ```

            3. Clic **Save** → la app se reiniciará automáticamente

            **Paso 3 — Crear carpeta data/ en GitHub:**
            En tu repositorio, crea el archivo `data/.gitkeep` para que la carpeta exista.
            """)

    c1,c2=st.columns(2)
    with c1:
        st.subheader("Resumen del sistema")
        st.markdown(f"""| Parámetro | Valor |\n|-----------|-------|\n| Versión | 1.0.0 |\n| Lineamiento | MINSAL v1.0 · Jun 2026 |\n| Meta | ≤ 16% |\n| Establecimientos | {len(ESTABLECIMIENTOS)} |\n| Períodos | {len(PERIODOS)} |\n| Reportes totales | {len(reports)} |\n| Enviados | {len([r for r in reports if r.get("estado")=="enviado"])} |\n| Borradores | {len([r for r in reports if r.get("estado")=="borrador"])} |""")
    with c2:
        st.subheader("Avance por período")
        req=len([e for e in ESTABLECIMIENTOS.values() if e["nivel"] in ["rojo","amarillo"]])
        for p in PERIODOS:
            done=len([r for r in reports if r.get("reporte_id")==p["id"] and r.get("estado")=="enviado"])
            st.markdown(f"**{p['label']}** — {p['periodo']} · Plazo: `{p['fecha_txt']}`")
            st.progress(done/req if req else 0,text=f"{done}/{req} enviados")
    st.divider()
    st.subheader("Datos de referencia SSMOCC (CSV MINSAL)")
    df=pd.DataFrame([{"Establecimiento":e["nombre_corto"],"Nivel":e["nivel"].capitalize(),"% TD 2026":e["pct_2026"],"% TD 2025":e["pct_2025"],"Brecha (pp)":e["brecha"],"Var. (pp)":e["variacion"],"Denominador":e["denominador"],"Numerador":e["numerador"]} for e in ESTABLECIMIENTOS.values()])
    st.dataframe(df,use_container_width=True,hide_index=True)
    st.divider()
    with st.expander("🗑️ Mantenimiento"):
        st.warning("⚠️ Acción irreversible.")
        if st.button("Eliminar TODOS los reportes"):
            save_reports([]); st.success("Reportes eliminados."); st.rerun()


def pg_mis_reportes():
    user = st.session_state.user
    page_header("Ingreso de antecedentes — Formato Tipo MINSAL",
                "Lineamiento MINSAL v1.0 · Jun 2026 · Subsecretaría de Redes Asistenciales")
    year = st.session_state.get("selected_year", 2026)
    rid_activo = st.session_state.get("selected_report", "R1")
    apply_period_context(year, rid_activo)
    if not periodo_tiene_datos(year, rid_activo):
        mensaje_periodo_sin_datos(year, rid_activo)
        st.info("Los establecimientos no podrán ingresar causas, medidas ni compromisos hasta que exista una carga oficial del período. Esto evita que se informen antecedentes usando indicadores de otro trimestre.")
        return

    if user["rol"] == "admin":
        opciones = {eid: e["nombre_corto"] for eid, e in ESTABLECIMIENTOS.items() if e["nivel"] in ["rojo","amarillo"]}
        if not opciones:
            st.info("No hay establecimientos rojos o amarillos para el período seleccionado."); return
        eid_sel = st.selectbox("Establecimiento", options=list(opciones.keys()), format_func=lambda x: opciones[x], help="Seleccione el establecimiento cuyo reporte registrará. Los indicadores corresponden al período activo.")
    else:
        eid_sel = user.get("establecimiento")
        if not eid_sel: st.error("Sin establecimiento asignado."); return
        if ESTABLECIMIENTOS.get(eid_sel,{}).get("nivel") == "verde":
            est_v = ESTABLECIMIENTOS[eid_sel]
            st.markdown(f"""
            <div style="background:#F0FDF4;border:1px solid #BBF7D0;border-left:5px solid #22C55E;
                        border-radius:8px;padding:24px;text-align:center;margin-top:20px">
                <div style="font-size:42px">✅</div>
                <div style="font-size:17px;font-weight:700;color:#166534;margin-top:8px">Nivel Verde — {est_v['nombre']}</div>
                <div style="font-size:12px;color:#16a34a;margin-top:8px;line-height:1.6">
                    No se requiere remitir antecedentes al MINSAL.<br>
                    El SSMOCC mantendrá el seguimiento interno.
                </div>
            </div>""", unsafe_allow_html=True)
            return

    estab = ESTABLECIMIENTOS.get(eid_sel, {})
    nivel = estab.get("nivel","verde")
    nc = {"rojo":"#E24B4A","amarillo":"#F59E0B","verde":"#22C55E"}[nivel]
    nt = {"rojo":"#991B1B","amarillo":"#92400E","verde":"#166534"}[nivel]
    nb = {"rojo":"#FEF2F2","amarillo":"#FFFBEB","verde":"#F0FDF4"}[nivel]
    nivel_icon = {"rojo":"🔴","amarillo":"🟡","verde":"🟢"}[nivel]
    brecha_s = ("+" if estab.get("brecha",0)>0 else "") + f'{estab.get("brecha",0):.2f} pp'

    st.markdown(f"""
    <div style="background:#1F3864;border-radius:12px 12px 0 0;padding:16px 22px;
                display:flex;justify-content:space-between;align-items:center">
        <div>
            <div style="font-size:16px;font-weight:700;color:white">{estab.get("nombre","")}</div>
            <div style="font-size:11px;color:rgba(255,255,255,.5);margin-top:3px">
                RUT: {estab.get("rut","")} &nbsp;·&nbsp; DEIS: {estab.get("codigo_deis","")}
            </div>
        </div>
        <div style="background:{nb};color:{nt};border-radius:8px;padding:6px 16px;font-size:13px;font-weight:700">
            {nivel_icon} {nivel.upper()}
        </div>
    </div>
    <div style="background:{nb};border:1px solid {nc};border-top:none;border-radius:0 0 12px 12px;
                padding:10px 22px;margin-bottom:20px;display:grid;grid-template-columns:repeat(4,1fr);gap:12px">
        <div style="text-align:center">
            <div style="font-size:10px;color:{nt};text-transform:uppercase">% TD 2026</div>
            <div style="font-size:22px;font-weight:800;color:{nt}">{estab.get("pct_2026",0):.2f}%</div>
        </div>
        <div style="text-align:center">
            <div style="font-size:10px;color:{nt};text-transform:uppercase">% TD 2025</div>
            <div style="font-size:22px;font-weight:700;color:{nt}">{estab.get("pct_2025",0):.2f}%</div>
        </div>
        <div style="text-align:center">
            <div style="font-size:10px;color:{nt};text-transform:uppercase">Brecha vs meta</div>
            <div style="font-size:22px;font-weight:700;color:{nt}">{brecha_s}</div>
        </div>
        <div style="text-align:center">
            <div style="font-size:10px;color:{nt};text-transform:uppercase">Meta 2026</div>
            <div style="font-size:22px;font-weight:700;color:{nt}">16%</div>
        </div>
    </div>""", unsafe_allow_html=True)

    reports_all = load_reports()
    cargados = periodos_cargados(year)
    if not cargados:
        mensaje_periodo_sin_datos(year, rid_activo)
        return
    if st.session_state.get(f"per_{eid_sel}") != rid_activo:
        st.session_state[f"per_{eid_sel}"] = rid_activo if rid_activo in cargados else cargados[0]

    st.markdown('<div style="font-size:13px;font-weight:600;color:#1F3864;margin-bottom:8px">Seleccionar período habilitado</div>', unsafe_allow_html=True)
    historico = load_datos_periodos().get(str(year), {})
    cols_per = st.columns(4)
    for i, p in enumerate(PERIODOS):
        cargado_p = periodo_tiene_datos(year, p["id"])
        r_ex = next((x for x in reports_all if x.get("year", 2026)==year and x.get("establecimiento_id")==eid_sel and x.get("reporte_id")==p["id"]), None)
        est_ex = estado_reporte_periodo(historico.get(p["id"], {}).get("establecimientos", {}), eid_sel, r_ex)
        icon_p = {"no_requiere_informe":"🟢","enviado":"✅","borrador":"📝","pendiente":"⬜","sin_carga":"🔒"}[est_ex]
        sel = st.session_state[f"per_{eid_sel}"] == p["id"] and cargado_p
        border = "3px solid #1F3864" if sel else "1px solid #e2e8f0"
        bg_p = {"no_requiere_informe":"#F0FDF4","enviado":"#F0FDF4","borrador":"#EFF6FF","pendiente":"white","sin_carga":"#F8FAFC"}[est_ex]
        tc_p = {"no_requiere_informe":"#166534","enviado":"#166534","borrador":"#1E40AF","pendiente":"#64748b","sin_carga":"#94A3B8"}[est_ex]
        with cols_per[i]:
            st.markdown(f"""
            <div style="background:{bg_p};border:{border};border-radius:10px;padding:12px 8px;text-align:center;opacity:{'1' if cargado_p else '.65'}">
                <div style="font-size:24px">{icon_p}</div>
                <div style="font-size:12px;font-weight:700;color:#1F3864;margin-top:4px">{p["label"]}</div>
                <div style="font-size:10px;color:#64748b">{p["periodo"]}</div>
                <div style="font-size:10px;color:#94a3b8">Plazo: {p["fecha_txt"]}</div>
                <div style="font-size:10px;font-weight:600;color:{tc_p};margin-top:4px">{est_ex.replace('_',' ').upper()}</div>
            </div>""", unsafe_allow_html=True)
            if cargado_p:
                if st.button(f"Selec. {p['label']}", key=f"selp_{p['id']}_{eid_sel}", use_container_width=True):
                    st.session_state[f"per_{eid_sel}"] = p["id"]
                    st.session_state.selected_report = p["id"]
                    apply_period_context(year, p["id"])
                    st.rerun()
            else:
                st.button(f"No habilitado", key=f"selp_disabled_{p['id']}_{eid_sel}", use_container_width=True, disabled=True)

    periodo_id = st.session_state[f"per_{eid_sel}"]
    if not periodo_tiene_datos(year, periodo_id):
        mensaje_periodo_sin_datos(year, periodo_id)
        return
    apply_period_context(year, periodo_id)
    # Refrescar datos del establecimiento según período seleccionado, sin arrastrar otro trimestre.
    estab = ESTABLECIMIENTOS.get(eid_sel, {})
    nivel = estab.get("nivel","verde")
    pinfo = next(p for p in PERIODOS if p["id"] == periodo_id)
    existing = next((r for r in reports_all if r.get("year", 2026)==year and r.get("establecimiento_id")==eid_sel and r.get("reporte_id")==periodo_id), None)

    st.markdown("<br>", unsafe_allow_html=True)
    if existing:
        estado_actual = existing.get("estado", "borrador")
        ec = "#166534" if estado_actual == "enviado" else "#1E40AF"
        eb = "#F0FDF4" if estado_actual == "enviado" else "#EFF6FF"
        ei = "✅" if estado_actual == "enviado" else "📝"
        msg_estado = "Reporte enviado y bloqueado para edición." if estado_actual == "enviado" else "Borrador disponible para edición."
        if estado_actual == "enviado" and existing.get("revision_pendiente"):
            ec, eb, ei = "#92400E", "#FFFBEB", "📥"
            msg_estado = "Recibido por SSMOCC con antecedentes pendientes de revisión."
        st.markdown(f"""
        <div style="background:{eb};border-radius:8px;padding:12px 16px;margin-bottom:12px;display:flex;align-items:center;gap:10px;border:1px solid {'#BBF7D0' if estado_actual == 'enviado' else '#BFDBFE'}">
            <span style="font-size:24px">{ei}</span>
            <div>
                <div style="font-size:13px;font-weight:800;color:{ec}">{pinfo["label"]} — {estado_actual.upper()}</div>
                <div style="font-size:11px;color:{ec}">Ingresado por {existing.get("usuario","")} · {existing.get("fecha_ingreso","")[:16]} · {msg_estado}</div>
            </div>
        </div>""", unsafe_allow_html=True)

        # Regla institucional: una vez enviado por el establecimiento, queda cerrado.
        # Solo el administrador puede devolverlo a borrador desde “Todos los reportes”.
        if estado_actual == "enviado" and user.get("rol") == "admin":
            render_review_status(existing)
        if estado_actual == "enviado" and user.get("rol") != "admin":
            if existing.get("revision_pendiente"):
                render_review_status(existing)
            else:
                st.success(f"✅ El reporte {pinfo['label']} fue enviado exitosamente al SSMOCC.")
            st.markdown(f"""
            <div style="background:#F8FAFC;border:1px solid #E2E8F0;border-left:5px solid #64748B;border-radius:0 10px 10px 0;padding:16px 18px;margin:12px 0;color:#334155;line-height:1.6">
                <div style="font-size:14px;font-weight:800;margin-bottom:4px">🔒 Reporte cerrado para edición</div>
                <div style="font-size:12px">
                    El antecedente ya fue remitido para el período <strong>{year} · {pinfo['label']} · {pinfo['periodo']}</strong>.
                    Para evitar modificaciones posteriores al envío, el formulario queda bloqueado.
                    <br><br>
                    Si el reporte fue enviado con algún error, el establecimiento deberá solicitar por correo al administrador SSMOCC la habilitación del período para corrección.
                </div>
            </div>
            """, unsafe_allow_html=True)
            with st.expander("📄 Vista previa del Anexo N°1 MINSAL", expanded=True):
                render_anexo_minsal_preview(existing, year, pinfo)
            render_readonly(existing)
            return

    st.markdown(f'''
    <div style="background:#1F3864;border-radius:8px 8px 0 0;padding:12px 20px">
        <div style="font-size:14px;font-weight:700;color:white">📋 {pinfo["label"]} — {pinfo["periodo"]}</div>
        <div style="font-size:11px;color:rgba(255,255,255,.5);margin-top:2px">Plazo: {pinfo["fecha_txt"]}</div>
    </div>''', unsafe_allow_html=True)

    with st.form(f"frm_{year}_{eid_sel}_{periodo_id}", clear_on_submit=False):

        st.markdown('''<div style="background:#EFF6FF;border-left:4px solid #1F3864;border-radius:0 6px 6px 0;padding:10px 16px;margin:12px 0 10px">
            <div style="font-size:13px;font-weight:700;color:#1F3864">1 · Principales causas del resultado observado</div>
            <div style="font-size:11px;color:#3B82F6;margin-top:2px">Seleccione todas las causales aplicables y describa el contexto</div>
        </div>''', unsafe_allow_html=True)

        _dc = [c for c in (existing.get("causas_sel",[]) if existing else []) if c in CAUSALES]
        causas_sel = st.multiselect("Causales de Trato Directo *", CAUSALES, default=_dc, help="Seleccione las causales que correspondan a las compras del período y sus respaldos. Explique el contexto en la descripción.")
        causas_desc = st.text_area("Descripción detallada *", value=existing.get("causas_desc","") if existing else "", height=110,
                                   placeholder="Describa las causas específicas del período...", help="Explique las causas específicas y por qué se utilizó el trato directo. Identifique bienes o servicios y circunstancias relevantes.")

        st.markdown('<div style="font-size:12px;font-weight:600;color:#374151;margin:10px 0 4px">Datos cuantitativos</div>', unsafe_allow_html=True)
        c1,c2,c3 = st.columns(3)
        monto_td = c1.number_input("💰 Monto TD ($CLP)", min_value=0, step=1_000_000, value=int(existing["monto_td"]) if existing and existing.get("monto_td") is not None else None, format="%d", help="Ingrese el monto de trato directo del período en pesos chilenos. Use el mismo criterio y período de la base informada.")
        n_proc   = c2.number_input("📦 N° procesos TD", min_value=0, step=1, value=int(existing["n_proc"]) if existing and existing.get("n_proc") is not None else None, help="Ingrese la cantidad de procesos de trato directo del período. Distinga procesos de líneas de productos u órdenes de compra.")
        pct_per  = c3.number_input("📊 % TD período MINSAL", min_value=0.0, max_value=100.0, step=0.01,
                                   value=float(existing.get("pct_per",estab.get("pct_2026",0.0))) if existing else float(estab.get("pct_2026",0.0)), format="%.2f", help="Revise el porcentaje correspondiente al período cargado. No mezcle cifras de otro trimestre ni sustituya porcentajes por montos.")

        st.markdown('''<div style="background:#F0FDF4;border-left:4px solid #22C55E;border-radius:0 6px 6px 0;padding:10px 16px;margin:16px 0 10px">
            <div style="font-size:13px;font-weight:700;color:#166534">2 · Medidas implementadas</div>
            <div style="font-size:11px;color:#16A34A;margin-top:2px">Acciones ejecutadas para reducir el uso del Trato Directo</div>
        </div>''', unsafe_allow_html=True)

        med_labels = {"pac":("📅","Actualización Plan Anual de Compras"),"lic":("📄","Inicio procesos licitatorios"),
                      "cm":("🛒","Migración a Convenio Marco"),"cenabast":("🏥","Gestión CENABAST"),
                      "cap":("📚","Capacitación equipo (Ley 21.634, actualiza Ley 19.886)"),"venc":("⏰","Control vencimiento contratos")}
        ex_med = existing.get("medidas",{}) if existing else {}
        med_sel = {}
        cols_m = st.columns(3)
        for i,(k,(icon_m,lbl)) in enumerate(med_labels.items()):
            med_sel[k] = cols_m[i%3].checkbox(f"{icon_m} {lbl}", value=ex_med.get(k,False), key=f"m_{k}", help="Marque solo las medidas que ya se hayan ejecutado durante el período. Describa su resultado en el campo de medidas.")
        med_desc = st.text_area("Descripción adicional de medidas", value=existing.get("med_desc","") if existing else "", height=80,
                                placeholder="Describa el resultado de las acciones y el impacto observado...", help="Describa las medidas ejecutadas y sus resultados. Distinga acciones realizadas de las que todavía están planificadas.")

        st.markdown('''<div style="background:#FFF7ED;border-left:4px solid #F59E0B;border-radius:0 6px 6px 0;padding:10px 16px;margin:16px 0 10px">
            <div style="font-size:13px;font-weight:700;color:#92400E">3 · Compromisos para el próximo período</div>
            <div style="font-size:11px;color:#D97706;margin-top:2px">Acciones concretas con plazos verificables</div>
        </div>''', unsafe_allow_html=True)

        compromisos = st.text_area("Compromisos adoptados *", value=existing.get("compromisos","") if existing else "", height=110,
                                   placeholder="1. Iniciar licitación para [insumo] antes del [fecha]", help="Resuma las acciones que se comprometen para mejorar el resultado. Detállelas después en la tabla, con responsable, plazo y avance.")
        c4,c5 = st.columns(2)
        meta_prox  = c4.number_input("🎯 Meta % TD próximo período", min_value=0.0, max_value=100.0, step=0.5,
                                     value=float(existing["meta_prox"]) if existing and existing.get("meta_prox") is not None else None, format="%.1f", help="Ingrese el porcentaje que el establecimiento se propone alcanzar. Es un compromiso de gestión, no una modificación del indicador oficial.")
        fecha_comp = c5.date_input("📆 Fecha comprometida",
                                   value=date_value(existing.get("fecha_comp")) if existing else None, help="Indique la fecha del compromiso general. Cada acción de la tabla debe incluir además su plazo específico.")

        st.markdown('''<div style="background:#F8FAFC;border-left:4px solid #64748B;border-radius:0 6px 6px 0;padding:10px 16px;margin:16px 0 10px">
            <div style="font-size:13px;font-weight:700;color:#374151">4 · Responsable del reporte</div>
        </div>''', unsafe_allow_html=True)

        c6,c7,c8 = st.columns(3)
        resp_nombre = c6.text_input("👤 Nombre completo", value=existing.get("resp_nombre",user["nombre"]) if existing else user["nombre"], help="Identifique a la persona responsable de entregar y coordinar este reporte.")
        resp_cargo  = c7.text_input("💼 Cargo", value=existing.get("resp_cargo","Jefe/a de Abastecimiento") if existing else "Jefe/a de Abastecimiento", help="Indique el cargo del responsable del reporte.")
        resp_email  = c8.text_input("📧 Correo", value=existing.get("resp_email",user.get("email","")) if existing else user.get("email",""), help="Ingrese el correo institucional del responsable para consultas sobre los antecedentes.")
        obs = st.text_area("💬 Observaciones (opcional)", value=existing.get("obs","") if existing else "", height=60, help="Agregue aclaraciones necesarias para interpretar el reporte. No reemplace con este campo las causas, medidas o compromisos solicitados.")

        anteriores = [r for r in reports_all if r.get("establecimiento_id") == eid_sel
                      and (int(r.get("year",2026)), r.get("reporte_id", "R1")) < (int(year), periodo_id)]
        formato_tipo = render_complement(existing or {}, nivel, f"ft_{year}_{eid_sel}_{periodo_id}", year, periodo_id, anteriores)

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown('''<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-left:4px solid #1F3864;border-radius:0 8px 8px 0;padding:10px 14px;margin-bottom:10px;font-size:11px;color:#1E3A8A;line-height:1.5">
            ✍️ <strong>Corrector ortográfico básico activado:</strong> al guardar o enviar, SIMOTD ajustará automáticamente espacios, puntuación, mayúsculas iniciales y términos frecuentes de redacción institucional.
        </div>''', unsafe_allow_html=True)

        st.markdown('''<div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:10px 14px;margin-bottom:10px;font-size:11px;color:#64748b">
            <strong>* Obligatorios para enviar.</strong> Puedes guardar como borrador y completar después.<br>
            El envío al SSMOCC registra la recepción para revisión interna. Los plazos aún no definidos y las OC identificadas cuyo mecanismo siga pendiente quedarán observados; deben completarse antes de consolidar el envío a MINSAL.
        </div>''', unsafe_allow_html=True)

        cg,ce,_ = st.columns([1,1,2])
        guardar = cg.form_submit_button("💾  Guardar borrador", use_container_width=True)
        enviar  = ce.form_submit_button("📤  Enviar a SSMOCC",  use_container_width=True, type="primary")

        if guardar or enviar:
            ok = True
            if enviar:
                errs = []
                if not causas_sel:          errs.append("⚠️ Seleccione al menos una causal.")
                if not causas_desc.strip(): errs.append("⚠️ Complete la descripción de causas.")
                if not compromisos.strip(): errs.append("⚠️ Complete los compromisos.")
                if not resp_nombre.strip(): errs.append("⚠️ Ingrese el nombre del responsable.")
                capture_errors, _ = submission_issues({"formato_tipo": formato_tipo}, estab)
                errs.extend(capture_errors)
                if errs:
                    for e in errs: st.error(e)
                    ok = False
            if ok:
                textos_corregidos = aplicar_corrector_reporte({
                    "causas_desc": causas_desc,
                    "med_desc": med_desc,
                    "compromisos": compromisos,
                    "obs": obs,
                })
                data = {"year":year,"establecimiento_id":eid_sel,"establecimiento_nombre":estab["nombre"],"reporte_id":periodo_id,"periodo":pinfo["periodo"],"periodo_label":pinfo["label"],"nivel_riesgo":nivel,"pct_2026":estab.get("pct_2026"),"pct_2025":estab.get("pct_2025"),"pct_per":pct_per,"monto_td":monto_td,"n_proc":n_proc,"causas_sel":causas_sel,"causas_desc":textos_corregidos["causas_desc"],"medidas":med_sel,"med_desc":textos_corregidos["med_desc"],"compromisos":textos_corregidos["compromisos"],"meta_prox":meta_prox,"fecha_comp":text(fecha_comp),"resp_nombre":resp_nombre.strip(),"resp_cargo":resp_cargo.strip(),"resp_email":resp_email.strip(),"obs":textos_corregidos["obs"],"estado":"enviado" if enviar else "borrador","usuario":user["username"],"fecha_ingreso":str(datetime.datetime.now().isoformat(timespec="seconds"))}
                data["formato_tipo"] = formato_tipo
                data["formato_version"] = 2
                # Mantener trazabilidad si el reporte fue habilitado por el administrador y luego corregido.
                if existing:
                    for keep_key in ["bitacora", "habilitado_por", "habilitado_nombre", "fecha_habilitacion", "motivo_habilitacion"]:
                        if keep_key in existing:
                            data[keep_key] = existing.get(keep_key)

                if enviar:
                    cerrar_reporte_enviado(data, "Envía reporte" if not existing else "Reenvía reporte corregido")
                    try:
                        upsert_report(data)
                    except PersistenceError as error:
                        st.error(str(error)); return
                    if data.get("revision_pendiente"):
                        render_review_status(data)
                    else:
                        st.success(f"✅ **Reporte {pinfo['label']}** enviado exitosamente. Quedó bloqueado para edición y con corrección ortográfica básica aplicada.")
                        st.balloons()
                else:
                    data["bloqueado"] = False
                    _append_audit_entry(data, "Guarda borrador", "Borrador actualizado por el establecimiento/administrador.")
                    try:
                        upsert_report(data)
                    except PersistenceError as error:
                        st.error(str(error)); return
                    st.info("💾 Borrador guardado correctamente con corrección ortográfica básica aplicada.")
                st.rerun()


def pg_actualizar_datos():
    """Página para cargar datos oficiales MINSAL por Año + Período, con trazabilidad histórica."""
    if st.session_state.user["rol"] != "admin":
        st.error("Solo administradores."); return
    page_header("Carga Oficial MINSAL", "Carga histórica por año y período · dashboard, boletín y Excel se actualizan automáticamente")
    st.markdown("""<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-left:4px solid #1F3864;border-radius:0 8px 8px 0;padding:12px 16px;margin-bottom:16px"><div style="font-size:13px;font-weight:700;color:#1F3864;margin-bottom:6px">📋 Flujo institucional de actualización</div><div style="font-size:12px;color:#1E40AF;line-height:1.7">Selecciona <strong>año + período</strong>, sube el CSV oficial MINSAL y confirma la carga.<br>La información queda archivada históricamente y puede reutilizarse para dashboard, boletín ejecutivo y Excel MINSAL.<br><strong>Los reportes ingresados por los establecimientos se mantienen separados por período.</strong></div></div>""", unsafe_allow_html=True)
    c1, c2 = st.columns([1, 2])
    with c1:
        year = st.selectbox("Año de reporte", list(range(2026, 2031)), index=0)
    with c2:
        reporte_id = st.selectbox("Período", [p["id"] for p in PERIODOS], format_func=lambda x: f"{get_periodo_info(x)['label']} — {get_periodo_info(x)['periodo']} · entrega {get_periodo_info(x)['fecha_txt']}")
    st.subheader(f"Estado actual — {periodo_display(year, reporte_id)}")
    apply_period_context(year, reporte_id)
    import pandas as pd
    if not periodo_tiene_datos(year, reporte_id):
        mensaje_periodo_sin_datos(year, reporte_id, detalle=False)
    else:
        rows_act = []
        for eid, e in ESTABLECIMIENTOS.items():
            rows_act.append({"Establecimiento": e["nombre_corto"], "Nivel": e["nivel"].capitalize(), "% TD 2026": f"{e['pct_2026']:.2f}%", "% TD 2025": f"{e['pct_2025']:.2f}%", "Brecha": f"{e['brecha']:+.2f} pp", "Denominador ($)": f"${e['denominador']:,.0f}", "Numerador ($)": f"${e['numerador']:,.0f}", "Última actualización": e.get("ultima_actualizacion", "Sin carga histórica")})
        st.dataframe(pd.DataFrame(rows_act), use_container_width=True, hide_index=True)
    st.markdown("---")
    st.subheader("📤 Subir CSV oficial MINSAL")
    st.markdown("""<div style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:12px 14px;margin-bottom:12px;font-size:12px;color:#92400E"><strong>Formato esperado:</strong> CSV con separador <code>;</code> y columnas: <code>Codigo DEIS · RUT · Establecimiento · Servicio de Salud · Denominador · Numerador · % Trato Directo 2026 · % Trato Directo periodo equivalente 2025 · Brecha vs meta · Variacion vs 2025 · Nivel de riesgo</code>.</div>""", unsafe_allow_html=True)
    uploaded = st.file_uploader("Seleccionar archivo CSV del MINSAL", type=["csv"])
    if uploaded:
        try:
            file_bytes = uploaded.read()
            updates, errors, rows_found = parse_csv_minsal(file_bytes)
            st.success(f"Archivo leído correctamente: {rows_found} establecimiento(s) reconocidos.")
            if errors:
                with st.expander(f"⚠️ {len(errors)} advertencia(s)"):
                    for e in errors: st.warning(e)
            if updates:
                preview_rows = []
                for eid, vals in updates.items():
                    e_old = ESTABLECIMIENTOS.get(eid, {})
                    preview_rows.append({"Establecimiento": e_old.get("nombre_corto", eid), "% TD nuevo": f"{vals['pct_2026']:.2f}%", "% TD anterior período activo": f"{e_old.get('pct_2026',0):.2f}%", "Variación": f"{vals['pct_2026']-e_old.get('pct_2026',0):+.2f} pp", "Nivel nuevo": vals["nivel"].capitalize(), "Nivel anterior": e_old.get("nivel","").capitalize()})
                st.markdown("**Vista previa antes de guardar:**")
                st.dataframe(pd.DataFrame(preview_rows), use_container_width=True, hide_index=True)
                col1, col2 = st.columns([1, 3])
                with col1:
                    if st.button("✅ Confirmar carga histórica", type="primary", use_container_width=True):
                        save_datos_periodo(year, reporte_id, updates, uploaded.name)
                        save_datos_minsal(updates)
                        st.session_state.selected_year = year
                        st.session_state.selected_report = reporte_id
                        apply_period_context(year, reporte_id)
                        st.success(f"Datos guardados para {periodo_display(year, reporte_id)}.")
                        st.info("Ya puedes revisar el dashboard, generar el boletín y exportar el Excel MINSAL.")
                        st.rerun()
                with col2:
                    st.markdown(f"<div style='padding:8px 0;font-size:12px;color:#64748b'>Esta carga quedará archivada como <b>{periodo_display(year, reporte_id)}</b>. No sobrescribe otros períodos.</div>", unsafe_allow_html=True)
            else:
                st.error("No se reconoció ningún establecimiento SSMOCC en el CSV.")
        except Exception as ex:
            st.error(f"Error al leer el archivo: {ex}")
    st.markdown("---")
    data = load_datos_periodos()
    st.subheader("📚 Cargas históricas registradas")
    hist = []
    for y, periods in sorted(data.items()):
        for rid, obj in periods.items():
            meta = obj.get("metadata", {})
            hist.append({"Año": y, "Período": f"{rid} — {get_periodo_info(rid)['periodo']}", "Establecimientos": meta.get("establecimientos", len(obj.get("establecimientos", {}))), "Fuente": meta.get("fuente", "—"), "Fecha carga": meta.get("fecha_carga", "—")})
    if hist:
        st.dataframe(pd.DataFrame(hist), use_container_width=True, hide_index=True)
    else:
        st.info("Aún no existen cargas históricas. La primera carga creará la base del período.")


def _resumen_establecimientos_df():
    import pandas as pd
    return pd.DataFrame([{"Establecimiento": e["nombre_corto"], "Nivel": e["nivel"].capitalize(), "% TD 2026": e["pct_2026"], "% TD 2025": e["pct_2025"], "Brecha pp": e["brecha"], "Variación pp": e["variacion"], "Numerador": e["numerador"], "Denominador": e["denominador"]} for e in ESTABLECIMIENTOS.values()]).sort_values("% TD 2026", ascending=False)


def generar_boletin_html(year:int, reporte_id:str):
    apply_period_context(year, reporte_id)
    pinfo = get_periodo_info(reporte_id)
    total_num = sum(e["numerador"] for e in ESTABLECIMIENTOS.values())
    total_den = sum(e["denominador"] for e in ESTABLECIMIENTOS.values())
    pct = round(total_num/total_den*100, 2) if total_den else 0
    rojos = [e for e in ESTABLECIMIENTOS.values() if e["nivel"] == "rojo"]
    amarillos = [e for e in ESTABLECIMIENTOS.values() if e["nivel"] == "amarillo"]
    verdes = [e for e in ESTABLECIMIENTOS.values() if e["nivel"] == "verde"]
    rows = "".join([f"<tr><td>{e['nombre_corto']}</td><td>{e['pct_2026']:.2f}%</td><td>{e['pct_2025']:.2f}%</td><td>{e['brecha']:+.2f}</td><td><b>{e['nivel'].capitalize()}</b></td></tr>" for e in sorted(ESTABLECIMIENTOS.values(), key=lambda x: -x['pct_2026'])])
    fecha = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    return f"""<!doctype html><html><head><meta charset='utf-8'><title>Boletín TD SSMOCC</title><style>body{{font-family:Arial,sans-serif;margin:0;background:#f8fafc;color:#0f172a}}.cover{{background:#1F3864;color:white;padding:34px 46px;border-bottom:8px solid #C0392B}}.cover h1{{margin:0;font-size:30px}}.wrap{{padding:26px 46px}}.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}.card{{background:white;border:1px solid #e2e8f0;border-top:4px solid #1F3864;border-radius:10px;padding:16px}}.lbl{{font-size:11px;color:#64748b;text-transform:uppercase}}.val{{font-size:26px;font-weight:800;color:#1F3864;margin-top:6px}}table{{width:100%;border-collapse:collapse;background:white;margin-top:18px}}th{{background:#1F3864;color:white;text-align:left;padding:10px;font-size:12px}}td{{border-bottom:1px solid #e2e8f0;padding:9px;font-size:12px}}.box{{background:white;border-left:5px solid #C0392B;padding:14px;margin:18px 0;border-radius:6px}}</style></head><body><div class='cover'><h1>Boletín Ejecutivo · Indicador Trato Directo</h1><p>Servicio de Salud Metropolitano Occidente · {year} · {pinfo['periodo']} · plazo MINSAL {pinfo['fecha_txt']}</p></div><div class='wrap'><div class='kpis'><div class='card'><div class='lbl'>% TD SSMOCC</div><div class='val'>{pct:.2f}%</div></div><div class='card'><div class='lbl'>Numerador</div><div class='val'>${total_num/1e9:.1f} MM</div></div><div class='card'><div class='lbl'>Denominador</div><div class='val'>${total_den/1e9:.1f} MM</div></div><div class='card'><div class='lbl'>Semáforo</div><div class='val'>{len(rojos)} R · {len(amarillos)} A · {len(verdes)} V</div></div></div><div class='box'><b>Resumen ejecutivo:</b> El indicador consolidado del Servicio alcanza <b>{pct:.2f}%</b>, con meta institucional de referencia ≤16%. Los establecimientos en nivel rojo y amarillo requieren análisis de causas, medidas correctivas y compromisos para el siguiente período.</div><h2>Ranking por establecimiento</h2><table><thead><tr><th>Establecimiento</th><th>% TD 2026</th><th>% TD 2025</th><th>Brecha pp</th><th>Nivel</th></tr></thead><tbody>{rows}</tbody></table><h2>Recomendaciones de gestión</h2><ul><li>Priorizar revisión de establecimientos en rojo.</li><li>Migrar compras recurrentes a mecanismos competitivos o convenios disponibles.</li><li>Controlar vencimiento de contratos y plan anual de compras.</li><li>Revisar compromisos pendientes antes de la siguiente fecha de reporte.</li></ul><p style='font-size:11px;color:#64748b'>Generado automáticamente por Monitor TD SSMOCC · {fecha}</p></div></body></html>"""


def pg_boletines():
    if st.session_state.user["rol"] != "admin": st.error("Solo administradores."); return
    import pandas as pd
    page_header("Boletines Ejecutivos", "Generación automática del boletín general del dashboard")
    year = st.session_state.get("selected_year", 2026)
    rid = st.session_state.get("selected_report", "R1")
    apply_period_context(year, rid)
    st.markdown(f"**Período activo:** {periodo_display(year, rid)}")
    if not periodo_tiene_datos(year, rid):
        mensaje_periodo_sin_datos(year, rid)
        st.stop()
    df = _resumen_establecimientos_df()
    st.dataframe(df, use_container_width=True, hide_index=True)
    html = generar_boletin_html(year, rid)
    fecha = datetime.datetime.now().strftime("%Y%m%d_%H%M")
    st.download_button("⬇️ Descargar boletín ejecutivo HTML", html.encode("utf-8"), f"Boletin_TD_SSMOCC_{year}_{rid}_{fecha}.html", "text/html", type="primary", use_container_width=True)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="Resumen dashboard", index=False)
    buf.seek(0)
    st.download_button("⬇️ Descargar respaldo Excel del boletín", buf, f"Boletin_TD_SSMOCC_{year}_{rid}_{fecha}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)


def pg_historico():
    if st.session_state.user["rol"] != "admin": st.error("Solo administradores."); return
    import pandas as pd
    page_header("Histórico y Comparativos", "Evolución por año y período")
    data = load_datos_periodos()
    rows = []
    for y, periods in sorted(data.items()):
        for rid, obj in sorted(periods.items()):
            ests = obj.get("establecimientos", {})
            den = sum(v.get("denominador",0) for v in ests.values())
            num = sum(v.get("numerador",0) for v in ests.values())
            rows.append({"Año": y, "Período": f"{rid} — {get_periodo_info(rid)['periodo']}", "% TD SSMOCC": round(num/den*100,2) if den else 0, "Rojo": sum(1 for v in ests.values() if v.get("nivel")=="rojo"), "Amarillo": sum(1 for v in ests.values() if v.get("nivel")=="amarillo"), "Verde": sum(1 for v in ests.values() if v.get("nivel")=="verde"), "Fecha carga": obj.get("metadata",{}).get("fecha_carga", "—")})
    if not rows:
        st.info("Aún no existen períodos cargados históricamente."); return
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)
    try:
        import plotly.express as px
        fig = px.line(df, x="Período", y="% TD SSMOCC", markers=True, title="Evolución % TD SSMOCC")
        fig.add_hline(y=16, line_dash="dash", line_color="#1F3864", annotation_text="Meta 16%")
        st.plotly_chart(fig, use_container_width=True)
    except Exception:
        pass



# ═══════════════════════════════════════════════════════════════════════
# PÁGINA EXPORTAR — ANEXO N°1 MINSAL OFICIAL
# Esta definición reemplaza la anterior y deja el Excel alineado al formato
# solicitado: solo establecimientos ROJO/AMARILLO que hayan entregado reporte.
# ═══════════════════════════════════════════════════════════════════════
def pg_formato_tipo(year, rid, pinfo, reports):
    import pandas as pd
    st.subheader("Formato Tipo completo — reporte consolidado")
    st.caption("Incluye indicadores, cotejo, antecedentes por riesgo, seguimiento, establecimientos adicionales, pendientes y validación. El envío y la firma institucional se gestionan después de la revisión.")
    path = DATA_DIR / "gestion_consolidado.json"
    all_meta = _load_json_persistent(path, path.name, {})
    key = f"{year}_{rid}"
    meta = all_meta.get(key, {})
    mandatory = {eid: e for eid, e in ESTABLECIMIENTOS.items() if e.get("nivel") in ["rojo", "amarillo"]}
    with st.form(f"consolidado_{key}"):
        c1, c2 = st.columns(2)
        remitente = c1.text_input("Nombre de quien remite", value=meta.get("remitente", ""), help="Nombre de la persona que remitirá el consolidado del Servicio a MINSAL.")
        cargo = c2.text_input("Cargo de quien remite", value=meta.get("cargo", ""), help="Cargo institucional de quien remitirá el consolidado.")
        correo = c1.text_input("Correo institucional de quien remite", value=meta.get("correo", ""), help="Correo de contacto para consultas sobre el consolidado del Servicio.")
        fecha_envio = c2.date_input("Fecha prevista de envío a MINSAL", value=date_value(meta.get("fecha_envio")), format="DD-MM-YYYY", help="Fecha prevista para remitir el documento después de su revisión y visado. Seleccionarla no realiza el envío.")
        visado_por = c1.text_input("Nombre de quien visa el consolidado", value=meta.get("visado_por", ""), help="Nombre de la autoridad que revisará y visará el documento. Registrarlo no constituye una firma ni aprobación.")
        fecha_visado = c2.date_input("Fecha del visado (complete cuando corresponda)", value=date_value(meta.get("fecha_visado")), format="DD-MM-YYYY", help="Complete la fecha cuando se haya realizado el visado institucional; puede dejarla vacía mientras está pendiente.")
        st.caption("La firma se incorpora al documento después de su revisión. Registrar un nombre no constituye un visado ni un envío a MINSAL.")
        controls = {r.get("establecimiento_id"): r for r in meta.get("pendientes", [])}
        records = [{"establecimiento_id": eid, "Establecimiento": e["nombre"], "Fecha estimada de entrega": controls.get(eid, {}).get("fecha", ""), "Observación": controls.get(eid, {}).get("observacion", "")} for eid, e in mandatory.items()]
        pending_editor = st.data_editor(pd.DataFrame(records, columns=["establecimiento_id", "Establecimiento", "Fecha estimada de entrega", "Observación"]),
            hide_index=True, use_container_width=True, disabled=["establecimiento_id", "Establecimiento"],
            column_config={"establecimiento_id": None}, key=f"pendientes_{key}")
        st.caption("Para antecedentes pendientes, indique fecha estimada AAAA-MM-DD y observación. Solo los casos pendientes se incorporarán a la sección 7.")
        if st.form_submit_button("Guardar identificación y control del consolidado", type="primary"):
            meta = {"remitente": remitente.strip(), "cargo": cargo.strip(), "correo": correo.strip(),
                    "fecha_envio": text(fecha_envio), "visado_por": visado_por.strip(), "fecha_visado": text(fecha_visado),
                    "pendientes": [{"establecimiento_id": row["establecimiento_id"], "fecha": text(row["Fecha estimada de entrega"]), "observacion": text(row["Observación"])} for row in pending_editor.to_dict("records")]}
            bad = [row for row in meta["pendientes"] if row["fecha"] and not date_value(row["fecha"])]
            if bad:
                st.error("Revise las fechas estimadas: utilice AAAA-MM-DD.")
            else:
                all_meta[key] = meta
                _save_json_persistent(path, path.name, all_meta)
                st.success("Identificación y control del consolidado guardados y verificados.")
    _, selected, indicators, comparisons, pending, warnings = format_tables(ESTABLECIMIENTOS, reports, year, rid, meta)
    if any(row[6] == "Pendiente" for row in comparisons):
        warnings.append("Revisión del Servicio: completar la sección 3 del documento consolidado antes del visado.")
    for field, label in [("remitente", "Nombre de quien remite"), ("cargo", "Cargo"), ("correo", "Correo"), ("fecha_envio", "Fecha prevista de envío")]:
        if not meta.get(field):
            warnings.append(f"Identificación del Servicio: falta {label.lower()}.")
    if warnings:
        st.warning("El consolidado requiere revisión. Puede descargar el borrador completo; los pendientes y datos faltantes quedarán identificados.")
        with st.expander(f"Revisar {len(warnings)} antecedente(s)"):
            for warning in warnings:
                st.write("• " + warning)
    else:
        st.success("Antecedentes completos para revisión y visado institucional.")
    st.caption("Los reportes previos se conservan. Si faltan los nuevos campos, un administrador puede habilitar su edición desde Todos los reportes, registrando el motivo.")
    mode = "BORRADOR — requiere completar o revisar antecedentes" if warnings else "PARA REVISIÓN Y VISADO INSTITUCIONAL"
    export_meta = dict(meta, export_estado=mode)
    content, _ = generate_docx(ESTABLECIMIENTOS, reports, year, rid, pinfo, export_meta)
    st.download_button("Descargar Formato Tipo completo en Word", content,
        f"SSMOCC_FormatoTipo_{year}_{rid}_{'borrador' if warnings else 'revision'}.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document", use_container_width=True, type="primary")


def pg_exportar():
    if st.session_state.user["rol"] != "admin":
        st.error("Solo administradores."); return
    import pandas as pd
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    page_header("Exportar reporte consolidado MINSAL", "Formato Tipo completo y Anexo N.º 1 de antecedentes por Servicio de Salud")
    reports = load_reports()
    year = st.session_state.get("selected_year", 2026)
    cargados = periodos_cargados(year)
    if not cargados:
        mensaje_periodo_sin_datos(year, "R1")
        st.info("El Anexo N°1 MINSAL queda bloqueado hasta cargar la primera base oficial del año.")
        return
    ps = st.selectbox(
        "Período",
        options=cargados,
        index=cargados.index(st.session_state.get("selected_report", cargados[0])) if st.session_state.get("selected_report", cargados[0]) in cargados else 0,
        format_func=lambda x: next(f"{p['label']} — {p['periodo']} (plazo: {p['fecha_txt']})" for p in PERIODOS if p["id"] == x)
    )
    pinfo = next(p for p in PERIODOS if p["id"] == ps)
    st.session_state.selected_report = ps
    st.session_state.selected_year = year
    apply_period_context(year, ps)
    if not periodo_tiene_datos(year, ps):
        mensaje_periodo_sin_datos(year, ps)
        st.info("El Anexo N°1 MINSAL queda bloqueado hasta cargar la base oficial del período. Así se evita exportar información del período anterior.")
        return

    pg_formato_tipo(year, ps, pinfo, reports)
    st.divider()
    st.subheader("Anexo N.º 1 — resumen complementario")

    # Solo deben reportar los establecimientos categorizados en rojo o amarillo.
    obligatorios = {eid: e for eid, e in ESTABLECIMIENTOS.items() if e.get("nivel") in ["rojo", "amarillo"]}
    enviados = []
    borradores = []
    pendientes = []

    for eid, e in obligatorios.items():
        r = next((x for x in reports if x.get("year", 2026) == year and x.get("establecimiento_id") == eid and x.get("reporte_id") == ps and x.get("estado") == "enviado"), None)
        b = next((x for x in reports if x.get("year", 2026) == year and x.get("establecimiento_id") == eid and x.get("reporte_id") == ps and x.get("estado") == "borrador"), None)
        if r:
            enviados.append(r)
        elif b:
            borradores.append(b)
        else:
            pendientes.append((eid, e))

    c1, c2, c3 = st.columns(3)
    c1.metric("Obligatorios rojo/amarillo", len(obligatorios))
    c2.metric("Reportes enviados", len(enviados))
    c3.metric("Pendientes", len(pendientes))

    st.markdown(f"""
    <div style="background:#EFF6FF;border:1px solid #BFDBFE;border-left:4px solid #1F3864;border-radius:0 8px 8px 0;padding:12px 16px;margin:10px 0 16px;font-size:12px;color:#1E40AF;line-height:1.6">
        Este módulo genera el <strong>Anexo N°1 MINSAL</strong> usando exclusivamente los antecedentes entregados por los establecimientos en categoría <strong>roja y amarilla</strong> para <strong>{year} · {pinfo['periodo']}</strong>.<br>
        Los establecimientos verdes quedan fuera del Anexo, salvo que el lineamiento solicite lo contrario.
    </div>
    """, unsafe_allow_html=True)

    def _texto_causas(r):
        return _anexo_texto_causas(r)

    def _texto_medidas(r):
        return _anexo_texto_medidas(r)

    rows = []
    for r in sorted(enviados, key=lambda x: (x.get("nivel_riesgo", ""), x.get("establecimiento_nombre", ""))):
        rows.append({
            "Servicio de salud": "Servicio de Salud Metropolitano Occidente",
            "Establecimiento": r.get("establecimiento_nombre", ""),
            "Nivel de Riesgo": r.get("nivel_riesgo", "").capitalize(),
            "Período informado": f"{year} · {r.get('periodo', pinfo['periodo'])}",
            "Principales causas": _texto_causas(r),
            "Medidas implementadas": _texto_medidas(r),
            "Compromisos": "\n".join(a.get("compromiso", "") for a in r.get("formato_tipo", {}).get("acciones", [])) or r.get("compromisos", ""),
            "Responsable": "\n".join(a.get("responsable", "") for a in r.get("formato_tipo", {}).get("acciones", [])) or (r.get("resp_nombre", "") + " - " + r.get("resp_cargo", "")).strip(" -"),
            "Fecha comprometida": "\n".join(a.get("plazo", "") for a in r.get("formato_tipo", {}).get("acciones", [])) or r.get("fecha_comp", ""),
        })

    cols_minsal = ["Servicio de salud", "Establecimiento", "Nivel de Riesgo", "Período informado", "Principales causas", "Medidas implementadas", "Compromisos", "Responsable", "Fecha comprometida"]

    if rows:
        df = pd.DataFrame(rows, columns=cols_minsal)
        st.markdown("**Vista previa del Anexo N°1 MINSAL**")
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        df = pd.DataFrame(columns=cols_minsal)
        st.warning("Aún no existen reportes enviados para establecimientos rojos/amarillos en este período.")

    if borradores:
        with st.expander(f"📝 {len(borradores)} reporte(s) en borrador, no incluidos en el Excel oficial"):
            for r in borradores:
                st.markdown(f"- **{r.get('establecimiento_nombre','')}** — {r.get('nivel_riesgo','').capitalize()}")
    if pendientes:
        with st.expander(f"⚠️ {len(pendientes)} establecimiento(s) pendiente(s) de enviar"):
            for eid, e in pendientes:
                st.markdown(f"- **{e['nombre']}** — {e['nivel'].capitalize()} ({e['pct_2026']:.2f}%)")

    # Construcción Excel con formato similar al Anexo del lineamiento.
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        # Hoja oficial exacta
        df.to_excel(w, sheet_name="Anexo N1 MINSAL", startrow=5, index=False)
        ws = w.book["Anexo N1 MINSAL"]
        ws.merge_cells("A1:I1")
        ws["A1"] = "6.    Anexo N° 1. Formato de entrega de antecedentes por Servicio de Salud"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A1"].alignment = Alignment(horizontal="center")
        ws.merge_cells("A3:I4")
        ws["A3"] = "Los antecedentes deberán ser remitidos utilizando el siguiente formato, con el propósito de estandarizar la información consolidada enviada por cada Servicio de Salud."
        ws["A3"].alignment = Alignment(wrap_text=True, vertical="center")
        ws["A3"].font = Font(size=12)

        header_fill = PatternFill("solid", fgColor="F3F4F6")
        thin = Side(style="thin", color="000000")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        for cell in ws[6]:
            cell.font = Font(bold=True, size=11)
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border
        for row in ws.iter_rows(min_row=7, max_row=ws.max_row, min_col=1, max_col=9):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = border
        widths = [20, 34, 16, 18, 38, 38, 38, 30, 20]
        for i, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.row_dimensions[1].height = 28
        ws.row_dimensions[3].height = 46
        ws.row_dimensions[6].height = 48
        for r in range(7, max(ws.max_row + 1, 8)):
            ws.row_dimensions[r].height = 72
        ws.freeze_panes = "A7"

        # Hoja de control interno SSMOCC
        control_rows = []
        for eid, e in obligatorios.items():
            estado = "Enviado" if any(r.get("establecimiento_id") == eid for r in enviados) else "Borrador" if any(r.get("establecimiento_id") == eid for r in borradores) else "Pendiente"
            control_rows.append({
                "Establecimiento": e["nombre"],
                "Nivel": e["nivel"].capitalize(),
                "% TD 2026": e.get("pct_2026", 0),
                "Estado reporte": estado,
                "Incluido Anexo": "Sí" if estado == "Enviado" else "No",
            })
        pd.DataFrame(control_rows).to_excel(w, sheet_name="Control interno", index=False)

    buf.seek(0)
    fecha = datetime.datetime.now().strftime("%Y%m%d_%H%M")
    st.download_button(
        "⬇️ Descargar Excel Anexo N°1 MINSAL",
        buf,
        f"SSMOCC_AnexoN1_MINSAL_{year}_{ps}_{fecha}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
        type="primary",
        disabled=df.empty,
    )

    csv_bytes = df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
    st.download_button(
        "⬇️ Descargar CSV Anexo N°1",
        csv_bytes,
        f"SSMOCC_AnexoN1_MINSAL_{year}_{ps}_{fecha}.csv",
        "text/csv",
        use_container_width=True,
        disabled=df.empty,
    )

# ═══════════════════════════════════════════════════════════════════════
# ROUTING
# ═══════════════════════════════════════════════════════════════════════
try:
    if st.session_state.user is None:
        page_login()
    else:
        render_topbar()
        pg = st.session_state.page
        if   pg == "dashboard":      pg_dashboard()
        elif pg == "mis_reportes":   pg_mis_reportes()
        elif pg == "todos_reportes": pg_todos_reportes()
        elif pg == "exportar":       pg_exportar()
        elif pg == "boletines":      pg_boletines()
        elif pg == "historico":      pg_historico()
        elif pg == "usuarios":       pg_usuarios()
        elif pg == "configuracion":   pg_configuracion()
        elif pg == "actualizar_datos": pg_actualizar_datos()
        else:                         pg_dashboard()
    
except PersistenceError as error:
    st.error(str(error))


