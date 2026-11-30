# Simulação compartilhada

- `execute.py`: verifica e congela entradas de um voo determinístico.
- `orchestrator.py`: constrói o modelo e integra o cenário com RocketPy.
- `scenarios.py`: define os modos de recuperação/falha para ambos os tipos de análise.
- `controller.py`: coordena uma campanha Monte Carlo e a comparação pareada.
- `monte_carlo.py`: executa os casos estocásticos e registra falhas.
- `uq_*`, `uncertainty.py`: população, sementes, estatística e artefatos.
- `monte_carlo_patch.py`: adaptações à versão RocketPy fixada no ambiente.
- `monte_carlo_storage.py`: retenção limitada de trajetórias para figuras.

As entradas vêm de `Projetos/<foguete>/`. As saídas ficam em
`Projetos/<foguete>/Resultados/`. A definição física dos cenários é única.
