"""Flexão linear de viga Euler–Bernoulli livre–livre em um plano.

O modelo descreve deformação relativa ao movimento de corpo rígido. Não altera
o integrador de voo. EI, massa distribuída e amortecimento são entradas físicas
independentes das propriedades de corpo rígido de um RocketPy Rocket.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.linalg import eigh
from scipy.signal import lsim


@dataclass(frozen=True)
class BeamModes:
    """Matrizes SI e autovetores normalizados por Phi.T @ M @ Phi = I.

    Cada nó tem deslocamento transversal em metros e rotação em radianos.
    Os dois modos rígidos do plano foram excluídos de frequencies_hz e shapes.
    """

    nodes_m: np.ndarray
    mass_matrix: np.ndarray
    stiffness_matrix: np.ndarray
    frequencies_hz: np.ndarray
    shapes: np.ndarray
    rigid_eigenvalues: np.ndarray


def tube_second_moment(diameter_m: float, thickness_m: float) -> float:
    """Calcule I = pi (Do^4 − Di^4) / 64, em m^4, para tubo circular.

    Exige diâmetro e espessura positivos, sem seção interna negativa. I é o
    segundo momento de área; não é o momento de inércia de massa do RocketPy.
    """
    if not np.isfinite([diameter_m, thickness_m]).all() or not 0 < 2 * thickness_m <= diameter_m:
        raise ValueError("Tubo exige 0 < 2*espessura <= diâmetro, em metros")
    return float(np.pi / 64 * (diameter_m**4 - (diameter_m - 2 * thickness_m)**4))


def free_free_modes(nodes_m, ei_nm2, mass_per_length_kgm, *, point_masses=(), modes=3) -> BeamModes:
    """Monte elementos Hermite cúbicos e resolva K phi = omega² M phi.

    EI e massa linear podem ser escalares ou vetores por elemento. Massas
    pontuais são pares (posição_m, massa_kg), coincidentes com nós da malha.
    Extremidades ficam livres: não se engasta a cauda de um foguete em voo.
    A matriz de massa consistente mantém translação e rotação rígidas.
    """
    nodes = np.asarray(nodes_m, dtype=float)
    if nodes.ndim != 1 or len(nodes) < 3 or not np.isfinite(nodes).all() or np.any(np.diff(nodes) <= 0):
        raise ValueError("Nós devem ser finitos e estritamente crescentes")
    elements = len(nodes) - 1
    ei = np.broadcast_to(np.asarray(ei_nm2, dtype=float), (elements,))
    mu = np.broadcast_to(np.asarray(mass_per_length_kgm, dtype=float), (elements,))
    if not np.isfinite(ei).all() or not np.isfinite(mu).all() or (ei <= 0).any() or (mu <= 0).any():
        raise ValueError("EI e massa linear devem ser finitos e positivos")
    if not isinstance(modes, int) or not 1 <= modes <= 2 * elements:
        raise ValueError("Número de modos incompatível com a malha")
    count = 2 * len(nodes)
    mass, stiffness = np.zeros((count, count)), np.zeros((count, count))
    for element, length in enumerate(np.diff(nodes)):
        l2 = length**2
        local_k = ei[element] / length**3 * np.array([
            [12, 6*length, -12, 6*length], [6*length, 4*l2, -6*length, 2*l2],
            [-12, -6*length, 12, -6*length], [6*length, 2*l2, -6*length, 4*l2]])
        local_m = mu[element] * length / 420 * np.array([
            [156, 22*length, 54, -13*length], [22*length, 4*l2, 13*length, -3*l2],
            [54, 13*length, 156, -22*length], [-13*length, -3*l2, -22*length, 4*l2]])
        dofs = np.arange(2*element, 2*element+4)
        stiffness[np.ix_(dofs, dofs)] += local_k
        mass[np.ix_(dofs, dofs)] += local_m
    for station, value in point_masses:
        if not np.isfinite([station, value]).all() or value < 0:
            raise ValueError("Massa pontual e posição devem ser finitas; massa >= 0")
        index = int(np.argmin(np.abs(nodes-station)))
        if not np.isclose(nodes[index], station, rtol=0, atol=1e-9):
            raise ValueError("Inclua a posição de cada massa pontual nos nós")
        mass[2*index, 2*index] += value
    values, vectors = eigh(stiffness, mass, subset_by_index=[0, modes+1])
    if values[2] <= 0 or np.max(np.abs(values[:2])) > values[2] * 1e-5:
        raise ValueError("O sistema livre–livre não apresentou dois modos rígidos e modos elásticos positivos")
    shapes = vectors[:, 2:]
    for column in range(modes):
        peak = int(np.argmax(np.abs(shapes[::2, column])))
        if shapes[2*peak, column] < 0:
            shapes[:, column] *= -1
    return BeamModes(nodes, mass, stiffness, np.sqrt(values[2:])/(2*np.pi), shapes, values[:2])


def interpolation_matrix(model: BeamModes, stations_m, *, slope=False) -> np.ndarray:
    """Interpule deslocamento ou inclinação nas posições solicitadas.

    Usa as mesmas funções Hermite do elemento; proíbe extrapolação para fora
    da viga. O retorno multiplica o vetor completo de graus de liberdade.
    """
    stations = np.atleast_1d(np.asarray(stations_m, dtype=float))
    nodes = model.nodes_m
    if stations.ndim != 1 or not np.isfinite(stations).all() or (stations < nodes[0]).any() or (stations > nodes[-1]).any():
        raise ValueError("Posições devem pertencer à extensão da viga")
    result = np.zeros((len(stations), len(model.mass_matrix)))
    for row, station in enumerate(stations):
        index = min(int(np.searchsorted(nodes, station, side="right"))-1, len(nodes)-2)
        length = nodes[index+1] - nodes[index]
        r = (station - nodes[index]) / length
        shape = ([(6*r*r-6*r)/length, 1-4*r+3*r*r, (6*r-6*r*r)/length, -2*r+3*r*r]
                 if slope else [1-3*r*r+2*r**3, length*(r-2*r*r+r**3), 3*r*r-2*r**3, length*(-r*r+r**3)])
        result[row, 2*index:2*index+4] = shape
    return result


def point_load(model: BeamModes, station_m: float, force_n=0., moment_nm=0.) -> np.ndarray:
    """Converta força transversal e binário de flexão em forças nodais.

    A rotação conjugada ao binário é dw/ds, com s crescendo do nariz à cauda.
    A conversão de sinais do referencial de voo pertence ao adaptador.
    """
    if not np.isfinite([force_n, moment_nm]).all():
        raise ValueError("Força e momento devem ser finitos")
    return (interpolation_matrix(model, [station_m])[0] * force_n
            + interpolation_matrix(model, [station_m], slope=True)[0] * moment_nm)


def damping_ratios(value, modes: int) -> np.ndarray:
    """Valide razões de amortecimento subcrítico, escalares ou por modo."""
    ratios = np.broadcast_to(np.asarray(value, dtype=float), (modes,)).copy()
    if not np.isfinite(ratios).all() or (ratios <= 0).any() or (ratios >= 1).any():
        raise ValueError("O protótipo exige 0 < razão de amortecimento < 1")
    return ratios


def elastic_compliance(model: BeamModes, frequencies_hz, load_station_m, observation_station_m, damping) -> np.ndarray:
    """Retorne deslocamento relativo/força em m/N para carga harmônica pontual.

    A resposta é truncada aos modos retidos. Os movimentos rígidos foram
    projetados fora: não representa deslocamento absoluto de um corpo livre.
    Frequências naturais não são automaticamente os picos de toda FRF.
    """
    frequencies = np.atleast_1d(np.asarray(frequencies_hz, dtype=float))
    if not np.isfinite(frequencies).all() or (frequencies < 0).any():
        raise ValueError("Frequências devem ser finitas e não negativas")
    omega = 2 * np.pi * model.frequencies_hz
    excitation = 2 * np.pi * frequencies[:, None]
    zeta = damping_ratios(damping, len(omega))
    at_load = interpolation_matrix(model, [load_station_m]) @ model.shapes
    at_sensor = interpolation_matrix(model, [observation_station_m]) @ model.shapes
    denominator = omega**2 - excitation**2 + 2j*zeta*omega*excitation
    return np.sum(at_load * at_sensor / denominator, axis=1)


def forced_modal_response(model: BeamModes, times_s, modal_forces, damping, *, initial_equilibrium=True) -> np.ndarray:
    """Integre q'' + 2*zeta*omega*q' + omega²*q = Phi.T*F por modo.

    lsim integra exatamente a entrada linear por partes na grade uniforme.
    M, K e a base modal ficam congelados durante a janela. A opção de equilíbrio
    inicial evita aplicar artificialmente um degrau de carga no início da costa;
    ela é uma hipótese e não reconstrói a vibração durante a queima.
    """
    times = np.asarray(times_s, dtype=float)
    forces = np.asarray(modal_forces, dtype=float)
    modes = len(model.frequencies_hz)
    if times.ndim != 1 or len(times) < 2 or forces.shape != (len(times), modes):
        raise ValueError("Tempo e forças modais têm dimensões incompatíveis")
    steps = np.diff(times)
    if not np.isfinite(times).all() or not np.isfinite(forces).all() or (steps <= 0).any() or not np.allclose(steps, steps[0], rtol=1e-7, atol=1e-12):
        raise ValueError("Resposta exige tempo uniforme crescente e valores finitos")
    zeta = damping_ratios(damping, modes)
    result = np.empty_like(forces)
    for mode, frequency in enumerate(model.frequencies_hz):
        omega = 2*np.pi*frequency
        system = (np.array([[0., 1.], [-omega**2, -2*zeta[mode]*omega]]),
                  np.array([[0.], [1.]]), np.eye(2), np.zeros((2, 1)))
        initial = [forces[0, mode]/omega**2 if initial_equilibrium else 0., 0.]
        _, response, _ = lsim(system, U=forces[:, mode], T=times-times[0], X0=initial, interp=True)
        result[:, mode] = response[:, 0]
    return result
