# Verificação científica e rotina offline

Esta suíte verifica equações, contratos, repetibilidade e regressões nos casos
explicitamente declarados. Um resultado verde **não estabelece validação
experimental do foguete**, nem prova o comportamento para toda entrada possível.
Não altera a física, curvas aerodinâmicas ou parâmetros dos modelos.

## Executar

Na raiz do repositório, com o ambiente instalado conforme `requirements.lock`:

```bash
.venv/bin/python Solvers/Testes/verificar.py --perfil rapido
.venv/bin/python Solvers/Testes/verificar.py --perfil cientifico
.venv/bin/python Solvers/Testes/verificar.py --perfil completo
```

| Perfil | Escopo |
| --- | --- |
| `rapido` | Casos analíticos, teste da rotina e regressões reutilizadas de massa, unidades, atmosfera e cenários |
| `cientifico` | Perfil rápido e equivalência de trajetórias reais em processos serial/paralelos, ordem invertida e complemento de prefixo |
| `completo` | Coleção pytest existente, testes MAGI e novos casos científicos; inclui os testes reais de campanha/retomada já presentes |
| `atmosferas` | Todos os `Modelos/*/tests/check_*.py`, executados isoladamente: contratos analíticos e fixtures nativos NOAA/NASA |

O perfil `atmosferas` usa o ambiente científico independente com as dependências
de `Solvers/Modelos/GFS_METHOD/requirements.lock`. Ele não precisa de RocketPy,
pytest nem MAGI. Execute `verificar.py` com o Python desse ambiente; os processos
filhos usam o mesmo intérprete. O perfil completo do núcleo **não substitui**
esse perfil especializado. No CI ambos são executados em jobs separados.

Os perfis não fazem downloads. A guarda bloqueia os acessos remotos usuais por
DNS/sockets Python, mantendo loopback e IPC para workers. `sitecustomize.py`
propaga a guarda aos intérpretes filhos quando `ANTARES_TEST_OFFLINE=1`.
Ela não é um firewall do sistema operacional: executáveis externos e bibliotecas
com rede própria em C não são isolados por essa técnica. Os casos selecionados
usam arquivos locais e não executam aquisições remotas nem WRF/CFD.

Cada processo tem limite de 600 segundos, configurável por `--timeout`.
No Linux, timeout/interrupção encerra também o grupo de processos daquele passo.
Falhas, ausência de evidência científica obrigatória e alteração das entradas
durante a execução resultam em código de saída não zero. Falta de dependência
não é convertida silenciosamente em aprovação. No perfil atmosférico, coleção
vazia, testes pulados e falhas esperadas também impedem aprovação; cada script
registra a quantidade realmente executada em `step_*.json`. Evidências anteriores não são
sobrescritas; `--output` deve identificar uma pasta nova.

O `pytest` usual continua disponível. Para uma execução manual com evidência:

```bash
.venv/bin/python -m pytest --offline-verification \
  --require-science-catalog --science-profile=completo \
  --science-report=/tmp/antares-ciencia/scientific.json
```

Os perfis rápido/científico incluem testes de seleção e lotes paralelos: limite
de CPUs, processos isolados, falhas por método/projeto e preservação das entradas.
O perfil científico também executa a CLI ISA real e importa o perfil no RocketPy.
Workers falsos dos testes de orquestração não contam como validação de voo ou de
provedores remotos; essa distinção está explicitada nos respectivos arquivos.

A paridade CLI/GUI e o controle dos processos são testados em
`unit/test_desktop_commands.py`, incluído na rotina offline, sem depender de
Tkinter/display. Para os testes da janela real, execute em uma sessão desktop:

```bash
ANTARES_TEST_GUI=1 .venv/bin/python -m pytest -q Solvers/Testes/integration/test_desktop_gui.py
```

Esses testes constroem os 13 formulários, copiam comandos, executam verificações
reais pela CLI, preservam o preenchimento e verificam fila/erros/logs. Sem a
variável são explicitamente pulados na coleção completa, permitindo HPC sem Tk.
Com `ANTARES_TEST_GUI=1`, Tk ou display ausente resulta em falha, sem aprovação
simulada. As regras físicas continuam cobertas pela suíte científica comum.

A rotina `verificar.py` acrescenta proveniência, verificação dos hashes e os
relatórios HTML/JSON. Em ambientes que proíbem sockets/processos locais, os
testes de multiprocessing podem falhar por restrição do ambiente. Não se deve
remover esses testes ou apresentá-los como aprovados sem executá-los.

## Referências e critérios

`catalogo.json` é o registro dos TEST-IDs, hipóteses, referências e tolerâncias.
Cada teste científico usa uma marca `scientific("TEST-ID")` e o fixture
`verify`. A comparação usa `|calculado-referência| <= atol + rtol*|referência|`,
rejeitando NaN, infinitos, vetores vazios e formas incompatíveis.
As unidades constam de cada comparação. As tolerâncias são numéricas para
estes ensaios; não representam incertezas das medições do foguete.

Para incorporar outro código de simulação, criar um adaptador de teste usando
sua API pública ou suas saídas, declarar hipóteses/unidades/domínio, registrar
um TEST-ID e comparar contra referência independente. O fixture `verify` recebe
vetores numéricos, não exige um tipo RocketPy. Cada solver precisa de casos
apropriados à sua física; não existe aprovação universal por um único teste.

| TEST-ID | Referência e domínio | Teste executável |
| --- | --- | --- |
| PHY-MOV-001 | Movimento uniforme sem forças; equivalência de orientação q/-q | `unit/test_scientific_physics.py::test_uniform_motion_and_quaternion_sign` |
| PHY-BAL-001 | Balística com g constante; energia mecânica conservada | `unit/test_scientific_physics.py::test_ballistic_solution_and_energy` |
| PHY-DRG-001 | Queda com Cd/rho/m constantes; solução hiperbólica | `unit/test_scientific_physics.py::test_quadratic_drag_exact_solution` |
| NUM-CONV-001 | RK45, três passos máximos, erro confrontado com solução exata | `unit/test_scientific_physics.py::test_step_refinement_against_exact_solution` |
| PHY-MASS-001 | Soma das massas, CG e eixos paralelos; translação e escala | `unit/test_scientific_physics.py::test_mass_translation_and_scaling` |
| PHY-MOT-001 | Impulso triangular, massa geométrica e integral do fluxo consumido | `unit/test_scientific_physics.py::test_triangular_impulse_and_mass_budget` |
| ATM-ISA-001 | Fronteiras COESA e equilíbrio hidrostático da referência | `unit/test_scientific_contracts.py::test_isa_boundaries_and_hydrostatic_balance` |
| ATM-INT-001 | Interpolação log(p), sem extrapolação vertical | `unit/test_scientific_contracts.py::test_log_pressure_interpolation` |
| STAT-BIN-001 | Limites binomiais exatos, sucesso nulo/total | `unit/test_scientific_contracts.py::test_exact_binomial_edges` |
| STAT-RNG-001 | Sementes, prefixo de amostragem e sigma nulo | `unit/test_scientific_contracts.py::test_sampling_prefix_and_zero_uncertainty` |
| TEST-SENS-001 | Perturbações em referências/resultados balísticos devem reprovar | `unit/test_scientific_contracts.py::test_fault_injection_detects_bad_results` |
| NUM-REP-001 | Mesmos estados SI por caso, serial/paralelo e complemento de prefixo | `integration/test_scientific_reproducibility.py::test_serial_parallel_and_resumed_cases_agree` |

Os casos de trajetória usam o RocketPy real, sem motor nem superfícies de
sustentação, em um ambiente artificial de teste. `casos.py` fixa g e densidade,
desativa rotação terrestre e explicita condições iniciais. Na queda com arrasto,
o nariz aponta no sentido da queda: não se pressupõe validade da aerodinâmica
axial no escoamento reverso. Esses controles pertencem somente aos testes.

A verificação de refinamento usa o erro real contra a solução analítica, não
apenas concordância entre duas execuções. A injeção de falhas altera cópias de
valores de referência/resultados; esta versão não executa mutação automática
do código-fonte produtivo. O ensaio de paralelismo compara trajetórias por
caso; o fluxo completo de Monte Carlo/retomada permanece coberto também pelas
integrações existentes, sem afirmar validação estatística de todo parâmetro.

Referências:

- Mecânica: equações de Newton para os sistemas fechados de massa constante
  especificados; integral de empuxo e balanço de massa do motor são testes distintos.
- [COESA / US Standard Atmosphere 1976](https://ntrs.nasa.gov/citations/19770009539).
- Estatística: limites Clopper–Pearson nos extremos têm expressão analítica
  independente da implementação de `beta.ppf` usada pelo código testado.
- [NASA-STD-7009B](https://standards.nasa.gov/standard/NASA/NASA-STD-7009)
  orienta a distinção entre verificação, validação e credibilidade; não se afirma
  certificação NASA ou conformidade integral com a norma.

## Inventário reaproveitado

| Conjunto existente | O que protege | Limite da evidência |
| --- | --- | --- |
| `unit/test_components_platform.py` | Geometria, massa, tensores e importação OpenRocket | Não mede a montagem real |
| `unit/test_design_import.py` | Unidades/posições ORK e CDX1, dados preservados, curvas e pendências | Leitura de arquivos reais não prova equivalência entre solvers |
| `integration/test_design_import_flight.py` | Conversão dos dois formatos, construção RocketPy e voo de referência offline | Geometria e complemento são casos de teste, não validação de foguete real |
| `unit/test_numerical_audit_fixes.py` | AGL/MSL, sinais, IDs, unidades e problemas de relatórios | Regressões de defeitos conhecidos |
| `unit/test_external_atmospheric_profile.py` | Integridade, identidade, validade e snapshots | Não demonstra acurácia meteorológica |
| `unit/test_scenarios_and_pairing.py` | Cenários explícitos e comparação por população comum | Não estima frequência real de falhas de hardware |
| `integration/test_platform_execution.py` | Voo real integrado, artefatos, congelamento e retomada | Voo de referência é regressão numérica |
| `integration/test_monte_carlo_failure.py` | Campanhas, workers, falhas e exportação | Depende de IPC local; há fronteiras reais e simuladas nos testes |
| `unit/test_observed_reconstruction*.py`, `test_validation*.py` | Metadados, linhagem, alinhamento e rejeição de inferências sem evidência | Não elimina lacunas dos sensores do Neblina |
| `Modelos/*/tests/check_*.py` | Equações, contratos e parsing de fixtures locais autênticos | Não testa aquisição ao vivo ou todos os provedores |

Não se mantém uma lista duplicada de todas as funções de teste. O catálogo
indexa as garantias científicas; o código dos testes define as asserções reais.
Não foram removidos testes existentes nem alterados os valores do voo de
referência em `fixtures/reference_project/expected.json`.

## Evidências e rotina automática

Saídas padrão: `Solvers/Testes/Resultados/<execução>/`, fora do Git:

- `report.html`: resultados legíveis, referências e figuras de resíduos.
- `report.json`: intérprete, versões, escopo, estados, tempos, comandos e hashes.
- `scientific.json`: resultados por TEST-ID/variante, erros, unidades e tolerâncias.
- `junit.xml`: evidência consumível por CI, quando o perfil usa pytest.
- `series/*.csv` e `series/*.png`: comparações numéricas e limites; arquivos locais.
- `step_*.log`: saídas completas, inclusive warnings e tracebacks.

Hashes cobrem os arquivos de código, configurações e fixtures selecionados
pelo manifesto, incluindo os locks. Dados em `Dados/`, ambientes e caches são
excluídos; o manifesto não é uma cópia completa de todo dado experimental.
Comparação de estados científicos não exige igualdade binária de HTML,
timestamps ou imagens. Uma referência nunca é recalibrada automaticamente.

O GitHub Actions executa Ruff e o perfil completo em Python 3.12/3.14, mais o
perfil atmosférico em ambiente separado. Executa em push, pull request, início
manual e semanalmente (segunda-feira, 03:00 UTC). Preserva os relatórios mesmo
quando um job falha. A execução local não comprova execução no serviço remoto;
ela ocorrerá após publicação autorizada do repositório.

## Lacunas explícitas desta primeira versão

O catálogo registra VAL-FLIGHT-001 como bloqueado por metadados, VAL-PITOT-001
e VAL-VENT-001 como dependentes de dados. Isso não é convertido em `skip` verde
nem em alegação de validação experimental. Uma execução pode aprovar os testes
de software e continuar com validação experimental pendente.

Ampliar depois, com requisitos e referências próprios: sensores Pitot,
ventilação de base, dinâmica rotacional sob torque, leis de propulsão mais
gerais, cobertura de Monte Carlo entre múltiplas sementes e aquisição real de
provedores. Não são funcionalidades físicas acrescentadas por esta suíte.
