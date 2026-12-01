"""Análise estrutural opcional, posterior ao voo; sem realimentar o RocketPy.

Uma viga equivalente fornece modos de flexão e resposta linear condicional às
resultantes aerodinâmicas. Configuração e hipóteses acompanham cada execução.
Não reconstrói vibração medida nem substitui um modelo aeroelástico acoplado.
"""
from __future__ import annotations

import importlib.metadata
from pathlib import Path
import shutil

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
import numpy as np
import pandas as pd
import yaml

from antares_fd.analysis.vibration import (
    damping_ratios, elastic_compliance, forced_modal_response, free_free_modes,
    interpolation_matrix, point_load, tube_second_moment,
)
from antares_fd.config.project import sha256
from antares_fd.reporting.postprocess import Gallery
from antares_fd.reporting.theme import save_figure
from antares_fd.storage import write_json_atomic


LIMITATIONS = [
    "Viga equivalente isotrópica Euler–Bernoulli, linear, livre–livre; válida fora da rampa.",
    "Massa residual uniforme; massas pontuais redistribuem a massa total, sem somá-la duas vezes. Não reproduz automaticamente CG e inércias do veículo.",
    "Seções perfeitamente unidas. Não inclui flexibilidade de juntas, cascas, aletas locais, torção, cisalhamento, inércia rotacional, slosh ou não linearidades.",
    "Resposta apenas na costa, antes de qualquer evento de recuperação, com massa e modos congelados. Condição inicial: equilíbrio elástico da carga inicial; velocidade modal zero.",
    "Resultantes R1/R2 no CP e binários residuais no centro de massa seco preservam força e momento totais; essa distribuição espacial não é única.",
    "Cargas e momentos no referencial do corpo RocketPy. Deslocamentos são relativos ao corpo rígido, sem adicionar novamente aceleração de translação/rotação.",
    "Não inclui acústica, vibração do motor, buffeting não resolvido, efeito giroscópico, pré-carga axial, flutter ou choque de ejeção/paraquedas.",
    "Interpolar as cargas não cria conteúdo de alta frequência. A amplitude é condicional às cargas resolvidas, não uma previsão da vibração total do voo.",
    "Sem calibração experimental. Frequências estimadas e animação não demonstram ressonância ocorrida no voo.",
]


def structural_definition(settings, vehicle):
    """Valide seções contíguas e converta E, diâmetro e espessura em EI (SI).

    Frações longitudinais usam nariz=0 e cauda=1. A definição independe do
    foguete nominal: comprimento e diâmetro vêm do vehicle.yaml aplicado.
    """
    if settings.get("boundary", "free_free") != "free_free":
        raise ValueError("Vibração: somente contorno free_free está implementado")
    length = float(vehicle["geometry"]["total_length"])
    diameter = float(vehicle["geometry"]["reference_diameter"])
    elements, modes = settings.get("elements", 24), settings.get("modes", 3)
    if not np.isfinite([length, diameter]).all() or min(length, diameter) <= 0:
        raise ValueError("Vibração: comprimento e diâmetro positivos são obrigatórios")
    if type(elements) is not int or not 8 <= elements <= 128 or type(modes) is not int or not 1 <= modes <= 6:
        raise ValueError("Vibração: use 8..128 elementos e 1..6 modos")
    sections, end = [], 0.
    for row in settings["sections"]:
        start, stop = float(row["start_fraction"]), float(row["end_fraction"])
        young = float(row["young_modulus_pa"])
        outer = float(row.get("outer_diameter_m", diameter))
        thickness = float(row["wall_thickness_m"])
        if not np.isfinite([start, stop, young]).all() or not np.isclose(start, end, atol=1e-10, rtol=0) or not start < stop <= 1 or young <= 0:
            raise ValueError("Vibração: seções devem cobrir [0,1], sem lacunas/sobreposição, com E > 0")
        sections.append((start*length, stop*length, young*tube_second_moment(outer, thickness)))
        end = stop
    if not np.isclose(end, 1., atol=1e-10, rtol=0):
        raise ValueError("Vibração: seções devem cobrir todo o comprimento")
    points = [(float(row["station_m"]), float(row["mass_kg"])) for row in settings.get("point_masses", [])]
    if any(not np.isfinite([s, m]).all() or not 0 <= s <= length or m < 0 for s, m in points):
        raise ValueError("Vibração: massa pontual inválida ou fora do foguete")
    damping_ratios(settings["damping_ratio"], modes)
    return {"length": length, "diameter": diameter, "elements": elements, "modes": modes,
            "sections": sections, "points": points, "damping": settings["damping_ratio"]}


def equivalent_beam(definition, mass_kg, *, refinement=1):
    """Distribua a massa não localizada uniformemente e monte a malha Hermite.

    Pontos e fronteiras de seções são nós exatos. A massa total é sempre a do
    RocketPy no instante escolhido; massas localizadas precisam estar incluídas
    nela. Não há adição implícita da massa geométrica de um tubo fictício.
    """
    length = definition["length"]
    residual = float(mass_kg) - sum(m for _, m in definition["points"])
    if not np.isfinite(residual) or residual <= 0:
        raise ValueError("Vibração: massas pontuais devem somar menos que a massa total RocketPy")
    nodes = np.unique(np.r_[np.linspace(0, length, definition["elements"]*refinement+1),
                            [s for s, _, _ in definition["sections"]],
                            [s for s, _ in definition["points"]]])
    midpoints = (nodes[:-1] + nodes[1:])/2
    ei = np.empty(len(midpoints))
    for start, stop, stiffness in definition["sections"]:
        ei[(midpoints >= start) & (midpoints < stop)] = stiffness
    return free_free_modes(nodes, ei, residual/length, point_masses=definition["points"], modes=definition["modes"])


def rocket_station(position, vehicle, length):
    """Converta coordenada longitudinal RocketPy para distância desde o nariz.

    Origem deve ser nose_tip ou tail_tip. Não deduz uma origem desconhecida.
    A orientação é a usada pelo construtor RocketPy, não a direção do vento.
    """
    system = vehicle["coordinate_system"]
    origin = system["origin"]
    orientation = system["rocketpy_orientation"]
    if origin not in {"nose_tip", "tail_tip"} or orientation not in {"nose_to_tail", "tail_to_nose"}:
        raise ValueError("Vibração: origem/orientação longitudinal não suportada")
    return (0. if origin == "nose_tip" else length) + (1 if orientation == "nose_to_tail" else -1)*np.asarray(position)


def resultant_modal_forces(model, stations_cp, station_reference, r1, r2, m1, m2):
    """Projete resultantes em dois planos mantendo o momento no CDM seco.

    s cresce nariz->cauda, oposto ao eixo corporal e3. Assim My=-delta_s*Fx
    e Mx=+delta_s*Fy. Os binários residuais abaixo garantem a mesma resultante
    e o mesmo momento, mesmo quando CP varia com Mach. O RocketPy calcula seus
    momentos aerodinâmicos em torno do centro de massa seco (CDM).
    """
    arrays = np.broadcast_arrays(stations_cp, r1, r2, m1, m2)
    if not all(np.isfinite(a).all() for a in arrays):
        raise ValueError("Vibração: cargas e posições precisam ser finitas")
    result_x, result_y = [], []
    for cp, fx, fy, mx, my in zip(*arrays):
        delta = cp - station_reference
        result_x.append(model.shapes.T @ (point_load(model, cp, fx) + point_load(model, station_reference, moment_nm=-my-delta*fx)))
        result_y.append(model.shapes.T @ (point_load(model, cp, fy) + point_load(model, station_reference, moment_nm=mx-delta*fy)))
    return np.asarray(result_x), np.asarray(result_y)


def coast_response(flight, vehicle, definition, model, *, samples_per_period=24):
    """Integre a resposta nas cargas nativas, de burnout até apogeu/recuperação.

    A grade fina integra os modos; não aumenta a banda física das cargas. Salva
    amostras originais e informa o maior intervalo de amostragem da fonte.
    Uma fase ausente retorna indisponibilidade, sem fabricar resposta zero.
    """
    start = max(float(flight.rocket.motor.burn_out_time), float(flight.out_of_rail_time))
    stop = min(float(flight.apogee_time), float(flight.t_final))
    for event_time, _ in flight.parachute_events:
        if float(event_time) <= stop:
            stop = float(event_time)  # conservador: termina no disparo, antes da inflação
    if stop <= start:
        return None
    if type(samples_per_period) is not int or not 16 <= samples_per_period <= 100:
        raise ValueError("Vibração: samples_per_period deve estar entre 16 e 100")
    functions = [flight.R1, flight.R2, flight.M1, flight.M2]
    source = [np.asarray(function.get_source(), dtype=float) for function in functions]
    if any(s.ndim != 2 or s.shape[1] != 2 or not np.isfinite(s).all() or np.any(np.diff(s[:, 0]) <= 0)
           or s[0, 0] > start or s[-1, 0] < stop for s in source):
        raise ValueError("Vibração: fontes aerodinâmicas inválidas ou sem cobertura da costa")
    native_t = np.unique(np.r_[start, stop, *[s[(s[:, 0] > start) & (s[:, 0] < stop), 0] for s in source]])
    loads = [np.interp(native_t, s[:, 0], s[:, 1]) for s in source]
    rocket = flight.rocket
    cp = rocket_station([rocket.cp_position(float(flight.mach_number(t))) for t in native_t], vehicle, definition["length"])
    reference = float(rocket_station(rocket.center_of_dry_mass_position, vehicle, definition["length"]))
    mass = np.array([rocket.total_mass(t) for t in native_t])
    if not np.allclose(mass, mass[0], rtol=1e-8, atol=1e-8):
        raise ValueError("Vibração: resposta com massa variável na costa não está implementada")
    modal_x, modal_y = resultant_modal_forces(model, cp, reference, *loads)
    count = int(np.ceil((stop-start)*samples_per_period*max(model.frequencies_hz)))+1
    if count > 200_000:
        raise ValueError("Vibração: janela requer mais de 200000 amostras; reduza modos/janela com revisão do modelo")
    times = np.linspace(start, stop, max(count, 2))
    modal = [np.column_stack([np.interp(times, native_t, force[:, j]) for j in range(definition["modes"])]) for force in (modal_x, modal_y)]
    qx, qy = [forced_modal_response(model, times, force, definition["damping"]) for force in modal]
    stations = np.linspace(0, definition["length"], 5)
    shapes = interpolation_matrix(model, stations) @ model.shapes
    frame = pd.DataFrame({"time_s": times})
    for index, station in enumerate(stations):
        frame[f"station_{index}_x_mm"] = 1000*(qx @ shapes[index])
        frame[f"station_{index}_y_mm"] = 1000*(qy @ shapes[index])
    native = pd.DataFrame(dict(zip(["time_s", "r1_n", "r2_n", "m1_nm", "m2_nm", "cp_station_m"], [native_t, *loads, cp])))
    # Cadência da fonte mais esparsa, não da união de grades nem da grade interpolada.
    max_gap = max(float(np.max(np.diff(s[:, 0])[((s[:-1, 0] < stop) & (s[1:, 0] > start))])) for s in source)
    return {"frame": frame, "native": native, "source_arrays": source, "stations_m": stations.tolist(), "max_source_gap_s": max_gap,
            "conservative_cadence_hz": 1/(2*max_gap), "dt_s": float(times[1]-times[0]),
            "reference_station_m": reference}


def animate_modes(model, definition, vehicle, path, *, fps=16, status="ESTIMATED"):
    """Anime modos normalizados em fase visual, com amplitude exagerada explícita.

    Todos os modos usam a mesma velocidade de exibição. Ela não representa o
    tempo físico nem a amplitude calculada. A silhueta é apenas ilustrativa.
    """
    length, diameter = definition["length"], definition["diameter"]
    stations = np.linspace(0, length, 220)
    shapes = interpolation_matrix(model, stations) @ model.shapes
    shapes /= np.max(np.abs(shapes), axis=0)
    radius = np.full_like(stations, diameter/2)
    nose = float(vehicle.get("nose", {}).get("length", .15*length))
    if nose > 0:
        radius *= np.minimum(stations/nose, 1.)
    fig, axes = plt.subplots(definition["modes"], 1, figsize=(10, 2.1*definition["modes"]), squeeze=False)
    artists = []
    for index, axis in enumerate(axes[:, 0]):
        axis.axhline(0, color="gray", ls=":", lw=.8)
        axis.set(xlim=(-.03*length, 1.03*length), ylim=(-.17*length, .17*length),
                 ylabel="Exagero visual (m)", title=f"Modo {index+1} — frequência natural estimada {model.frequencies_hz[index]:.2f} Hz")
        axis.set_aspect("equal", adjustable="box")
        upper, = axis.plot(stations, radius, color="#007acc")
        lower, = axis.plot(stations, -radius, color="#007acc")
        center, = axis.plot(stations, stations*0, color="#0b2545", lw=1)
        fins = []
        for fin in vehicle.get("fin_sets", []):
            if not fin.get("enabled", True):
                continue
            base = float(rocket_station(fin["position"], vehicle, length))
            if fin.get("type") == "freeform":
                points = np.asarray(fin["shape_points"], dtype=float)
                chord, span = float(points[-1, 0]-points[0, 0]), float(points[:, 1].max())
            else:
                chord, span = float(fin["root_chord"]), float(fin["span"])
            end = min(base+chord, length)
            positions = np.array([base, end, base+.75*(end-base), base])
            if min(positions) < 0 or max(positions) > length:
                continue  # a silhueta é opcional; não extrapolar fora da viga
            for side in (-1, 1):
                offset = side*np.array([diameter/2, diameter/2, diameter/2+span, diameter/2])
                line, = axis.plot(positions, offset, color="#64748b", lw=1)
                fins.append((line, positions, offset))
        artists.append((upper, lower, center, fins))
    axes[-1, 0].set_xlabel("Posição desde o nariz (m)")
    fig.suptitle(f"{status} — MODOS NORMALIZADOS\nAmplitude arbitrária ampliada; fase visual, sem escala de tempo físico", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, .94))
    def update(frame):
        """Atualize a linha deformada sem criar figuras ou alterar os modos."""
        for index, (upper, lower, center, fins) in enumerate(artists):
            displacement = .06*length*shapes[:, index]*np.sin(2*np.pi*frame/32)
            upper.set_ydata(displacement+radius)
            lower.set_ydata(displacement-radius)
            center.set_ydata(displacement)
            for line, positions, offset in fins:
                line.set_ydata(np.interp(positions, stations, displacement)+offset)
        return [line for upper, lower, center, fins in artists for line in (upper, lower, center, *[f[0] for f in fins])]
    try:
        animation = FuncAnimation(fig, update, frames=64, interval=1000/fps, blit=False)
        animation.save(path, writer=PillowWriter(fps=fps), dpi=100)
    finally:
        plt.close(fig)


def export_vibration(flight, config, project: Path, output: Path):
    """Leia a configuração opcional e publique resultados dentro da run.

    Arquivo ausente/desativado não executa a análise. Configuração inválida ou
    falha numérica é propagada; não publica gráficos como se fossem válidos.
    Os arquivos YAML congelados pela execução permanecem a fonte auditável.
    """
    source = Path(project)/"config/vibration.yaml"
    if not source.exists():
        return None
    document = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ValueError("vibration.yaml exige schema_version: 1")
    if type(document.get("enabled", False)) is not bool:
        raise ValueError("vibration.yaml: enabled deve ser booleano")
    if not document.get("enabled", False):
        return None
    status = document.get("data_status")
    if status not in {"DEMONSTRATION", "ESTIMATED", "MEASURED"} or not document.get("provenance"):
        raise ValueError("Vibração: informe data_status e provenance das entradas estruturais")
    definition = structural_definition(document["model"], config.vehicle)
    burnout = float(flight.rocket.motor.burn_out_time)
    dry_mass = float(flight.rocket.total_mass(burnout))
    model = equivalent_beam(definition, dry_mass)
    refined = equivalent_beam(definition, dry_mass, refinement=2)
    convergence = np.abs(model.frequencies_hz-refined.frequencies_hz)/refined.frequencies_hz
    times = np.linspace(float(flight.out_of_rail_time), float(flight.apogee_time), 16)
    masses = np.array([flight.rocket.total_mass(t) for t in times])
    frequencies = np.array([equivalent_beam(definition, mass).frequencies_hz for mass in masses])
    response = coast_response(flight, config.vehicle, definition, model,
                              samples_per_period=document.get("response", {}).get("samples_per_period", 24))
    directory = Path(output)/"plots/vibracao"
    notes = [f"Entradas estruturais: {status}. {document['provenance']}", *LIMITATIONS]
    if status == "DEMONSTRATION":
        notes.insert(0, "DEMONSTRAÇÃO COM VALORES FICTÍCIOS: não usar estes números para decisões de segurança ou dimensionamento.")
    if (convergence > .01).any():
        notes.append("Refinamento de malha alterou frequência em mais de 1%; rever discretização.")
    if response:
        notes.append(f"Maior intervalo nativo de cargas: {response['max_source_gap_s']:.4g} s. Escala conservadora de cadência 1/(2 Δtmax): {response['conservative_cadence_hz']:.3g} Hz; não é banda certificada de um sinal irregular.")
        if response["conservative_cadence_hz"] < model.frequencies_hz[0]:
            notes.append("FORÇAMENTO LIMITADO EM BANDA: a cadência das cargas não permite investigar excitação nos primeiros modos. A resposta permanece condicional à interpolação linear das resultantes disponíveis.")
    gallery = Gallery(directory, f"{status} · Flexão estimada · {project.name} · {Path(output).name}", notes)
    shutil.copy2(source, directory/"vibration_input.yaml")
    stations = np.linspace(0, definition["length"], 250)
    shapes = interpolation_matrix(model, stations) @ model.shapes
    shape_table = pd.DataFrame({"station_m": stations})
    for j in range(definition["modes"]):
        shape_table[f"mode_{j+1}_mass_normalized"] = shapes[:, j]
    gallery.table("modos.csv", shape_table)
    gallery.table("frequencias.csv", pd.DataFrame({"mode": np.arange(1, definition["modes"]+1), "natural_frequency_hz": model.frequencies_hz,
        "damping_ratio": damping_ratios(definition["damping"], definition["modes"]), "mesh_relative_difference": convergence}))
    evolution = pd.DataFrame({"time_s": times, "mass_kg": masses})
    for j in range(definition["modes"]):
        evolution[f"mode_{j+1}_hz"] = frequencies[:, j]
    gallery.table("frequencias_massa_congelada.csv", evolution)
    def modes_plot(path):
        """Mostre formas relativas; deslocamento normalizado não tem unidade."""
        fig, axis = plt.subplots(figsize=(10, 5))
        for j, frequency in enumerate(model.frequencies_hz):
            axis.plot(stations, shapes[:, j]/max(abs(shapes[:, j])), label=f"Modo {j+1}: {frequency:.2f} Hz")
        axis.axhline(0, color="gray", lw=.8)
        axis.set(xlabel="Posição desde o nariz (m)", ylabel="Deslocamento normalizado (1)", title="Formas elásticas livre–livre após a queima")
        axis.legend(); save_figure(fig, path)
    gallery.add("01_modos", "Modos de flexão", "Dois modos rígidos de cada plano foram excluídos. Modelo isotrópico: mesmos modos em dois planos ortogonais.", modes_plot)
    def evolution_plot(path):
        """Compare autovalores instantâneos; não integre base modal variável."""
        fig, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
        for j in range(definition["modes"]):
            axes[0].plot(times, frequencies[:, j], label=f"Modo {j+1}")
        axes[0].set(ylabel="Frequência natural (Hz)", title="Estimativa instantânea com redistribuição uniforme da massa")
        axes[0].legend(); axes[1].plot(times, masses)
        axes[1].set(xlabel="Tempo desde início do voo (s)", ylabel="Massa RocketPy (kg)")
        for axis in axes:
            axis.axvline(burnout, color="gray", ls=":", label="Fim da queima")
        fig.tight_layout(); save_figure(fig, path)
    gallery.add("02_frequencias_voo", "Frequências versus massa de voo", "Sistemas independentes de massa congelada, da saída da rampa ao apogeu. Não modela vibração durante perda de massa.", evolution_plot)
    frf_f = np.unique(np.r_[np.linspace(0, max(model.frequencies_hz)*1.2, 1800), model.frequencies_hz])
    frf = elastic_compliance(model, frf_f, definition["length"], definition["length"], definition["damping"])
    gallery.table("resposta_harmonica.csv", pd.DataFrame({"frequency_hz": frf_f, "tail_displacement_per_force_mm_n": abs(frf)*1000}))
    def compliance_plot(path):
        """Desenhe receptância modal elástica por força unitária na cauda."""
        fig, axis = plt.subplots(figsize=(10, 5))
        axis.semilogy(frf_f, abs(frf)*1000)
        for j, frequency in enumerate(model.frequencies_hz):
            axis.axvline(frequency, color="gray", ls=":")
            axis.text(frequency, axis.get_ylim()[1]/2, f" f{j+1}", fontsize=9)
        axis.set(xlabel="Frequência da excitação harmônica (Hz)", ylabel="Deslocamento elástico / força (mm/N)", title="Resposta harmônica cauda → cauda; amortecimento assumido")
        save_figure(fig, path)
    gallery.add("03_resposta_harmonica", "Onde a excitação pode amplificar a flexão?", "Resposta a força senoidal de referência; exclui movimento rígido. Picos dependem de amortecimento, posição e modos retidos; não são evidência de ressonância em voo.", compliance_plot)
    if response:
        for name, array in zip(("r1_n", "r2_n", "m1_nm", "m2_nm"), response["source_arrays"]):
            gallery.table(f"fonte_{name}.csv", pd.DataFrame(array, columns=["time_s", name]))
        gallery.table("cargas_interpoladas_costa.csv", response["native"])
        gallery.table("resposta_condicional.csv", response["frame"])
    def response_plot(path):
        """Mostre flexão em cinco estações, em milímetros e sem exagero gráfico."""
        fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
        for axis, plane in zip(axes, ("x", "y")):
            for j, station in enumerate(response["stations_m"]):
                axis.plot(response["frame"]["time_s"], response["frame"][f"station_{j}_{plane}_mm"], lw=.9, label=f"s={station:.3f} m")
            axis.set(ylabel=f"Flexão {plane} (mm)"); axis.legend(ncol=3, fontsize=8)
        axes[0].set_title("Resposta CONDICIONAL às cargas aerodinâmicas resolvidas na costa")
        axes[-1].set_xlabel("Tempo desde início do voo (s)")
        fig.tight_layout(); save_figure(fig, path)
    gallery.add("04_resposta_costa", "Amplitude condicional de flexão", "Não representa vibração total: estado elástico inicial assumido, sem excitação de motor/turbulência não resolvida. A grade fina não aumenta a informação das cargas.", response_plot,
                reason=None if response else "Não há janela entre fim da queima, saída da rampa e apogeu/recuperação")
    def loads_plot(path):
        """Exiba as amostras originais, sem sugerir resolução criada por interpolação."""
        fig, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
        for key in ("r1_n", "r2_n"):
            axes[0].plot(response["native"]["time_s"], response["native"][key], ".-", ms=2, lw=.7, label=key)
        for key in ("m1_nm", "m2_nm"):
            axes[1].plot(response["native"]["time_s"], response["native"][key], ".-", ms=2, lw=.7, label=key)
        axes[0].set(ylabel="Força aerodinâmica (N)", title="Resultantes do RocketPy; grade união + extremos interpolados")
        axes[1].set(xlabel="Tempo desde início do voo (s)", ylabel="Momento no CDM seco (N m)")
        for axis in axes: axis.legend()
        fig.tight_layout(); save_figure(fig, path)
    gallery.add("05_cargas", "Excitação aerodinâmica utilizada", "R1/R2 e M1/M2 são resultantes do corpo rígido. Hipótese espacial: força no CP mais binário residual no CDM; preserva resultantes, mas não identifica a distribuição real de pressão.", loads_plot,
                reason=None if response else "Costa indisponível")
    animate_modes(model, definition, config.vehicle, directory/"modos.gif", status=status)
    gallery.animations.append({"file": "modos.gif", "title": "Animação didática dos modos", "caption": "Amplitude arbitrária ±6% do comprimento; todos os modos na mesma fase visual. Frequências físicas indicadas nos títulos; a velocidade de exibição não é o tempo de voo."})
    rigid = np.zeros(len(model.mass_matrix)); rigid[::2] = 1.
    rotation = np.zeros_like(rigid); rotation[::2] = model.nodes_m; rotation[1::2] = 1.
    model_cg = float(rigid @ model.mass_matrix @ rotation / (rigid @ model.mass_matrix @ rigid))
    metadata = {"schema_version": 1, "model_version": "equivalent_beam_1.0", "input_data_status": status,
        "validation_status": "NOT_FLIGHT_VALIDATED", "input_sha256": sha256(source), "rocketpy_version": importlib.metadata.version("rocketpy"),
        "mass_kg": dry_mass, "model_cg_station_m": model_cg,
        "rocketpy_cg_station_m": float(rocket_station(flight.rocket.center_of_mass(burnout), config.vehicle, definition["length"])),
        "natural_frequencies_hz": model.frequencies_hz.tolist(), "mesh_relative_difference": convergence.tolist(),
        "rigid_eigenvalues_rad2_s2": model.rigid_eigenvalues.tolist(), "assumptions": notes,
        "response_status": "CONDITIONAL_RESOLVED_AERODYNAMIC_LOADS" if response else "NOT_AVAILABLE",
        "quality_flags": ["NOT_FLIGHT_VALIDATED"] + (["HIGH_FREQUENCY_FORCING_UNRESOLVED"] if response and response["conservative_cadence_hz"] < model.frequencies_hz[0] else []),
        "definition": definition, "response": None if response is None else {k: v for k, v in response.items() if k not in {"frame", "native", "source_arrays"}},
        "max_absolute_conditional_displacement_mm": None if response is None else float(abs(response["frame"].drop(columns="time_s")).to_numpy().max())}
    write_json_atomic(metadata, directory/"metadata.json")
    gallery.tables.append("metadata.json")
    gallery.finish()
    return directory
