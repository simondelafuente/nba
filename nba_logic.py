import pandas as pd

def limpiar_minutos(val):
    try:
        if isinstance(val, (int, float)): return float(val)
        val_str = str(val).strip()
        if ':' in val_str: return float(val_str.split(':')[0])
        else: return float(val_str)
    except: return 0.0

def procesar_estadisticas(df, stat_col, linea, n_partidos, min_minutos):
    # 1. Limpieza inicial
    df['MIN_CLEAN'] = df['MIN'].apply(limpiar_minutos)
    df_validos = df[df['MIN_CLEAN'] >= min_minutos].copy()
    
    if len(df_validos) == 0: return None
    
    # 2. Ordenar por fecha (más reciente primero)
    df_validos['GAME_DATE'] = pd.to_datetime(df_validos['GAME_DATE'])
    df_validos = df_validos.sort_values('GAME_DATE', ascending=False)
    
    # 3. Definir Localia
    df_validos['LOC_VIS'] = df_validos['MATCHUP'].apply(lambda x: '🏠 CASA' if 'vs.' in x else '✈️ FUERA')
    df_validos['IS_HOME'] = df_validos['MATCHUP'].apply(lambda x: True if 'vs.' in x else False)

    # 4. Datos Últimos N Partidos
    ultimos_n = df_validos.head(n_partidos).copy()
    if len(ultimos_n) == 0: return None
    
    # --- CÁLCULO DE MÉTRICAS AVANZADAS ---
    
    # A. Hit Rates (Porcentajes de acierto)
    overs_n = ultimos_n[ultimos_n[stat_col] > linea]
    hit_rate_n = len(overs_n) / len(ultimos_n)
    
    # B. Stats de Temporada (Global)
    avg_season = df_validos[stat_col].mean()
    hit_rate_season = len(df_validos[df_validos[stat_col] > linea]) / len(df_validos)
    
    # C. Stats Recientes (Promedio ultimos N)
    avg_recent = ultimos_n[stat_col].mean()
    
    # D. Splits Casa / Fuera (En los últimos N y Global)
    df_home = df_validos[df_validos['IS_HOME'] == True]
    df_away = df_validos[df_validos['IS_HOME'] == False]
    
    hit_rate_home = len(df_home[df_home[stat_col] > linea]) / len(df_home) if len(df_home) > 0 else 0
    hit_rate_away = len(df_away[df_away[stat_col] > linea]) / len(df_away) if len(df_away) > 0 else 0
    
    avg_home = df_home[stat_col].mean() if len(df_home) > 0 else 0
    avg_away = df_away[stat_col].mean() if len(df_away) > 0 else 0

    # E. Consistencia (Desviación Estándar)
    std_dev = ultimos_n[stat_col].std()
    if pd.isna(std_dev): std_dev = 0
    
    stats = {
        "df_reciente": ultimos_n,
        "hit_rate_n": hit_rate_n,
        "hit_rate_season": hit_rate_season,
        "hit_rate_home": hit_rate_home,
        "hit_rate_away": hit_rate_away,
        "avg_recent": avg_recent,
        "avg_season": avg_season,
        "avg_home": avg_home,
        "avg_away": avg_away,
        "std_dev": std_dev,
        "cant_reciente": len(ultimos_n),
        "cant_total": len(df_validos)
    }
    
    return stats

def calcular_confianza(stats, linea, cuota):
    score_reciente = stats['hit_rate_n'] * 100
    score_season = stats['hit_rate_season'] * 100
    
    # Tendencia
    perc_sobre_linea = (stats['avg_recent'] - linea) / linea
    score_trend = 100 if perc_sobre_linea > 0.1 else (50 if perc_sobre_linea > 0 else 25)
    
    # Consistencia
    cv = stats['std_dev'] / stats['avg_recent'] if stats['avg_recent'] > 0 else 1
    score_consistencia = 100 if cv < 0.2 else (75 if cv < 0.35 else 40)
    
    # SCORE FINAL PONDERADO (0-100)
    final_score = (score_reciente * 0.5) + (score_season * 0.2) + (score_trend * 0.15) + (score_consistencia * 0.15)
    
    # EV Matemático
    prob_estimada = final_score / 100
    ev = (prob_estimada * cuota) - 1
    
    return final_score, ev, prob_estimada

def obtener_recomendacion_texto(score, ev):
    if score >= 75 and ev > 0.1:
        return "💎 BLINDAJE TOTAL", "Altísima confianza y valor matemático. El modelo indica fuerte tendencia Over.", "success"
    elif score >= 60 and ev > 0:
        return "✅ LUZ VERDE", "Buena oportunidad. Estadísticas sólidas a favor.", "success"
    elif score >= 50 and ev > -0.05:
        return "⚖️ MONEDA AL AIRE", "Apuesta justa, pero sin gran ventaja. Precaución.", "warning"
    else:
        return "🛑 ALTO RIESGO", "Las estadísticas no respaldan esta línea. Mejor evitar.", "error"

def evaluar_calidad_apuesta(ev_porcentaje):
    # Wrapper para compatibilidad
    if ev_porcentaje > 20: return "💎 JOYA OCULTA", "Excelente EV.", "success"
    elif ev_porcentaje > 5: return "✅ BUENA", "Buen EV.", "success"
    elif ev_porcentaje > -10: return "⚖️ NORMAL", "Riesgo medio.", "warning"
    else: return "💀 MALA", "EV negativo.", "error"
