import streamlit as st
import pandas as pd
from nba_api.stats.static import players
from nba_api.stats.endpoints import playergamelog
import time

# --- CONFIGURACIÓN GLOBAL ---
st.set_page_config(page_title="NBA Pro Betting Model", page_icon="🏀", layout="wide")

# --- INICIALIZAR ESTADO (MEMORIA) ---
if 'ticket' not in st.session_state:
    st.session_state.ticket = []

# --- FUNCIONES AUXILIARES ---
def limpiar_minutos(val):
    """Convierte minutos '24:12' o '24' a float 24.2"""
    try:
        if isinstance(val, (int, float)): return float(val)
        val_str = str(val).strip()
        if ':' in val_str: return float(val_str.split(':')[0])
        else: return float(val_str)
    except: return 0.0

@st.cache_data(ttl=3600) # Caché de 1 hora
def obtener_datos_api(jugador, temporada):
    nba_players = players.find_players_by_full_name(jugador)
    if not nba_players: return None, "Jugador no encontrado"
    
    player_id = nba_players[0]['id']
    nombre = nba_players[0]['full_name']
    
    try:
        # Pequeña pausa para no saturar la API
        time.sleep(0.6)
        gamelog = playergamelog.PlayerGameLog(player_id=player_id, season=temporada)
        df = gamelog.get_data_frames()[0]
        return df, nombre
    except Exception as e:
        return None, f"Error de conexión API: {e}"

def procesar_estadisticas(df, stat_col, linea, n_partidos, min_minutos):
    # 1. Limpieza de minutos
    df['MIN_CLEAN'] = df['MIN'].apply(limpiar_minutos)
    
    # 2. Filtrar partidos válidos (Minutos)
    df_validos = df[df['MIN_CLEAN'] >= min_minutos].copy()
    
    # 3. Cortar los últimos N partidos
    ultimos_n = df_validos.head(n_partidos).copy()
    
    if len(ultimos_n) == 0:
        return None, 0, 0
    
    # 4. Cálculos
    overs = ultimos_n[ultimos_n[stat_col] > linea]
    hit_rate = len(overs) / len(ultimos_n)
    
    # 5. Splits (Local vs Visitante)
    ultimos_n['LOC_VIS'] = ultimos_n['MATCHUP'].apply(lambda x: '🏠 CASA' if 'vs.' in x else '✈️ FUERA')
    
    return ultimos_n, hit_rate, len(ultimos_n)

# --- INTERFAZ DE USUARIO ---
st.title("🏀 NBA Pro Betting Model")
st.markdown("Herramienta avanzada de análisis de valor (EV+) y simulación de combinadas.")

# Configuración global en Sidebar
with st.sidebar:
    st.header("⚙️ Configuración")
    temporada_input = st.selectbox("Temporada", ["2025-26", "2024-25"])
    st.divider()
    st.info("Desarrollado con Python & Streamlit")

# --- PESTAÑAS PRINCIPALES ---
tab1, tab2 = st.tabs(["🔍 Analizador Profundo (Single)", "🎫 Armador de Parlays (Combo)"])

# ==========================================
# PESTAÑA 1: ANALIZADOR INDIVIDUAL (Deep Dive)
# ==========================================
with tab1:
    col1, col2 = st.columns([1, 2])
    
    with col1:
        st.subheader("Datos del Jugador")
        p1_jugador = st.text_input("Nombre del Jugador", "Luka doncic", key="p1_name")
        
        stat_options = {"Puntos (PTS)": "PTS", "Rebotes (REB)": "REB", "Asistencias (AST)": "AST", "Triples (FG3M)": "FG3M"}
        p1_stat_label = st.selectbox("Estadística", list(stat_options.keys()), key="p1_stat")
        p1_stat_col = stat_options[p1_stat_label]
        
        c_linea, c_cuota = st.columns(2)
        p1_linea = c_linea.number_input("Línea", value=29.5, step=0.5, key="p1_linea")
        p1_cuota = c_cuota.number_input("Cuota", value=1.85, step=0.01, key="p1_cuota")
        
        st.markdown("---")
        p1_games = st.slider("Partidos a analizar", 5, 50, 10, key="p1_games")
        p1_min = st.slider("Minutos mínimos", 0, 40, 15, key="p1_min")
        
        btn_analizar = st.button("🔎 Analizar Detalladamente", type="primary")

    with col2:
        if btn_analizar:
            with st.spinner(f"Analizando a {p1_jugador}..."):
                df_raw, nombre_real = obtener_datos_api(p1_jugador, temporada_input)
                
                if df_raw is None:
                    st.error(nombre_real)
                else:
                    df_proc, hit_rate, cant = procesar_estadisticas(df_raw, p1_stat_col, p1_linea, p1_games, p1_min)
                    
                    if df_proc is None:
                        st.warning("No hay partidos suficientes con esos filtros.")
                    else:
                        # --- RESULTADOS PESTAÑA 1 ---
                        ev = (hit_rate * p1_cuota) - 1
                        prob_impl = 1 / p1_cuota
                        
                        st.subheader(f"Resultados: {nombre_real} ({p1_stat_col})")
                        
                        # Métricas Principales
                        m1, m2, m3 = st.columns(3)
                        m1.metric("Hit Rate (Tu Probabilidad)", f"{hit_rate*100:.1f}%", help=f"Superó la línea en {int(hit_rate*cant)} de {cant} partidos.")
                        m2.metric("Probabilidad Implícita (Casa)", f"{prob_impl*100:.1f}%")
                        m3.metric("Valor Esperado (EV)", f"{ev*100:.1f}%", delta_color="normal", 
                                  delta="Rentable" if ev > 0 else "No Rentable")

                        # Gráfico de Tendencia
                        st.markdown("### 📈 Tendencia Reciente")
                        chart_data = df_proc[['GAME_DATE', p1_stat_col]].copy()
                        chart_data['GAME_DATE'] = pd.to_datetime(chart_data['GAME_DATE'])
                        chart_data = chart_data.set_index('GAME_DATE').sort_index()
                        
                        st.line_chart(chart_data)
                        st.caption(f"Línea de apuesta: {p1_linea}")

                        # Splits Casa/Fuera
                        st.markdown("### 🏠 Splits: Casa vs Visitante")
                        promedios = df_proc.groupby('LOC_VIS')[p1_stat_col].mean()
                        
                        s1, s2 = st.columns(2)
                        val_casa = promedios.get('🏠 CASA', 0)
                        val_fuera = promedios.get('✈️ FUERA', 0)
                        
                        s1.metric("Promedio en Casa", f"{val_casa:.1f}")
                        s2.metric("Promedio de Visita", f"{val_fuera:.1f}")
                        
                        if abs(val_casa - val_fuera) > 3:
                            st.info(f"💡 DATO CLAVE: Hay mucha diferencia ({abs(val_casa-val_fuera):.1f}) dependiendo de dónde juega.")

# ==========================================
# PESTAÑA 2: ARMADOR DE PARLAYS (Simulador)
# ==========================================
with tab2:
    st.subheader("Simulador de Combinadas (Parlays)")
    col_form, col_ticket = st.columns([1, 2])
    
    # --- COLUMNA IZQUIERDA: FORMULARIO ---
    with col_form:
        with st.form("parlay_form"):
            st.markdown("**Agregar Selección**")
            p2_jugador = st.text_input("Jugador", "Stephen Curry")
            
            p2_stat_label = st.selectbox("Stat", list(stat_options.keys()))
            p2_stat_col = stat_options[p2_stat_label]
            
            c1, c2 = st.columns(2)
            p2_linea = c1.number_input("Línea", min_value=0.5, max_value=100.0, value=25.5, step=0.5)
            p2_cuota = c2.number_input("Cuota", min_value=1.01, max_value=50.0, value=1.85, step=0.01)
            
            st.markdown("---")
            p2_games = st.slider("Muestra (Partidos)", 5, 30, 10)
            p2_min = st.slider("Mins Mínimos", 0, 40, 15)
            
            add_btn = st.form_submit_button("➕ Agregar al Ticket")
            
            if add_btn:
                df_raw, nombre_real = obtener_datos_api(p2_jugador, temporada_input)
                if df_raw is not None:
                    df_proc, hit_rate, cant = procesar_estadisticas(df_raw, p2_stat_col, p2_linea, p2_games, p2_min)
                    
                    if df_proc is not None:
                        item = {
                            "Jugador": nombre_real,
                            "Stat": p2_stat_col,
                            "Línea": p2_linea,
                            "Cuota": p2_cuota,
                            "Prob_Real": hit_rate,
                            "Muestra": cant
                        }
                        st.session_state.ticket.append(item)
                        st.success(f"Agregado: {nombre_real}")
                    else:
                        st.warning("Datos insuficientes.")
                else:
                    st.error("Jugador no encontrado.")

    # --- COLUMNA DERECHA: EL TICKET INTERACTIVO ---
    with col_ticket:
        if len(st.session_state.ticket) > 0:
            st.markdown("### 🎫 Tu Ticket Actual")
            st.info("Revisa tus selecciones. Elimina las que no te convenzan.")

            # ENCABEZADOS DE LA TABLA "MANUAL"
            h1, h2, h3, h4, h5 = st.columns([3, 1.5, 1.5, 1.5, 0.5])
            h1.markdown("**Jugador / Stat**")
            h2.markdown("**Línea**")
            h3.markdown("**Cuota**")
            h4.markdown("**Prob.**")
            h5.markdown("") 

            st.markdown("---")

            # --- BUCLE PARA GENERAR FILAS ---
            for i, item in enumerate(st.session_state.ticket):
                c1, c2, c3, c4, c5 = st.columns([3, 1.5, 1.5, 1.5, 0.5])
                
                # Datos
                c1.write(f"{item['Jugador']}")
                c1.caption(f"{item['Stat']}")
                c2.write(f"> {item['Línea']}")
                c3.write(f"{item['Cuota']:.2f}")
                
                # Probabilidad con color
                prob_pct = item['Prob_Real'] * 100
                c4.write(f"{prob_pct:.1f}%")
                
                # BOTÓN DE ELIMINAR
                if c5.button("❌", key=f"del_{i}", help="Eliminar esta línea"):
                    st.session_state.ticket.pop(i)
                    st.rerun()

            st.markdown("---")
            
            # --- CÁLCULOS FINALES ---
            ticket_df = pd.DataFrame(st.session_state.ticket)
            cuota_total = ticket_df['Cuota'].prod()
            prob_real_total = ticket_df['Prob_Real'].prod()
            ev_total = (prob_real_total * cuota_total) - 1
            fair_odds = 1 / prob_real_total if prob_real_total > 0 else 0

            # Métricas
            col_res1, col_res2, col_res3 = st.columns(3)
            col_res1.metric("Cuota Combinada", f"{cuota_total:.2f}")
            col_res2.metric("Probabilidad Real", f"{prob_real_total*100:.2f}%")
            col_res3.metric("EV Total", f"{ev_total*100:.1f}%", delta_color="normal",
                            delta="Rentable" if ev_total > 0 else "Malo")

            if ev_total > 0.10:
                st.success(f"🔥 **VALOR ALTO:** La cuota justa debería ser {fair_odds:.2f}. ¡Tienes ventaja!")
            elif ev_total < -0.10:
                st.error(f"💀 **NO RENTABLE:** Estás pagando mucho riesgo. La cuota justa es {fair_odds:.2f}.")

            # Botón para borrar todo
            if st.button("🗑️ Vaciar Todo el Ticket"):
                st.session_state.ticket = []
                st.rerun()
            
        else:
            st.info("👈 Usa el formulario de la izquierda para agregar apuestas.")