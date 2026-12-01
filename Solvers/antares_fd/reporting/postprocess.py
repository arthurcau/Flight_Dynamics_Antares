"""Pós-processamento offline das métricas canônicas, sem reintegrar o voo.

Figuras usam amostras já exportadas, eventos do integrador e tabelas da análise
estatística. Nenhuma rotina deste módulo altera modelos ou consulta meteorologia.
Os índices registram também figuras indisponíveis e suas limitações físicas.
"""
from __future__ import annotations

import dataclasses
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from antares_fd.storage import write_json_atomic
from .theme import publication_exports, save_figure, setup_matplotlib_theme


VERSION = "1.1"
COLORS = ("#2563eb", "#e87912", "#059669", "#9333ea", "#dc2626")
METRICS = {
    "apogee_agl": ("Apogeu AGL", "m"),
    "rail_exit_velocity": ("Velocidade na saída da rampa", "m/s"),
    "max_velocity": ("Velocidade máxima", "m/s"),
    "max_mach": ("Mach máximo", "1"),
    "max_dynamic_pressure": ("Pressão dinâmica máxima", "Pa"),
    "max_total_acceleration": ("Aceleração máxima de subida", "g₀"),
    "landing_distance": ("Distância de pouso", "m"),
    "touchdown_velocity": ("Módulo da velocidade de impacto", "m/s"),
    "touchdown_energy": ("Energia cinética no impacto", "J"),
    "flight_duration": ("Duração do voo", "s"),
}
EVENTS = {
    "ignition": "Ignição", "first_motion": "Primeiro movimento",
    "rail_exit": "Saída da rampa", "peak_thrust": "Pico de empuxo",
    "max_acceleration": "Aceleração máxima", "max_q": "Max-Q",
    "max_mach": "Mach máximo", "burnout": "Fim da queima", "apogee": "Apogeu",
    "drogue_trigger": "Comando drogue", "drogue_inflation": "Abertura drogue",
    "main_trigger": "Comando principal", "main_inflation": "Abertura principal",
    "touchdown": "Impacto",
}


def _plain(value):
    """Serialize arrays e dataclasses; amostras ausentes permanecem null."""
    if dataclasses.is_dataclass(value):
        return {field.name: _plain(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (np.ndarray, tuple, list)):
        return [_plain(item) for item in value]
    if isinstance(value, np.generic):
        return _plain(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


class Gallery:
    """Mantenha figuras, legendas, dados auditáveis e índice portátil num diretório.

    Erros de desenho/exportação são propagados após registrar FAILED. Dados
    insuficientes recebem NOT_AVAILABLE com motivo, sem fabricar curvas.
    """

    def __init__(self, directory: Path, title: str, notes=()):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.title = title
        self.figures = []
        self.notes = list(notes)
        self.tables = []
        self.animations = []
        self.label = f"{title} | SIMULAÇÃO | AGL: altura sobre a rampa; ASL: altitude do modelo"

    def add(self, stem, title, caption, draw, reason=None):
        """Execute um desenho, exporte três formatos e feche seus recursos.

        draw recebe o caminho PNG e usa save_figure. O fechamento em finally
        também cobre funções legadas que falhem antes de fechar a figura.
        """
        row = {"id": stem, "title": title, "caption": caption}
        if reason:
            self.figures.append({**row, "status": "NOT_AVAILABLE", "reason": reason})
            return
        previous = set(plt.get_fignums())
        try:
            with plt.rc_context(), publication_exports(self.label):
                setup_matplotlib_theme()
                draw(self.directory / (stem + ".png"))
            files = {ext: stem + "." + ext for ext in ("png", "svg", "pdf")}
            if not all((self.directory / name).is_file() for name in files.values()):
                raise RuntimeError(f"Exportação incompleta da figura {stem}")
            self.figures.append({**row, "status": "AVAILABLE", "files": files})
        except Exception as exc:
            self.figures.append({**row, "status": "FAILED", "reason": f"{type(exc).__name__}: {exc}"})
            self.finish(status="FAILED")
            raise
        finally:
            for number in set(plt.get_fignums()) - previous:
                plt.close(number)

    def table(self, name, frame):
        """Exporte uma tabela numérica em CSV sem arredondar a fonte."""
        frame.to_csv(self.directory / name, index=False)
        self.tables.append(name)

    def finish(self, status="COMPLETE"):
        """Escreva manifesto JSON, legendas Markdown e galeria HTML sem internet."""
        record = {"schema_version": VERSION, "title": self.title, "status": status,
                  "created_utc": datetime.now(timezone.utc).isoformat(),
                  "data_origin": "MODELED", "notes": self.notes,
                  "figures": self.figures, "tables": self.tables, "animations": self.animations}
        related = self.directory / "vibracao/index.html"
        if related.is_file():
            record["related_reports"] = ["vibracao/index.html"]
        write_json_atomic(record, self.directory / "manifest.json")
        sections = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'>",
                    "<meta name='viewport' content='width=device-width,initial-scale=1'>",
                    "<title>" + escape(self.title) + "</title><style>body{font:16px system-ui;max-width:1100px;margin:2em auto;padding:1em;color:#18334c}"
                    "img{width:100%;height:auto}article{border-top:1px solid #ccd;padding:1em 0}a{margin-right:1em}"
                    "@media print{article{break-inside:avoid}a{display:none}}</style>",
                    "<h1>" + escape(self.title) + "</h1>",
                    "<p>Resultados simulados. PNG 300 dpi para apresentações; SVG e PDF para relatórios vetoriais.</p>"]
        markdown = ["# " + self.title, "", "Resultados simulados; não constituem validação experimental.", ""]
        for note in self.notes:
            sections.append("<p>" + escape(note) + "</p>")
            markdown.extend([note, ""])
        if related.is_file():
            sections.append("<p><a href='vibracao/index.html'>Análise estrutural e animação dos modos de flexão</a></p>")
        for media in self.animations:
            sections.append(f"<article><h2>{escape(media['title'])}</h2><img src='{escape(media['file'], quote=True)}' alt='{escape(media['title'], quote=True)}'><p>{escape(media['caption'])}</p></article>")
            markdown.extend([f"![{media['title']}]({media['file']})", "", media["caption"], ""])
        sections.append("<p>" + " ".join(f"<a href='{escape(name, quote=True)}'>{escape(name)}</a>" for name in self.tables) + "</p>")
        for row in self.figures:
            sections.append("<article><h2>" + escape(row["title"]) + "</h2>")
            markdown.extend(["## " + row["title"], "", row["caption"], ""])
            if row["status"] == "AVAILABLE":
                files = row["files"]
                sections.append("<p>" + " ".join(f"<a href='{name}'>{ext.upper()}</a>" for ext, name in files.items()) + "</p>")
                sections.append(f"<img loading='lazy' src='{files['png']}' alt='{escape(row['title'], quote=True)}'>")
                markdown.extend([f"![{row['title']}]({files['png']})", ""])
            else:
                sections.append("<p>Indisponível: " + escape(row["reason"]) + "</p>")
                markdown.extend(["Indisponível: " + row["reason"], ""])
            sections.append("<p>" + escape(row["caption"]) + "</p></article>")
        sections.append("</html>")
        (self.directory / "index.html").write_text("\n".join(sections), encoding="utf-8")
        (self.directory / "LEGENDAS.md").write_text("\n".join(markdown), encoding="utf-8")
        return self.directory


def event_table(metrics):
    """Selecione eventos existentes dentro da série, sem substituir por zero.

    Nomes e valores vêm do EventRegistry. Interpolação temporal só posiciona
    marcadores nas curvas; o CSV conserva os instantes originais do integrador.
    """
    first, last = metrics.timeseries.time[[0, -1]]
    rows = []
    for key, label in EVENTS.items():
        event = getattr(metrics.events, key)
        if event is not None and np.isfinite(event.time) and first <= event.time <= last:
            rows.append({"event": key, "label": label, "time_s": event.time,
                         "altitude_agl_m": event.altitude_agl, "speed_mps": event.speed,
                         "dynamic_pressure_pa": event.dynamic_pressure})
    return pd.DataFrame(rows, columns=["event", "label", "time_s", "altitude_agl_m", "speed_mps", "dynamic_pressure_pa"]).sort_values("time_s", kind="stable")


def _markers(axis, metrics, events, x, y):
    """Posicione marcos principais por interpolação, somente dentro da série."""
    for key, color in (("rail_exit", COLORS[2]), ("burnout", COLORS[1]), ("apogee", COLORS[4]), ("touchdown", COLORS[3])):
        for row in events[events["event"] == key].itertuples():
            px = np.interp(row.time_s, metrics.timeseries.time, x)
            py = np.interp(row.time_s, metrics.timeseries.time, y)
            axis.scatter([px], [py], s=32, color=color, zorder=4, label=row.label)


def _flight_overview(metrics, events, path):
    """Desenhe todo o voo com marcos, incluindo descida e variáveis assinadas."""
    ts = metrics.timeseries
    fig, axes = plt.subplots(3, 2, figsize=(11, 10), sharex=True)
    curves = ((ts.altitude_agl, "Altura AGL (m)"), (ts.speed, "Módulo da velocidade (m/s)"),
              (ts.velocity_z, "Velocidade vertical (m/s; + para cima)"), (ts.mach, "Mach (1)"),
              (ts.dynamic_pressure / 1000, "Pressão dinâmica (kPa)"),
              (ts.acceleration / 9.80665, "Módulo da aceleração inercial (g₀)"))
    for axis, (values, label) in zip(axes.ravel(), curves):
        axis.plot(ts.time, values, color=COLORS[0], lw=1.5)
        axis.set(xlabel="Tempo desde início da integração (s)", ylabel=label)
        for row in events[events["event"].isin(["rail_exit", "burnout", "apogee", "touchdown"])].itertuples():
            axis.axvline(row.time_s, color="#64748b", ls=":", lw=.7)
        finite = np.isfinite(values)
        if finite.any():
            i = np.nanargmax(values)
            axis.scatter([ts.time[i]], [values[i]], color=COLORS[4], s=20)
            axis.set_title(f"Máximo amostrado: {values[i]:.3g} em {ts.time[i]:.2f} s", fontsize=9)
    fig.suptitle("Visão geral do intervalo simulado · marcos canônicos em linhas pontilhadas")
    fig.tight_layout()
    save_figure(fig, path)


def _trajectory(metrics, events, path):
    """Mostre trajetória 3D e projeções com a mesma escala métrica espacial."""
    ts = metrics.timeseries
    from matplotlib.ticker import MaxNLocator
    fig = plt.figure(figsize=(12, 9))
    ax = fig.add_subplot(221, projection="3d")
    points = ax.scatter(ts.x, ts.y, ts.altitude_agl, c=ts.time, cmap="viridis", s=3)
    ax.plot(ts.x, ts.y, ts.altitude_agl, color=COLORS[0], lw=.7, alpha=.4)
    coordinates = np.column_stack((ts.x, ts.y, ts.altitude_agl))
    spans = np.ptp(coordinates, axis=0)
    spans = np.maximum(spans, max(float(spans.max()), 1) * .02)
    centers = (coordinates.min(axis=0) + coordinates.max(axis=0)) / 2
    for i, setter in enumerate((ax.set_xlim, ax.set_ylim, ax.set_zlim)):
        setter(centers[i] - spans[i] * .55, centers[i] + spans[i] * .55)
    ax.set_box_aspect(spans)
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.set_major_locator(MaxNLocator(4))
    ax.set(xlabel="Leste (m)", ylabel="Norte (m)", zlabel="Altura AGL (m)", title="Trajetória 3D · sem exagero vertical")
    fig.colorbar(points, ax=ax, shrink=.6, label="Tempo (s)")
    for row in events[events["event"].isin(["burnout", "apogee", "touchdown"])].itertuples():
        values = [np.interp(row.time_s, ts.time, array) for array in (ts.x, ts.y, ts.altitude_agl)]
        ax.scatter(*values, color=COLORS[4], s=25)
        ax.text(*values, row.label, fontsize=7)
    for slot, x, y, xlabel, ylabel, title in (
        (222, ts.x, ts.y, "Leste (m)", "Norte (m)", "Projeção no solo · origem na rampa"),
        (223, ts.x, ts.altitude_agl, "Leste (m)", "Altura AGL (m)", "Vista leste–altura"),
        (224, ts.y, ts.altitude_agl, "Norte (m)", "Altura AGL (m)", "Vista norte–altura"),
    ):
        axis = fig.add_subplot(slot)
        axis.plot(x, y, color=COLORS[0])
        axis.scatter([0], [0], marker="*", s=70, color="black", label="Rampa")
        _markers(axis, metrics, events, x, y)
        axis.set(xlabel=xlabel, ylabel=ylabel, title=title)
        axis.set_aspect("equal", adjustable="datalim")
        if slot == 222:
            axis.legend(fontsize=7)
    fig.tight_layout()
    fig.subplots_adjust(hspace=.32, wspace=.27)
    save_figure(fig, path)


def _timeline(events, path):
    """Mostre tempos e alturas dos eventos, sem sobrepor os rótulos."""
    fig, axis = plt.subplots(figsize=(10, max(4, len(events) * .32)))
    axis.hlines(np.arange(len(events)), 0, events["time_s"], color="#cbd5e1")
    axis.scatter(events["time_s"], np.arange(len(events)), color=COLORS[0])
    axis.set_yticks(np.arange(len(events)), events["label"])
    for i, row in enumerate(events.itertuples()):
        axis.annotate(f" {row.time_s:.2f} s · {row.altitude_agl_m:.0f} m AGL", (row.time_s, i), fontsize=8)
    axis.margins(x=.3)
    axis.invert_yaxis()
    axis.set(xlabel="Tempo desde início da integração (s)", title="Cronologia dos eventos previstos")
    fig.tight_layout()
    save_figure(fig, path)


def _phase(metrics, path):
    """Mostre fases no espaço altura–velocidade, Mach–q e taxa angular."""
    ts = metrics.timeseries
    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    for i, (mask, label) in enumerate(((ts.time <= metrics.burnout_time, "Propulsão"),
                                     ((ts.time > metrics.burnout_time) & (ts.time <= metrics.apogee_time), "Costa"),
                                     (ts.time > metrics.apogee_time, "Descida"))):
        axes[0].plot(ts.velocity_z[mask], ts.altitude_agl[mask], color=COLORS[i], label=label)
        axes[1].plot(ts.mach[mask], ts.dynamic_pressure[mask] / 1000, color=COLORS[i])
    axes[0].axvline(0, color="gray", lw=.8)
    axes[0].set(xlabel="Velocidade vertical (m/s)", ylabel="Altura AGL (m)", title="Retrato de fase vertical")
    axes[0].legend()
    axes[1].set(xlabel="Mach (1)", ylabel="Pressão dinâmica (kPa)", title="Envelope aerodinâmico amostrado")
    axes[2].plot(ts.time, np.degrees(ts.omega_mag), color=COLORS[3])
    axes[2].set(xlabel="Tempo (s)", ylabel="Módulo da taxa angular (°/s)", title="Rotação do veículo")
    fig.tight_layout()
    save_figure(fig, path)


def _atmosphere(metrics, path):
    """Mostre apenas a cobertura do perfil usado, com vento vetorial TO."""
    atm = metrics.atmosphere
    fig, axes = plt.subplots(2, 3, figsize=(12, 8))
    direction = np.array(atm.wind_direction, copy=True)
    direction[atm.wind_speed < 1e-6] = np.nan
    # Não trace segmentos através da descontinuidade circular de 360°.
    direction[np.r_[False, np.abs(np.diff(direction)) > 180]] = np.nan
    for axis, values, label in zip(axes.ravel(),
            (atm.wind_speed, direction, atm.wind_u, atm.wind_v, atm.density, atm.speed_of_sound),
            ("Módulo do vento (m/s)", "Azimute PARA ONDE sopra (°)", "Vento para leste U (m/s)",
             "Vento para norte V (m/s)", "Densidade (kg/m³)", "Velocidade do som (m/s)")):
        axis.plot(values, atm.altitude_agl, color=COLORS[0])
        axis.set(xlabel=label, ylabel="Altura AGL (m)")
    fig.suptitle(f"Atmosfera usada: {metrics.environment_type} · {atm.coverage_status}", fontsize=11)
    fig.tight_layout()
    save_figure(fig, path)


def postprocess_flight(metrics, output: Path, *, label=None, atmosphere=None):
    """Produza automaticamente uma galeria a partir de um único FlightMetrics.

    Preserva as métricas e amostras para redesenho offline. Falhas não são
    ocultadas; grandezas não finitas tornam indisponível somente o painel que
    as exige. O tempo deve ser finito e não decrescente; repetições são
    removidas apenas da visualização, preservando o arquivo de métricas.
    """
    from . import plot_registry as plots
    ts = metrics.timeseries
    if len(ts.time) < 2 or not np.isfinite(ts.time).all() or np.any(np.diff(ts.time) < 0):
        raise ValueError("Pós-processamento exige tempo finito e não decrescente")
    if any(np.shape(getattr(ts, field.name)) != np.shape(ts.time) for field in dataclasses.fields(ts)):
        raise ValueError("Séries do voo têm tamanhos incompatíveis")
    gallery = Gallery(Path(output) / "plots", label or metrics.project_name, [
        "As curvas são amostras interpoladas da solução; os eventos tabulados mantêm os valores canônicos do integrador.",
        "Aceleração inercial não equivale à força específica de uma IMU; picos de abertura numéricos não são cargas estruturais validadas.",
        "Q·α é um indicador aerodinâmico, não um momento fletor. Não são desenhados limites de segurança universais.",
        "O perfil atmosférico representa a entrada usada, sem atribuir precisão observacional ao modelo.",
    ])
    write_json_atomic({"schema_version": VERSION, "label": gallery.title, "metrics": _plain(metrics),
                       "atmosphere": _plain(atmosphere.to_dict(orient="list")) if atmosphere is not None else None}, gallery.directory / "flight_data.json")
    _, indices = np.unique(ts.time, return_index=True)
    if len(indices) < 2:
        raise ValueError("São necessários dois instantes distintos para desenhar o voo")
    if len(indices) < len(ts.time):
        ts = dataclasses.replace(ts, **{field.name: getattr(ts, field.name)[indices] for field in dataclasses.fields(ts)})
        metrics = dataclasses.replace(metrics, timeseries=ts)
        gallery.notes.append("Instantes repetidos foram removidos somente da visualização; as métricas arquivadas permanecem intactas.")
    if ts.altitude_agl[-1] > .1:
        metrics = dataclasses.replace(metrics, events=dataclasses.replace(metrics.events, touchdown=None))
        gallery.notes.append("Integração encerrada acima do solo: não há confirmação de impacto nem de voo completo.")
    events = event_table(metrics)
    gallery.table("eventos.csv", events)
    gallery.table("series.csv", pd.DataFrame({field.name: getattr(ts, field.name) for field in dataclasses.fields(ts)}))
    entries = [
        ("01_visao_geral", "Visão geral do voo", "Voo completo; linhas verticais indicam eventos e pontos vermelhos indicam máximos amostrados, que podem diferir dos extremos do integrador.", lambda p: _flight_overview(metrics, events, p), ("altitude_agl", "speed", "velocity_z", "mach", "dynamic_pressure", "acceleration")),
        ("02_trajetoria_3d", "Trajetória 3D e projeções", "Sistema local: X para leste, Y para norte e altura sobre a rampa. Cor representa tempo, não velocidade. Trajetória simulada, sem mapa de terreno.", lambda p: _trajectory(metrics, events, p), ("x", "y", "altitude_agl")),
        ("03_eventos", "Cronologia dos eventos", "Somente eventos registrados dentro do intervalo integrado; comando e abertura de paraquedas são instantes distintos.", lambda p: _timeline(events, p), ()),
        ("04_propulsao", "Propulsão e consumo de massa", "Empuxo, razão empuxo/peso (g₀ = 9,80665 m/s²), massa e impulso integrado da série; a linha de impulso total usa a métrica canônica do motor.", lambda p: plots.generate_mass_and_propulsion_chart(metrics, p), ("thrust", "mass")),
        ("05_subida", "Cinemática da subida", "Detalhe da subida até a vizinhança do apogeu; aceleração expressa em g₀.", lambda p: plots.generate_kinematics_chart(metrics, p), ("altitude_agl", "speed", "mach", "acceleration", "acceleration_z")),
        ("06_cargas", "Pressão dinâmica e Q·α", "Max-Q e pico do indicador Q·α na janela de análise registrada nas métricas. Este indicador não substitui cálculo estrutural.", lambda p: plots.generate_propulsion_and_loads_chart(metrics, p), ("dynamic_pressure", "q_alpha")),
        ("07_estabilidade", "CG, CP e margens de estabilidade", "CP avaliado no Mach instantâneo, CG no tempo do voo. A referência em Mach zero é mostrada separadamente da margem no Mach do voo; ambas usam o diâmetro e a orientação do modelo. Valores negativos permanecem visíveis.", lambda p: plots.generate_stability_and_attitude_chart(metrics, p), ("cg", "cp", "static_margin")),
        ("08_descida", "Descida e recuperação", "Velocidade vertical assinada: valores negativos indicam descida. Eventos de abertura indicam o modelo empregado, sem inferir cargas reais de abertura.", lambda p: plots.generate_recovery_descent_chart(metrics, p), ("altitude_agl", "velocity_z")),
        ("09_fases", "Fases, envelope e rotação", "Trajetória no plano altura–velocidade vertical, pressão dinâmica–Mach e módulo da taxa angular. As linhas conectam amostras no tempo.", lambda p: _phase(metrics, p), ("altitude_agl", "velocity_z", "mach", "dynamic_pressure", "omega_mag")),
        ("10_atmosfera", "Atmosfera usada na simulação", "Alturas AGL. U positivo para leste e V positivo para norte. Direção TO, medida do norte no sentido horário; direção indefinida em calmaria. Cobertura limitada ao perfil disponível.", lambda p: _atmosphere(metrics, p), ()),
    ]
    for stem, title, caption, draw, fields in entries:
        missing = [name for name in fields if not np.isfinite(getattr(ts, name)).all()]
        reason = "Série ausente/não finita: " + ", ".join(missing) if missing else None
        if stem == "03_eventos" and events.empty:
            reason = "Registro canônico de eventos ausente"
        if stem == "04_propulsao" and (not np.isfinite(metrics.burnout_time) or metrics.burnout_time <= 0):
            reason = "Sem intervalo de propulsão positivo"
        if stem == "10_atmosfera":
            atm = metrics.atmosphere
            arrays = [getattr(atm, name) for name in ("altitude_agl", "wind_u", "wind_v", "wind_speed", "wind_direction", "density", "speed_of_sound")]
            if any(len(array) < 2 or not np.isfinite(array).all() for array in arrays) or len({len(array) for array in arrays}) != 1:
                reason = "Perfil atmosférico ausente ou incompleto"
        if stem == "08_descida" and ts.time[-1] <= metrics.apogee_time:
            reason = "Integração encerrada sem trecho de descida"
        if stem == "07_estabilidade" and metrics.cp_zero_mach_m is None:
            reason = "Dados legados sem referência de CP; execute novamente o voo com a extração corrigida"
        gallery.add(stem, title, caption, draw, reason)
    def thermodynamics(path):
        fig, axes = plt.subplots(1, 2, figsize=(9, 5))
        z = atmosphere["altitude_asl_m"] - metrics.elevation_m
        window = (z >= metrics.atmosphere.altitude_agl[0]) & (z <= metrics.atmosphere.altitude_agl[-1])
        axes[0].plot(atmosphere.loc[window, "temperature_k"], z[window], color=COLORS[0])
        axes[1].semilogx(atmosphere.loc[window, "pressure_pa"], z[window], color=COLORS[1])
        for axis, label in zip(axes, ("Temperatura (K)", "Pressão (Pa; escala logarítmica)")):
            axis.set(xlabel=label, ylabel="Altura AGL (m)")
        fig.suptitle(f"Termodinâmica da atmosfera arquivada · {metrics.environment_type}")
        fig.tight_layout()
        save_figure(fig, path)
    available = atmosphere is not None and {"altitude_asl_m", "temperature_k", "pressure_pa"}.issubset(atmosphere)
    if available:
        values = atmosphere[["altitude_asl_m", "temperature_k", "pressure_pa"]].to_numpy(dtype=float)
        z = values[:, 0] - metrics.elevation_m
        available = len(values) >= 2 and np.isfinite(values).all() and (values[:, 1:] > 0).all() and np.diff(z).min() > 0 and np.count_nonzero((z >= metrics.atmosphere.altitude_agl[0]) & (z <= metrics.atmosphere.altitude_agl[-1])) >= 2
    gallery.add("11_termodinamica", "Temperatura e pressão atmosféricas", "Fonte: atmosfera efetivamente usada e arquivada, na faixa de altura do perfil de voo. Altura AGL = altitude ASL do modelo menos elevação da rampa. Não há extrapolação de cobertura.", thermodynamics, None if available else "Temperatura/pressão ausentes, inválidas ou sem dois níveis na faixa de voo")
    def attitude(path):
        fig, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
        mask = (ts.time >= metrics.rail_exit_time) & (ts.time <= metrics.apogee_time)
        axes[0].plot(ts.time[mask], ts.angle_of_attack[mask], color=COLORS[3])
        axes[0].set(ylabel="Ângulo de ataque (°)", title="Ângulo de ataque após saída da rampa · somente subida")
        axes[1].plot(ts.time[mask], np.degrees(ts.omega_mag[mask]), color=COLORS[0])
        axes[1].set(xlabel="Tempo (s)", ylabel="Módulo da taxa angular (°/s)")
        fig.tight_layout()
        save_figure(fig, path)
    gallery.add("12_atitude", "Ângulo de ataque e rotação na subida", "Ângulo de ataque é relativo ao escoamento; taxas são o módulo da rotação do corpo. Valores em baixa velocidade requerem cautela, sem validação experimental implícita.", attitude,
                None if np.isfinite(ts.angle_of_attack).all() and np.isfinite(ts.omega_mag).all() else "Séries de atitude incompletas")
    return gallery.finish()


def _values(frame, name):
    """Obtenha valores finitos; contagens usadas são explícitas em cada painel."""
    values = pd.to_numeric(frame[name], errors="raise").to_numpy(dtype=float)
    return values[np.isfinite(values)]


def _panels(names, title, draw):
    """Crie painéis separados para grandezas com unidades diferentes."""
    rows = (len(names) + 2) // 3
    fig, axes = plt.subplots(rows, 3, figsize=(12, 3.3 * rows), squeeze=False)
    for axis, name in zip(axes.ravel(), names):
        draw(axis, name)
    for axis in axes.ravel()[len(names):]:
        axis.set_visible(False)
    fig.suptitle(title)
    fig.tight_layout()
    return fig


def postprocess_campaign(directory: Path):
    """Desenhe Monte Carlo a partir das tabelas persistidas de um cenário.

    Não reamostra entradas e não reconstrói trajetórias a partir de escalares.
    P05–P95 descrevem dispersão, não intervalo de confiança da mediana. Elipses
    vêm da análise canônica e mantêm a hipótese gaussiana explicitamente.
    """
    directory = Path(directory)
    outputs = pd.read_parquet(directory / "outputs.parquet")
    gallery = Gallery(directory / "plots", f"Monte Carlo · {directory.parent.parent.name} · {directory.name}", [
        f"Casos exportados: {len(outputs)}. Cada painel informa sua contagem de valores finitos.",
        "Quantis são empíricos. P05–P95 é uma faixa de dispersão dos casos, não uma garantia nem intervalo de confiança.",
        "Correlações são associações da amostra; não demonstram causalidade. Ausência de variação não define correlação.",
        "Trajetórias 3D individuais não são recuperáveis das métricas escalares do modo compacto; não são inventadas.",
    ])
    if (directory / "failures.parquet").exists():
        failures = pd.read_parquet(directory / "failures.parquet")
        gallery.notes.append(f"Falhas registradas: {len(failures)}. Os gráficos de resultados usam os casos exportados; falhas podem enviesar a amostra.")
        gallery.table("falhas.csv", failures)
    if len(outputs) < 3:
        gallery.notes.append("Amostra com menos de 3 casos: adequada apenas para verificar o software; não caracteriza dispersão estatística nem convergência.")
    gallery.table("resultados.csv", outputs)
    names = [name for name in METRICS if name in outputs and len(_values(outputs, name))]
    if not names:
        gallery.add("01_distribuicoes", "Distribuições", "Não há resultados finitos para analisar.", None, "Nenhum caso com grandezas suportadas")
        return gallery.finish()

    def distributions(path):
        def draw(axis, name):
            values = _values(outputs, name)
            label, unit = METRICS[name]
            axis.hist(values, bins=min(30, max(1, int(np.sqrt(len(values))))), color=COLORS[0], alpha=.75)
            for q, color in zip((.05, .5, .95), COLORS[1:]):
                axis.axvline(np.quantile(values, q), color=color, ls="--", label=f"P{int(100*q):02}")
            axis.set(xlabel=f"{label} ({unit})", ylabel="Contagem de casos", title=f"N válido = {len(values)} / {len(outputs)}")
            axis.legend(fontsize=7)
        save_figure(_panels(names, "Distribuições dos resultados", draw), path)

    gallery.add("01_distribuicoes", "Distribuições e quantis", "Cada histograma tem unidade própria e contagem válida; linhas indicam P05, P50 e P95 da amostra.", distributions)

    def ecdfs(path):
        def draw(axis, name):
            values = np.sort(_values(outputs, name))
            label, unit = METRICS[name]
            axis.step(np.r_[values[0], values], np.r_[0, np.arange(1, len(values)+1) / len(values)], where="post", color=COLORS[0])
            axis.set(xlabel=f"{label} ({unit})", ylabel="Fração acumulada (1)", ylim=(0, 1.02), title=f"N válido = {len(values)}")
        save_figure(_panels(names, "Distribuições acumuladas empíricas (ECDF)", draw), path)
    gallery.add("02_ecdfs", "Probabilidades acumuladas", "A ordenada é a fração de casos com resultado menor ou igual ao valor no eixo horizontal. Grandezas de unidades distintas ficam em painéis separados.", ecdfs)

    landing = outputs[["landing_east", "landing_north"]].dropna() if {"landing_east", "landing_north"}.issubset(outputs) else pd.DataFrame()
    if not landing.empty:
        landing = landing[np.isfinite(landing.to_numpy(dtype=float)).all(axis=1)]
    def dispersion(path):
        from matplotlib.patches import Ellipse
        fig, axis = plt.subplots(figsize=(8, 7))
        axis.scatter(landing["landing_east"], landing["landing_north"], s=12, alpha=.45, label=f"Casos válidos: {len(landing)}")
        axis.scatter([0], [0], marker="*", s=100, color="black", label="Rampa")
        ellipses_path = directory / "ellipses.parquet"
        if ellipses_path.exists():
            for i, row in pd.read_parquet(ellipses_path).iterrows():
                values = [row.get(key) for key in ("center_east", "center_north", "major_semi_axis", "minor_semi_axis", "orientation_deg")]
                if any(value is None or not np.isfinite(value) for value in values) or min(values[2:4]) <= 0:
                    continue
                east, north, major, minor, angle = values
                axis.add_patch(Ellipse((east, north), 2*major, 2*minor, angle=angle, fill=False, color=COLORS[i % len(COLORS)], label=f"Elipse gaussiana {row['probability']:.0%}"))
        axis.set(xlabel="Leste da rampa (m)", ylabel="Norte da rampa (m)", title="Dispersão de pouso simulada · projeção local")
        axis.set_aspect("equal", adjustable="datalim")
        axis.legend(fontsize=8)
        fig.tight_layout()
        save_figure(fig, path)
    gallery.add("03_dispersao", "Dispersão no solo", "Elipses de covariância, quando disponíveis, supõem distribuição gaussiana bidimensional. Não são fronteiras garantidas de segurança nem probabilidades empíricas exatas.", dispersion, "Coordenadas de pouso ausentes" if landing.empty else None)

    def surface(path):
        from antares_fd.analysis.uq import empirical_landing_surface
        result = empirical_landing_surface(landing, bins=min(30, max(4, int(np.sqrt(len(landing))))))
        east, north = np.asarray(result["east_edges"]), np.asarray(result["north_edges"])
        density = np.asarray(result["density"]).T
        fig = plt.figure(figsize=(12, 5))
        ax = fig.add_subplot(121)
        mesh = ax.pcolormesh(east, north, density, shading="auto", cmap="viridis")
        fig.colorbar(mesh, ax=ax, label="Densidade empírica (1/m²)")
        ax.set(xlabel="Leste (m)", ylabel="Norte (m)", title="Histograma espacial normalizado")
        ax.set_aspect("equal", adjustable="box")
        ax3 = fig.add_subplot(122, projection="3d")
        xx, yy = np.meshgrid((east[1:]+east[:-1])/2, (north[1:]+north[:-1])/2)
        ax3.plot_surface(xx, yy, density, cmap="viridis")
        ax3.set(xlabel="Leste (m)", ylabel="Norte (m)", zlabel="Densidade (1/m²)", title="Mesma densidade em 3D")
        fig.tight_layout()
        save_figure(fig, path)
    can_surface = len(landing) >= 3 and (np.ptp(landing.to_numpy(), axis=0) > 0).all()
    gallery.add("04_densidade_3d", "Densidade espacial 2D e 3D", "Histograma normalizado por área; altura representa densidade por m², não altitude do foguete. A aparência depende do número de bins.", surface, None if can_surface else "Exige ≥3 pousos válidos e dispersão em ambos os eixos")

    convergence_path = directory / "convergence.parquet"
    convergence = pd.read_parquet(convergence_path) if convergence_path.exists() else pd.DataFrame()
    if not convergence.empty and "value" in convergence:
        convergence = convergence[np.isfinite(convergence["value"]) & convergence["checkpoint"].notna()]
    else:
        convergence = pd.DataFrame()
    def convergence_plot(path):
        metrics = list(convergence["metric"].unique())
        def draw(axis, name):
            rows = convergence[convergence["metric"] == name]
            axis.plot(rows["checkpoint"], rows["value"], "o-", color=COLORS[0])
            unit = "m²" if name == "landing_ellipse_95_area" else "m/s" if name.startswith("touchdown_velocity") else "J" if name.startswith("touchdown_energy") else "m" if name.startswith(("apogee_", "landing_")) else "1"
            axis.set(xlabel="Casos no checkpoint", ylabel=f"Valor ({unit})", title=name)
        save_figure(_panels(metrics, "Histórico das métricas de convergência", draw), path)
    gallery.add("05_convergencia", "Convergência da campanha", "Histórico canônico por checkpoint; uma curva visualmente estável não substitui os critérios numéricos de convergência registrados pela análise.", convergence_plot, None if not convergence.empty else "Sem checkpoints disponíveis")

    sensitivity_path = directory / "sensitivity.parquet"
    sensitivity = pd.read_parquet(sensitivity_path) if sensitivity_path.exists() else pd.DataFrame()
    if not sensitivity.empty:
        sensitivity = sensitivity[np.isfinite(sensitivity["coefficient"])]
    def sensitivity_plot(path):
        selected = list(sensitivity["output"].unique())
        def draw(axis, name):
            rows = sensitivity[sensitivity["output"] == name].sort_values("coefficient")
            axis.barh(rows["input"], rows["coefficient"], color=COLORS[0])
            axis.set(xlabel="Associação de Spearman ρ (1)", xlim=(-1, 1), title=METRICS.get(name, (name, ""))[0])
        save_figure(_panels(selected, "Sensibilidade por associação de postos", draw), path)
    gallery.add("06_sensibilidade", "Associação entre entradas e resultados", "Coeficientes canônicos de Spearman, sem inferência causal. Entradas constantes ou amostras insuficientes não produzem coeficientes válidos.", sensitivity_plot, None if not sensitivity.empty else "Sem coeficientes finitos")

    def correlations(path):
        columns = [name for name in names if len(_values(outputs, name)) >= 3 and np.std(_values(outputs, name)) > 0]
        frame = outputs[columns].replace([np.inf, -np.inf], np.nan)
        correlation = frame.corr(method="spearman", min_periods=3)
        fig, axis = plt.subplots(figsize=(9, 8))
        matrix = axis.imshow(correlation, vmin=-1, vmax=1, cmap="coolwarm")
        labels = [METRICS[name][0] for name in columns]
        axis.set_xticks(range(len(columns)), labels, rotation=60, ha="right")
        axis.set_yticks(range(len(columns)), labels)
        for i in range(len(columns)):
            for j in range(len(columns)):
                value = correlation.iloc[i, j]
                axis.text(j, i, f"{value:.2f}" if np.isfinite(value) else "N/D", ha="center", va="center", fontsize=7)
        fig.colorbar(matrix, ax=axis, label="Spearman ρ (1)")
        axis.set_title("Correlações entre saídas · pares finitos ≥3")
        fig.tight_layout()
        save_figure(fig, path)
        gallery.table("correlacoes.csv", correlation.reset_index())
        valid = frame.notna().astype(int)
        gallery.table("contagens_correlacoes.csv", (valid.T @ valid).reset_index())
    variable_names = [name for name in names if len(_values(outputs, name)) >= 3 and np.std(_values(outputs, name)) > 0]
    gallery.add("07_correlacoes", "Correlações entre resultados", "Correlação de postos calculada por pares finitos; contagens por par acompanham a tabela. Colunas constantes são excluídas.", correlations, None if len(variable_names) >= 2 else "Exige ≥2 grandezas variáveis e ≥3 valores por grandeza")

    compliance_path = directory / "compliance.parquet"
    compliance = pd.read_parquet(compliance_path) if compliance_path.exists() else pd.DataFrame()
    def compliance_plot(path):
        fig, axis = plt.subplots(figsize=(9, 5))
        axis.barh(compliance["requirement"], compliance["probability_satisfied"], color=COLORS[2])
        axis.set(xlabel="Fração de casos que atende ao requisito (1)", xlim=(0, 1.05), title="Requisitos configurados · estimativa amostral")
        fig.tight_layout()
        save_figure(fig, path)
    gallery.add("08_requisitos", "Atendimento aos requisitos", "Apenas requisitos explicitamente configurados são avaliados. Consulte compliance.parquet para contagens e limites estatísticos; falhas de execução não contam como sucesso.", compliance_plot, None if not compliance.empty else "Nenhum requisito avaliado")
    return gallery.finish()


def postprocess_scenarios(directory: Path):
    """Compare cenários concluídos, preservando IDs no cálculo de diferenças."""
    directory = Path(directory)
    tables = {path.parent.name: pd.read_parquet(path) for path in sorted((directory / "scenarios").glob("*/outputs.parquet"))}
    gallery = Gallery(directory / "plots", f"Comparação de cenários · {directory.name}", [
        "Resultados simulados com população comum quando os IDs dos casos coincidem.",
        "Comparações emparelhadas usam apenas IDs presentes nos dois cenários; não subtraem linhas por posição.",
    ])
    if not tables:
        raise ValueError("Nenhuma tabela de resultados de cenários encontrada")
    for scenario in tables:
        gallery.notes.append(f"{scenario}: {len(tables[scenario])} casos exportados; galeria própria em ../scenarios/{scenario}/plots/index.html")
    names = [name for name in METRICS if any(name in frame and len(_values(frame, name)) for frame in tables.values())]
    def comparison(path):
        def draw(axis, name):
            for i, (scenario, frame) in enumerate(tables.items()):
                if name in frame and len(values := _values(frame, name)):
                    lo, median, hi = np.quantile(values, [.05, .5, .95])
                    axis.errorbar(median, i, xerr=[[median-lo], [hi-median]], fmt="o", color=COLORS[i % len(COLORS)])
            axis.set_yticks(range(len(tables)), list(tables))
            label, unit = METRICS[name]
            axis.set(xlabel=f"{label} ({unit})")
        save_figure(_panels(names, "Cenários · mediana e faixa empírica P05–P95", draw), path)
    gallery.add("01_cenarios", "Comparação entre cenários", "Pontos: medianas; barras: P05–P95 dos casos de cada cenário. As barras descrevem dispersão, não incerteza da mediana.", comparison, None if names else "Sem resultados finitos")
    if len(tables) > 1:
        reference = "nominal" if "nominal" in tables else next(iter(tables))
        differences = paired_differences(tables, reference)
        gallery.table("diferencas_emparelhadas.csv", differences)
        gallery.notes.append(f"Referência para diferenças: {reference}. Diferença = cenário − referência, por case_id; não representa erro em relação ao voo real.")
        def paired_plot(path):
            metrics = list(differences["metric"].unique())
            def draw(axis, name):
                for i, (scenario, frame) in enumerate(differences[differences["metric"] == name].groupby("scenario")):
                    values = frame["difference"]
                    lo, median, hi = np.quantile(values, [.05, .5, .95])
                    axis.errorbar(median, i, xerr=[[median-lo], [hi-median]], fmt="o", color=COLORS[i % len(COLORS)])
                    axis.text(median, i + .12, f"{scenario} · N={len(values)}", fontsize=7)
                axis.axvline(0, color="gray", lw=.8)
                axis.set(xlabel=f"Δ {METRICS[name][0]} ({METRICS[name][1]})", yticks=[])
            save_figure(_panels(metrics, f"Diferenças emparelhadas em relação a {reference}", draw), path)
        gallery.add("02_diferencas", "Efeito das falhas por realização", "Subtração de resultados do mesmo case_id entre cenários. Pontos: medianas das diferenças; barras: P05–P95. IDs sem par são excluídos e não imputados.", paired_plot, None if not differences.empty else "Sem pares de IDs e métricas finitas")
    return gallery.finish()


def paired_differences(tables, reference):
    """Subtraia resultados por ID único e par finito, nunca por ordem de linha."""
    rows = []
    for name, frame in tables.items():
        if "case_id" not in frame or frame["case_id"].isna().any() or frame["case_id"].duplicated().any():
            raise ValueError(f"Comparação exige case_id único e não nulo: {name}")
    base = tables[reference].set_index("case_id")
    for scenario, frame in tables.items():
        if scenario == reference:
            continue
        other = frame.set_index("case_id")
        common = base.index.intersection(other.index)
        for name in METRICS:
            if name not in base or name not in other:
                continue
            a, b = base.loc[common, name].to_numpy(dtype=float), other.loc[common, name].to_numpy(dtype=float)
            valid = np.isfinite(a) & np.isfinite(b)
            rows.append(pd.DataFrame({"scenario": scenario, "reference": reference, "case_id": common[valid], "metric": name, "unit": METRICS[name][1], "difference": b[valid] - a[valid]}))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["scenario", "reference", "case_id", "metric", "unit", "difference"])


def reprocess_flight(source: Path, output: Path):
    """Redesenhe uma galeria arquivada em uma pasta nova, sem tocar sua origem."""
    from antares_fd.analysis.flight_metrics import AtmosphereProfile, EventRecord, EventRegistry, FlightMetrics, FlightTimeSeries, ParachuteEvent
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Use uma pasta nova para o pós-processamento: {output}")
    document = json.loads((source / "plots/flight_data.json").read_text(encoding="utf-8"))
    values = document["metrics"]
    values["timeseries"] = FlightTimeSeries(**{name: np.asarray(array, dtype=float) for name, array in values["timeseries"].items()})
    atm = values["atmosphere"]
    for field in dataclasses.fields(AtmosphereProfile):
        if field.name not in {"coverage_status", "coverage_bounds_asl_m"}:
            atm[field.name] = np.asarray(atm[field.name], dtype=float)
    values["atmosphere"] = AtmosphereProfile(**atm)
    for key in ("drogue_event", "main_event"):
        values[key] = ParachuteEvent(**values[key]) if values[key] else None
    values["events"] = EventRegistry(**{key: (ParachuteEvent(**value) if "deploy_time" in value else EventRecord(**value)) if value else None for key, value in values["events"].items()})
    atmosphere = pd.DataFrame(document["atmosphere"]) if document.get("atmosphere") else None
    return postprocess_flight(FlightMetrics(**values), output, label=document["label"], atmosphere=atmosphere)


def reprocess(source: Path, output: Path):
    """Redesenhe voo ou campanha em destino novo, copiando somente suas tabelas.

    A origem e seus hashes ficam intactos. A função não integra voos, não
    sorteia casos e não importa MAGI. Campanhas antigas só precisam das tabelas
    canônicas; voos precisam de plots/flight_data.json, salvo pela nova rotina.
    """
    import shutil
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Use uma pasta nova para o pós-processamento: {output}")
    if (source / "plots/flight_data.json").is_file():
        return reprocess_flight(source, output)
    paths = sorted((source / "scenarios").glob("*/outputs.parquet"))
    if (source / "outputs.parquet").is_file():
        paths = [source / "outputs.parquet"]
    if not paths:
        raise ValueError("Sem dados de pós-processamento: exige plots/flight_data.json ou outputs.parquet")
    for path in paths:
        destination = output / path.parent.relative_to(source)
        destination.mkdir(parents=True, exist_ok=True)
        for name in ("outputs", "failures", "ellipses", "convergence", "sensitivity", "compliance"):
            original = path.parent / (name + ".parquet")
            if original.is_file():
                shutil.copyfile(original, destination / original.name)
        postprocess_campaign(destination)
    return postprocess_scenarios(output) if (output / "scenarios").exists() else output / "plots"
