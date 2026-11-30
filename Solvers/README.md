# Código compartilhado

A execução começa em `../Projetos/simular.py`, que chama `antares_fd/cli.py`.
O código físico é compartilhado entre todos os projetos.

| Pasta | Responsabilidade |
| --- | --- |
| `antares_fd/config/` | Ler YAML, verificar entradas, calcular massas e ler OpenRocket |
| `antares_fd/builders/` | Construir veículo, motor, recuperação e atmosfera RocketPy |
| `antares_fd/simulation/` | Integrar cenários determinísticos e campanhas Monte Carlo |
| `antares_fd/analysis/` | Extrair métricas, distribuições, sensibilidade e verificações |
| `antares_fd/reporting/` | Gerar relatórios e figuras a partir dos resultados |
| `antares_fd/reconstruction/` | Ler telemetria, reconstruir observações e comparar referências |
| `antares_fd/environment/` | Representar e arquivar os perfis atmosféricos usados |
| `Modelos/` | Métodos atmosféricos independentes, IGRA e benchmark; MAGI fica em `MAGI_Method/` |
| `Testes/` | Casos analíticos, regressão física e integração offline |
| `Documentacao/` | Guia de operação e referências técnicas |

Fluxo determinístico: `config → builders → simulation → analysis → reporting`.
Monte Carlo repete o mesmo modelo físico com a população de entradas sorteadas.
A reconstrução preserva o dado bruto e produz observações e comparações separadas.

Para verificar uma alteração, use o Python do ambiente instalado:

```bash
.venv/bin/python -m pytest
```

Parâmetros de foguetes ficam nos YAMLs de `Projetos/`, em SI. Funções documentam
unidades e mecanismos relevantes. Mudanças físicas exigem conferir os casos
analíticos e o modelo congelado em `Testes/fixtures/reference_project/`.

Consulte [o guia atmosférico](Modelos/README.md) e [os estados de implementação](Modelos/STATUS.md).
