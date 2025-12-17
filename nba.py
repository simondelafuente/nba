import streamlit as st
import pandas as pd
from nba_api.stats.static import players
from nba_api.stats.endpoints import playergamelog
import time
import os
from datetime import datetime

# --- CONFIGURACIÓN GLOBAL ---
st.set_page_config(page_title="NBA Pro Betting System", page_icon="🏀", layout="wide")

# --- GESTIÓN DE ARCHIVOS (CSV LOCAL) ---
FILE_HISTORIAL = "historial_apuestas.csv"

def cargar_historial():
    if not os.path.exists(FILE_HISTORIAL):
        # Crear estructura inicial si no existe
        df = pd.DataFrame(columns=["Fecha", "Tipo", "Detalle", "Cuota", "Apostado", "Ganancia_Potencial", "Estado", "Resultado_Neto"])
        df.to_csv(FILE_HISTORIAL, index=False)
        return df
    try:
        # Leer asegurando que no haya caché
        return pd.read_csv(FILE_HISTORIAL)
    except pd.errors.EmptyDataError:
        # Si el archivo existe pero está vacío (corrupto), lo reiniciamos
        df = pd.DataFrame(columns=["Fecha", "Tipo", "Detalle", "Cuota", "Apostado", "Ganancia_Potencial", "Estado", "Resultado_Neto"])
        df.to_csv(FILE_HISTORIAL, index=False)
        return df

def guardar_historial(df):
    df.to_csv(FILE_HISTORIAL, index=False)

# --- FUNCIONES NBA ---
def limpiar_minutos(val):
    try:
        if isinstance(val, (int, float)): return float(val)
        val_str = str(val).strip()
        if ':' in val_str: return float(val_str.split(':')[0])
        else: return float(val_str)
    except: return 0.0

@st.cache_data(ttl=3600)
def obtener_datos_api(jugador, temporada):
    nba_players = players.find_players_by_full_name(jugador)
    if not nba_players: return None, "Jugador no encontrado"
    player_id = nba_players[0]['id']
    nombre = nba_players[0]['full_name']
    try:
        time.sleep(0.6)
        gamelog = playergamelog.PlayerGameLog(player_id=player_id, season=temporada)
        df = gamelog.get_data_frames()[0]
        return df, nombre
    except Exception as e: return None, f"Error: {e}"

def procesar_estadisticas(df, stat_col, linea, n_partidos, min_minutos):
    df['MIN_CLEAN'] = df['MIN'].apply(limpiar_minutos)
    df_validos = df[df['MIN_CLEAN'] >= min_minutos].copy()
    ultimos_n = df_validos.head(n_partidos).copy()
    if len(ultimos_n) == 0: return None, 0, 0
    overs = ultimos_n[ultimos_n[stat_col] > linea]
    hit_rate = len(overs) / len(ultimos_n)
    ultimos_n['LOC_VIS'] = ultimos_n['MATCHUP'].apply(lambda x: '🏠 CASA' if 'vs.' in x else '✈️ FUERA')
    return ultimos_n, hit_rate, len(ultimos_n)

# --- INICIALIZAR ESTADO ---
if 'ticket' not in st.session_state: st.session_state.ticket = []

# --- INTERFAZ ---
st.title("🏀 NBA Pro Betting System 3.1")

with st.sidebar:
    st.header("⚙️ Configuración")
    temporada_input = st.selectbox("Temporada", ["2025-26", "2024-25"])
    st.divider()
    st.info("Datos guardados en 'historial_apuestas.csv'")

# --- TABS ---
tab1, tab2, tab3 = st.tabs(["🔍 Analizador Single", "🎫 Armador de Parlays", "📜 Historial & Bankroll"])

# ==========================================
# TAB 1: SINGLE
# ==========================================
with tab1:
    col1, col2 = st.columns([1, 2])
    with col1:
        st.subheader("Datos del Jugador")
        p1_jugador = st.text_input("Nombre", "Giannis Antetokounmpo")
        stat_options = {"Puntos (PTS)": "PTS", "Rebotes (REB)": "REB", "Asistencias (AST)": "AST", "Triples (FG3M)": "FG3M"}
        p1_stat_label = st.selectbox("Estadística", list(stat_options.keys()))
        p1_stat_col = stat_options[p1_stat_label]
        p1_linea = st.number_input("Línea", value=29.5, step=0.5)
        p1_cuota = st.number_input("Cuota", value=1.85, step=0.01)
        p1_games = st.slider("Partidos", 5, 50, 10)
        p1_min = st.slider("Minutos Mín", 0, 40, 15)
        btn_analizar = st.button("🔎 Analizar", type="primary")

    with col2:
        if btn_analizar:
            with st.spinner("Analizando..."):
                df_raw, nombre_real = obtener_datos_api(p1_jugador, temporada_input)
                if df_raw is not None:
                    df_proc, hit_rate, cant = procesar_estadisticas(df_raw, p1_stat_col, p1_linea, p1_games, p1_min)
                    if df_proc is not None:
                        ev = (hit_rate * p1_cuota) - 1
                        st.metric("Hit Rate (Tu Probabilidad)", f"{hit_rate*100:.1f}%")
                        st.metric("Valor Esperado (EV)", f"{ev*100:.1f}%", delta="Rentable" if ev > 0 else "No Rentable")
                        
                        chart_data = df_proc[['GAME_DATE', p1_stat_col]].copy()
                        chart_data['GAME_DATE'] = pd.to_datetime(chart_data['GAME_DATE'])
                        chart_data = chart_data.set_index('GAME_DATE').sort_index()
                        st.line_chart(chart_data)
                    else: st.warning("Datos insuficientes.")
                else: st.error("Jugador no encontrado.")

# ==========================================
# TAB 2: PARLAY BUILDER (MEJORADO VISUALMENTE)
# ==========================================
with tab2:
    st.subheader("Simulador de Combinadas")
    col_form, col_ticket = st.columns([1, 2])
    
    # --- FORMULARIO IZQUIERDO ---
    with col_form:
        with st.form("parlay_form"):
            st.markdown("#### Agregar Selección")
            p2_jugador = st.text_input("Jugador", "Stephen Curry")
            p2_stat_label = st.selectbox("Stat", list(stat_options.keys()), key="p2_stat")
            p2_stat_col = stat_options[p2_stat_label]
            
            c1, c2 = st.columns(2)
            p2_linea = c1.number_input("Línea", min_value=0.5, value=25.5, step=0.5)
            p2_cuota = c2.number_input("Cuota", min_value=1.01, value=1.85, step=0.01)
            
            st.caption("Filtros")
            p2_games = st.slider("Partidos", 5, 30, 10, key="p2_slide")
            p2_min = st.slider("Mins", 0, 40, 15, key="p2_min")
            
            if st.form_submit_button("➕ Agregar al Ticket", type="primary"):
                df_raw, nombre_real = obtener_datos_api(p2_jugador, temporada_input)
                if df_raw is not None:
                    df_proc, hit_rate, cant = procesar_estadisticas(df_raw, p2_stat_col, p2_linea, p2_games, p2_min)
                    if df_proc is not None:
                        st.session_state.ticket.append({
                            "Jugador": nombre_real, "Stat": p2_stat_col, "Línea": p2_linea,
                            "Cuota": p2_cuota, "Prob_Real": hit_rate
                        })
                        st.rerun()

    # --- TICKET DERECHO (ESTILO TARJETAS) ---
    with col_ticket:
        if len(st.session_state.ticket) > 0:
            st.markdown(f"### 🎫 Ticket Activo ({len(st.session_state.ticket)} selecciones)")
            
            # Recorremos cada apuesta y la mostramos en un contenedor "card"
            for i, item in enumerate(st.session_state.ticket):
                with st.container(border=True):
                    # Usamos columnas para alinear bien el botón de borrar
                    # [Información (grande) | Probabilidad | Botón Borrar]
                    c_info, c_prob, c_del = st.columns([4, 2, 1])
                    
                    with c_info:
                        st.markdown(f"**{item['Jugador']}**")
                        st.caption(f"{item['Stat']} > {item['Línea']} | Cuota: **{item['Cuota']:.2f}**")
                    
                    with c_prob:
                        st.metric("Prob. Real", f"{item['Prob_Real']*100:.0f}%")
                    
                    with c_del:
                        st.write("") # Espacio para bajar un poco el botón
                        # Botón rojo, clave única
                        if st.button("🗑️", key=f"del_btn_{i}", type="primary", help="Eliminar selección"):
                            st.session_state.ticket.pop(i)
                            st.rerun()
            
            st.divider()

            # --- CÁLCULOS FINANCIEROS ---
            df_t = pd.DataFrame(st.session_state.ticket)
            cuota_total = df_t['Cuota'].prod()
            prob_total = df_t['Prob_Real'].prod()
            
            st.markdown("#### 💰 Simulador de Inversión")
            c_inversion, c_info = st.columns([1, 2])
            
            with c_inversion:
                stake = st.number_input("Tu Inversión ($)", min_value=1.0, value=10.0, step=5.0)
            
            ganancia_bruta = stake * cuota_total
            ev_monetario = (prob_total * ganancia_bruta) - stake 
            roi_pct = (ev_monetario / stake) * 100

            with c_info:
                st.info(f"Cuota Final: **{cuota_total:.2f}**")
                if ev_monetario > 0:
                    st.success(f"ROI Esperado: **+${ev_monetario:.2f}** (+{roi_pct:.1f}%)")
                else:
                    st.error(f"ROI Esperado: **-${abs(ev_monetario):.2f}** ({roi_pct:.1f}%)")

            if st.button("💾 Guardar Apuesta en Historial", type="primary", use_container_width=True):
                # Generar descripción
                desc = " + ".join([f"{x['Jugador']} {x['Stat']}>{x['Línea']}" for x in st.session_state.ticket])
                tipo = "Simple" if len(st.session_state.ticket) == 1 else "Parlay"
                
                # Cargar y guardar
                df_hist = cargar_historial()
                nueva_fila = pd.DataFrame([{
                    "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "Tipo": tipo, "Detalle": desc,
                    "Cuota": round(cuota_total, 2), "Apostado": stake,
                    "Ganancia_Potencial": round(ganancia_bruta, 2),
                    "Estado": "Pendiente", "Resultado_Neto": 0.0
                }])
                
                df_hist = pd.concat([df_hist, nueva_fila], ignore_index=True)
                guardar_historial(df_hist)
                
                # Limpiar y recargar
                st.session_state.ticket = []
                st.toast("✅ Apuesta guardada con éxito!")
                time.sleep(1)
                st.rerun()

        else:
            st.info("👈 El ticket está vacío. Agrega jugadores desde el panel izquierdo.")

# ==========================================
# TAB 3: HISTORIAL (CORREGIDO)
# ==========================================
with tab3:
    col_header, col_refresh = st.columns([4, 1])
    with col_header:
        st.header("📜 Historial de Apuestas")
    with col_refresh:
        if st.button("🔄 Refrescar Tabla"):
            st.rerun()
    
    # Cargamos el historial SIEMPRE al abrir esta pestaña
    df_hist = cargar_historial()
    
    if df_hist.empty:
        st.warning("El archivo de historial está vacío o no existe aún.")
        st.write("Guarda una apuesta en la Pestaña 2 para verla aquí.")
    else:
        # Métricas
        ganancia_total = df_hist['Resultado_Neto'].sum()
        total_apuestas = len(df_hist)
        wins = len(df_hist[df_hist['Estado'] == 'Ganada'])
        
        m1, m2, m3 = st.columns(3)
        m1.metric("Total Apuestas", total_apuestas)
        m2.metric("Aciertos (Wins)", f"{wins}")
        m3.metric("Balance Total", f"${ganancia_total:.2f}", delta_color="normal", 
                  delta="Ganancia" if ganancia_total > 0 else "Pérdida")

        st.divider()
        st.markdown("### Gestionar Estados")
        
        # Editor interactivo
        edited_df = st.data_editor(
            df_hist,
            column_config={
                "Fecha": st.column_config.TextColumn("Fecha", disabled=True),
                "Detalle": st.column_config.TextColumn("Detalle", width="large", disabled=True),
                "Estado": st.column_config.SelectboxColumn(
                    "Estado",
                    width="medium",
                    options=["Pendiente", "Ganada", "Perdida", "Anulada"],
                    required=True
                ),
                "Resultado_Neto": st.column_config.NumberColumn("Balance", format="$%.2f", disabled=True)
            },
            hide_index=True,
            num_rows="dynamic",
            key="editor_historial" 
        )

        if st.button("💾 Actualizar Cambios de Estado", type="primary"):
            for index, row in edited_df.iterrows():
                estado = row['Estado']
                apostado = row['Apostado']
                potencial = row['Ganancia_Potencial']
                
                if estado == "Ganada":
                    # Neto = Total Cobrado - Lo Apostado
                    edited_df.at[index, 'Resultado_Neto'] = potencial - apostado
                elif estado == "Perdida":
                    edited_df.at[index, 'Resultado_Neto'] = -apostado
                else:
                    edited_df.at[index, 'Resultado_Neto'] = 0.0
            
            guardar_historial(edited_df)
            st.success("Balance actualizado.")
            st.rerun()

        # Gráfico
        if total_apuestas > 0:
            st.markdown("### 📈 Curva de Ganancias")
            df_chart = edited_df.copy()
            df_chart['Acumulado'] = df_chart['Resultado_Neto'].cumsum()
            st.line_chart(df_chart['Acumulado'])