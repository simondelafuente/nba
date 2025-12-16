import streamlit as st
import pandas as pd
from nba_api.stats.static import players
from nba_api.stats.endpoints import playergamelog
import time

# --- CONFIGURACIÓN DE LA PÁGINA ---
st.set_page_config(page_title="NBA Value Bet Finder", page_icon="🏀", layout="centered")

# --- FUNCIONES AUXILIARES ---
def limpiar_minutos(val):
    try:
        if isinstance(val, (int, float)): return float(val)
        val_str = str(val).strip()
        if ':' in val_str: return float(val_str.split(':')[0])
        else: return float(val_str)
    except: return 0.0

@st.cache_data(ttl=3600) # Guardamos en caché por 1 hora para no saturar la API
def obtener_datos(jugador, temporada):
    nba_players = players.find_players_by_full_name(jugador)
    if not nba_players: return None, "Jugador no encontrado"
    
    player_id = nba_players[0]['id']
    nombre = nba_players[0]['full_name']
    
    try:
        gamelog = playergamelog.PlayerGameLog(player_id=player_id, season=temporada)
        df = gamelog.get_data_frames()[0]
        return df, nombre
    except Exception as e:
        return None, f"Error API: {e}"

# --- INTERFAZ GRÁFICA ---
st.title("🏀 NBA Value Bet Finder")
st.markdown("Calculadora de **Valor Esperado (EV)** basada en rendimiento reciente.")

# Sidebar (Barra lateral para inputs)
with st.sidebar:
    st.header("⚙️ Configuración")
    jugador_input = st.text_input("Nombre del Jugador", value="LeBron James")
    temporada = st.selectbox("Temporada", ["2025-26", "2024-25"])
    
    st.divider()
    
    stat_opcion = st.selectbox("Estadística", ["Puntos (PTS)", "Rebotes (REB)", "Asistencias (AST)", "Triples (FG3M)"])
    mapa_stats = {"Puntos (PTS)": "PTS", "Rebotes (REB)": "REB", "Asistencias (AST)": "AST", "Triples (FG3M)": "FG3M"}
    columna_stat = mapa_stats[stat_opcion]
    
    linea = st.number_input(f"Línea de Apuesta ({columna_stat})", value=25.5, step=0.5)
    cuota = st.number_input("Cuota (Odds)", value=1.85, step=0.01)
    
    st.divider()
    
    n_partidos = st.slider("Partidos a analizar", 5, 30, 10)
    min_minutos = st.slider("Minutos mínimos jugados", 0, 48, 15)

    boton_buscar = st.button("🔎 Analizar Valor", type="primary")

# --- LÓGICA PRINCIPAL ---
if boton_buscar:
    with st.spinner(f'Buscando datos de {jugador_input}...'):
        df, resultado = obtener_datos(jugador_input, temporada)
    
    if df is None:
        st.error(resultado)
    else:
        # Procesamiento
        df['MIN_CLEAN'] = df['MIN'].apply(limpiar_minutos)
        df_validos = df[df['MIN_CLEAN'] >= min_minutos].copy()
        
        ultimos_n = df_validos.head(n_partidos).copy()
        
        if len(ultimos_n) == 0:
            st.warning("No hay partidos válidos con esos filtros.")
        else:
            # Cálculos
            overs = ultimos_n[ultimos_n[columna_stat] > linea]
            hit_rate = len(overs) / len(ultimos_n)
            ev = (hit_rate * cuota) - 1
            prob_impl = 1 / cuota

            # --- MOSTRAR RESULTADOS ---
            st.subheader(f"Resultados: {resultado}")
            
            # Métricas grandes
            col1, col2, col3 = st.columns(3)
            col1.metric("Hit Rate (Real)", f"{hit_rate*100:.1f}%")
            col2.metric("Prob. Implícita (Casa)", f"{prob_impl*100:.1f}%")
            col3.metric("Valor Esperado (EV)", f"{ev*100:.1f}%", delta_color="normal")

            # Veredicto Visual
            if ev > 0.05:
                st.success(f"✅ **APUESTA DE VALOR DETECTADA** (ROI: +{ev*100:.1f}%)")
            elif ev < -0.05:
                st.error(f"⛔ **NO HAY VALOR** (ROI: {ev*100:.1f}%)")
            else:
                st.info("⚖️ **NEUTRO** - Riesgo equilibrado")

            # Gráfico de Tendencia
            st.markdown("### 📈 Tendencia Reciente")
            
            # Preparamos datos para el gráfico
            chart_data = ultimos_n[['GAME_DATE', columna_stat]].copy()
            chart_data['GAME_DATE'] = pd.to_datetime(chart_data['GAME_DATE'])
            chart_data = chart_data.set_index('GAME_DATE').sort_index()
            
            # Línea de referencia
            st.line_chart(chart_data)
            st.caption(f"La línea horizontal representa tu apuesta: {linea}")

            # Tabla de Datos
            with st.expander("Ver tabla de partidos detallada"):
                ultimos_n['Resultado'] = ultimos_n.apply(
                    lambda x: "✅ OVER" if x[columna_stat] > linea else "❌ UNDER", axis=1
                )
                st.dataframe(ultimos_n[['GAME_DATE', 'MATCHUP', 'MIN', columna_stat, 'Resultado']])