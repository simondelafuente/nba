import streamlit as st
import pandas as pd
import altair as alt  # Librería para gráficos pro
from nba_api.stats.static import players
from nba_api.stats.endpoints import playergamelog
import time
import os
from datetime import datetime

# --- CONFIGURACIÓN GLOBAL ---
st.set_page_config(page_title="NBA Pro Betting System 4.0", page_icon="🏀", layout="wide")

# --- GESTIÓN DE ARCHIVOS ---
FILE_HISTORIAL = "historial_apuestas.csv"

def cargar_historial():
    if not os.path.exists(FILE_HISTORIAL):
        df = pd.DataFrame(columns=["Fecha", "Tipo", "Detalle", "Cuota", "Apostado", "Ganancia_Potencial", "Estado", "Resultado_Neto"])
        df.to_csv(FILE_HISTORIAL, index=False)
        return df
    try:
        return pd.read_csv(FILE_HISTORIAL)
    except:
        return pd.DataFrame(columns=["Fecha", "Tipo", "Detalle", "Cuota", "Apostado", "Ganancia_Potencial", "Estado", "Resultado_Neto"])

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

# --- GRÁFICO MEJORADO ---
def crear_grafico_detalle(df, stat_col, linea):
    # Agregamos color según si superó la línea
    df['Color'] = df[stat_col].apply(lambda x: 'Verde (Over)' if x > linea else 'Rojo (Under)')
    
    # Gráfico base
    base = alt.Chart(df).encode(
        x=alt.X('GAME_DATE:T', title="Fecha"),
        y=alt.Y(f'{stat_col}:Q', title="Valor"),
        tooltip=['GAME_DATE', 'MATCHUP', stat_col, 'MIN']
    ).properties(height=300)

    # Puntos (con colores)
    puntos = base.mark_circle(size=100).encode(
        color=alt.Color('Color', scale=alt.Scale(domain=['Verde (Over)', 'Rojo (Under)'], range=['#2ecc71', '#e74c3c']))
    )

    # Línea de tendencia (conectando puntos)
    linea_tendencia = base.mark_line(color='gray', opacity=0.5)

    # Línea de Apuesta (Referencia)
    regla = alt.Chart(pd.DataFrame({'y': [linea]})).mark_rule(color='blue', strokeDash=[5, 5]).encode(y='y')

    return (linea_tendencia + puntos + regla).interactive()

# --- EVALUADOR DE APUESTA ---
def evaluar_calidad_apuesta(ev_porcentaje):
    if ev_porcentaje > 20:
        return "💎 JOYA OCULTA", "Excelente. La casa está pagando muchísimo más de lo que debería.", "success"
    elif ev_porcentaje > 5:
        return "✅ BUENA APUESTA", "Rentable a largo plazo. Tienes ventaja matemática.", "success"
    elif ev_porcentaje > -10:
        return "⚖️ APUESTA JUSTA", "Riesgo equilibrado. Depende más de la suerte hoy.", "warning"
    else:
        return "💀 TRAMPA MORTAL", "Mala apuesta. La probabilidad real es muy baja para esa cuota.", "error"

# --- INICIALIZAR ESTADO ---
if 'ticket' not in st.session_state: st.session_state.ticket = []

# --- INTERFAZ ---
st.title("🏀 NBA Pro Betting System 4.0")

with st.sidebar:
    st.header("⚙️ Configuración")
    temporada_input = st.selectbox("Temporada", ["2025-26", "2024-25"])
    st.divider()
    
    # Mini vista previa del ticket en sidebar
    if len(st.session_state.ticket) > 0:
        st.markdown(f"**Ticket Activo: {len(st.session_state.ticket)}**")
        if st.button("Ir al Parlay 👉"):
            # Esto es un truco visual, idealmente el usuario hace click en el tab
            pass 

# --- TABS ---
tab1, tab2, tab3 = st.tabs(["🔍 Analizador Single", "🎫 Armador de Parlays", "📜 Historial & Bankroll"])

# ==========================================
# TAB 1: SINGLE (CON BOTÓN DE AGREGAR Y GRÁFICO PRO)
# ==========================================
with tab1:
    col1, col2 = st.columns([1, 2])
    with col1:
        st.subheader("Datos del Jugador")
        p1_jugador = st.text_input("Nombre", "LeBron James")
        stat_options = {"Puntos (PTS)": "PTS", "Rebotes (REB)": "REB", "Asistencias (AST)": "AST", "Triples (FG3M)": "FG3M"}
        p1_stat_label = st.selectbox("Estadística", list(stat_options.keys()))
        p1_stat_col = stat_options[p1_stat_label]
        p1_linea = st.number_input("Línea", value=24.5, step=0.5)
        p1_cuota = st.number_input("Cuota", value=1.85, step=0.01)
        st.markdown("---")
        p1_games = st.slider("Partidos", 5, 50, 10)
        p1_min = st.slider("Minutos Mín", 0, 40, 15)
        
        # Guardamos el análisis en session state para no perderlo al recargar
        if st.button("🔎 Analizar", type="primary"):
            st.session_state.analisis_actual = True
        
    with col2:
        if 'analisis_actual' in st.session_state:
            with st.spinner("Analizando..."):
                df_raw, nombre_real = obtener_datos_api(p1_jugador, temporada_input)
                
                if df_raw is not None:
                    df_proc, hit_rate, cant = procesar_estadisticas(df_raw, p1_stat_col, p1_linea, p1_games, p1_min)
                    
                    if df_proc is not None:
                        # Cálculo EV
                        ev = (hit_rate * p1_cuota) - 1
                        ev_pct = ev * 100
                        
                        # --- ENCABEZADO DE RESULTADOS ---
                        st.markdown(f"### Resultados: {nombre_real}")
                        
                        m1, m2, m3 = st.columns(3)
                        m1.metric("Hit Rate (Real)", f"{hit_rate*100:.1f}%")
                        m2.metric("Prob. Implícita", f"{(1/p1_cuota)*100:.1f}%")
                        m3.metric("EV (Valor)", f"{ev_pct:.1f}%", delta="Bueno" if ev>0 else "Malo")
                        
                        # Calidad de Apuesta
                        titulo_calidad, desc_calidad, color_calidad = evaluar_calidad_apuesta(ev_pct)
                        if color_calidad == "success": st.success(f"**{titulo_calidad}:** {desc_calidad}")
                        elif color_calidad == "warning": st.warning(f"**{titulo_calidad}:** {desc_calidad}")
                        else: st.error(f"**{titulo_calidad}:** {desc_calidad}")

                        # --- BOTÓN MÁGICO: AGREGAR AL TICKET ---
                        st.markdown("---")
                        col_btn_add, col_espacio = st.columns([1, 2])
                        with col_btn_add:
                            if st.button("➕ Agregar esta apuesta al Parlay", type="primary"):
                                st.session_state.ticket.append({
                                    "Jugador": nombre_real, "Stat": p1_stat_col, "Línea": p1_linea,
                                    "Cuota": p1_cuota, "Prob_Real": hit_rate
                                })
                                st.toast(f"✅ {nombre_real} agregado al Ticket!")
                        st.markdown("---")

                        # --- GRÁFICO PRO (ALTAIR) ---
                        st.markdown("### 📈 Rendimiento Visual")
                        chart = crear_grafico_detalle(df_proc, p1_stat_col, p1_linea)
                        st.altair_chart(chart, use_container_width=True)
                        
                    else: st.warning("Datos insuficientes con esos filtros.")
                else: st.error("Jugador no encontrado.")

# ==========================================
# TAB 2: PARLAY BUILDER (CON EVALUADOR)
# ==========================================
with tab2:
    st.subheader("Simulador de Combinadas")
    col_form, col_ticket = st.columns([1, 2])
    
    with col_form:
        st.info("💡 Tip: Puedes agregar apuestas rápidas aquí o usar el botón 'Agregar' desde la pestaña de Análisis.")
        with st.form("parlay_form"):
            st.markdown("#### Agregar Manualmente")
            p2_jugador = st.text_input("Jugador", "")
            p2_stat_label = st.selectbox("Stat", list(stat_options.keys()), key="p2_stat")
            p2_stat_col = stat_options[p2_stat_label]
            c1, c2 = st.columns(2)
            p2_linea = c1.number_input("Línea", min_value=0.5, value=20.5, step=0.5)
            p2_cuota = c2.number_input("Cuota", min_value=1.01, value=1.85, step=0.01)
            
            if st.form_submit_button("➕ Agregar Manual"):
                df_raw, nombre_real = obtener_datos_api(p2_jugador, temporada_input)
                if df_raw is not None:
                    # Usamos valores default para análisis rápido (10 juegos, 15 min)
                    df_proc, hit_rate, cant = procesar_estadisticas(df_raw, p2_stat_col, p2_linea, 10, 15)
                    if df_proc is not None:
                        st.session_state.ticket.append({
                            "Jugador": nombre_real, "Stat": p2_stat_col, "Línea": p2_linea,
                            "Cuota": p2_cuota, "Prob_Real": hit_rate
                        })
                        st.rerun()

    with col_ticket:
        if len(st.session_state.ticket) > 0:
            st.markdown(f"### 🎫 Ticket Activo ({len(st.session_state.ticket)} selecciones)")
            
            for i, item in enumerate(st.session_state.ticket):
                with st.container(border=True):
                    c_info, c_prob, c_del = st.columns([4, 2, 1])
                    with c_info:
                        st.markdown(f"**{item['Jugador']}**")
                        st.caption(f"{item['Stat']} > {item['Línea']} | Cuota: **{item['Cuota']:.2f}**")
                    with c_prob:
                        # Colorear la probabilidad individual
                        color_prob = "green" if item['Prob_Real'] > 0.6 else "orange" if item['Prob_Real'] > 0.5 else "red"
                        st.markdown(f"Prob: :{color_prob}[{item['Prob_Real']*100:.0f}%]")
                    with c_del:
                        st.write("")
                        if st.button("🗑️", key=f"del_{i}"):
                            st.session_state.ticket.pop(i)
                            st.rerun()
            
            st.divider()

            # --- CÁLCULOS AVANZADOS ---
            df_t = pd.DataFrame(st.session_state.ticket)
            cuota_total = df_t['Cuota'].prod()
            prob_total = df_t['Prob_Real'].prod()
            
            # Cálculo de EV compuesto
            ev_total = (prob_total * cuota_total) - 1
            ev_total_pct = ev_total * 100
            
            st.markdown("#### 🧠 Evaluación del Parlay")
            
            c_res1, c_res2 = st.columns(2)
            c_res1.metric("Cuota Combinada", f"{cuota_total:.2f}")
            c_res2.metric("Probabilidad Real", f"{prob_total*100:.2f}%")
            
            # Caja de Evaluación
            titulo, desc, color = evaluar_calidad_apuesta(ev_total_pct)
            
            if color == "success":
                st.success(f"### {titulo}\n{desc}")
                st.markdown(f"**Ventaja (EV): +{ev_total_pct:.1f}%**")
            elif color == "warning":
                st.warning(f"### {titulo}\n{desc}")
                st.markdown(f"**Ventaja (EV): {ev_total_pct:.1f}%**")
            else:
                st.error(f"### {titulo}\n{desc}")
                st.markdown(f"**Desventaja (EV): {ev_total_pct:.1f}%**")

            # Simulador Monetario
            st.markdown("#### 💰 Inversión")
            stake = st.number_input("Tu Inversión ($)", min_value=1.0, value=10.0, step=5.0)
            ganancia = stake * cuota_total
            if st.button(f"💾 Guardar (Ganancia Potencial: ${ganancia:.2f})", type="primary", use_container_width=True):
                 # Generar descripción
                desc = " + ".join([f"{x['Jugador']} {x['Stat']}>{x['Línea']}" for x in st.session_state.ticket])
                tipo = "Simple" if len(st.session_state.ticket) == 1 else "Parlay"
                
                df_hist = cargar_historial()
                nueva_fila = pd.DataFrame([{
                    "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "Tipo": tipo, "Detalle": desc,
                    "Cuota": round(cuota_total, 2), "Apostado": stake,
                    "Ganancia_Potencial": round(ganancia, 2),
                    "Estado": "Pendiente", "Resultado_Neto": 0.0
                }])
                
                df_hist = pd.concat([df_hist, nueva_fila], ignore_index=True)
                guardar_historial(df_hist)
                st.session_state.ticket = []
                st.success("Guardado!")
                time.sleep(1)
                st.rerun()

        else:
            st.info("👈 Agrega apuestas desde la izquierda o desde la Pestaña 1.")

# ==========================================
# TAB 3: HISTORIAL
# ==========================================
with tab3:
    st.header("📜 Historial de Apuestas")
    if st.button("🔄 Refrescar"): st.rerun()
    
    df_hist = cargar_historial()
    if not df_hist.empty:
        # Métricas
        ganancia_total = df_hist['Resultado_Neto'].sum()
        total_apuestas = len(df_hist)
        wins = len(df_hist[df_hist['Estado'] == 'Ganada'])
        
        c1, c2, c3 = st.columns(3)
        c1.metric("Apuestas", total_apuestas)
        c2.metric("Wins", wins)
        c3.metric("Balance", f"${ganancia_total:.2f}", delta="Ganancia" if ganancia_total>0 else "Pérdida")
        
        st.divider()
        
        edited_df = st.data_editor(
            df_hist,
            column_config={
                "Estado": st.column_config.SelectboxColumn("Estado", options=["Pendiente", "Ganada", "Perdida", "Anulada"], required=True),
                "Resultado_Neto": st.column_config.NumberColumn("Neto", format="$%.2f", disabled=True)
            },
            hide_index=True, num_rows="dynamic", key="editor"
        )
        
        if st.button("💾 Actualizar Estados"):
            for index, row in edited_df.iterrows():
                if row['Estado'] == "Ganada":
                    edited_df.at[index, 'Resultado_Neto'] = row['Ganancia_Potencial'] - row['Apostado']
                elif row['Estado'] == "Perdida":
                    edited_df.at[index, 'Resultado_Neto'] = -row['Apostado']
                else:
                    edited_df.at[index, 'Resultado_Neto'] = 0.0
            guardar_historial(edited_df)
            st.rerun()
            
        if total_apuestas > 0:
            st.markdown("### Curva de Ganancias")
            df_chart = edited_df.copy()
            df_chart['Acumulado'] = df_chart['Resultado_Neto'].cumsum()
            st.line_chart(df_chart['Acumulado'])