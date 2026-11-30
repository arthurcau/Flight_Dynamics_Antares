# Como usar

Todos os comandos partem da raiz do repositório. A partir de uma instalação
existente, o fluxo é **configurar → verificar → simular → ler os resultados**.

## 1. Preparar o ambiente

Use Python 3.12 ou 3.14 e instale as versões fixadas em `requirements.lock`.
A primeira instalação precisa de internet. O lock inclui as ferramentas de teste.

Linux/macOS:

```bash
bash setup.sh
.venv/bin/python Projetos/simular.py --help
```

Windows, no PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock
.\.venv\Scripts\python.exe Projetos\simular.py --help
```

Nos exemplos seguintes, substitua `.venv/bin/python` pelo executável do Windows
quando necessário. Não é preciso instalar uma interface nem compilar frontend.
`setup.py` permite instalar o pacote em modo editável para desenvolvimento;
o uso por `Projetos/simular.py` funciona diretamente no checkout.

## 2. Escolher ou criar um foguete

Cada pasta em `Projetos/` é um foguete. Copie `Projetos/Modelo/` para um novo
nome, como `Projetos/meu_foguete/`. Não copie resultados ou dados de outro voo.
Preencha os valores desconhecidos a partir de medições ou fontes identificadas.
Mantenha `null` quando um valor ainda não for conhecido.

| Arquivo ou pasta | O que editar |
| --- | --- |
| `config/vehicle.yaml` | Geometria, massa, CG, inércias, nariz, aletas, montagem e arrasto |
| `config/motor.yaml` | Curva de empuxo e propriedades do motor/propelente |
| `config/recovery.yaml` | Paraquedas, CdS, condições de acionamento e atrasos |
| `config/launch.yaml` | Local, elevação, data, hora, fuso e orientação da rampa |
| `config/environment.yaml` | Seleção e parâmetros da atmosfera MAGI |
| `config/monte_carlo.yaml` | Quantidade, semente, paralelismo e cenários da campanha |
| `config/uncertainties.yaml` | Fontes, distribuições, limites e correlações das incertezas |
| `config/components.yaml` | Inventário opcional de massas, posições e tensores locais |
| `config/requirements.yaml` | Limites de desempenho utilizados nas verificações |
| `aero/` | Curvas de arrasto referenciadas pelo veículo |
| `motors/` | Arquivos de empuxo referenciados pelo motor |

Use SI: metros, quilogramas, segundos e kg·m². A posição longitudinal começa
no bico e cresce até a cauda. A posição de um componente é a do seu CG.
I11/I22 são transversais e I33 é longitudinal. Motor e propelente são tratados
pelo modelo do motor; não conte suas massas novamente no inventário do veículo.

Antes de executar:

```bash
.venv/bin/python Projetos/simular.py check meu_foguete
```

A verificação é local: confere arquivos, dados obrigatórios e construção de
motor/veículo sem buscar meteorologia. Avisos indicam hipóteses ou fontes ainda
não documentadas. O sucesso dessa verificação não é autorização de lançamento.

Para estudar outra configuração, crie outra pasta a partir do modelo e copie
somente `config/`, `aero/` e `motors/` da referência desejada. Registre o que
mudou no README do novo projeto. Git guarda o histórico compartilhado.

## 3. Atmosfera MAGI

MAGI é selecionado por `environment.type: MAGI`. Confira latitude, longitude,
elevação, data, hora e fuso de lançamento, além do horário solicitado em
`environment.yaml`. Todos devem representar a condição física estudada.
O cache padrão fica junto do MAGI em `Solvers/Modelos/MAGI_Method/dados_cache/`.

Se os dados meteorológicos não estiverem disponíveis, a execução deve informar
a falha. `standard_atmosphere` é uma escolha explícita para estudos de referência
e testes offline. Não interprete atmosfera padrão como reconstrução do tempo
real de um lançamento. A execução arquiva os perfis que efetivamente utilizou.

## 4. Voo determinístico e modos de falha

```bash
.venv/bin/python Projetos/simular.py run neblina_1
.venv/bin/python Projetos/simular.py run neblina_1 --scenario main_at_apogee
.venv/bin/python Projetos/simular.py run neblina_1 --scenario ballistic
```

Cenários implementados:

| ID | Comportamento |
| --- | --- |
| `nominal` | Recuperação definida no projeto |
| `main_at_apogee` | Principal no apogeu, sem drogue |
| `only_reefing` | Recuperação em duas etapas conforme a fração CdS declarada |
| `ballistic` | Recuperação desativada |
| `drogue_only` | Somente drogue |

As alterações são feitas em uma cópia da configuração. Cenários ainda não
representados pelo código precisam de um modelo físico e testes próprios;
apenas dar um nome à falha não implementa seu comportamento.
Use `--no-report` para omitir o PDF e preservar as tabelas de resultados.
Ctrl+C interrompe o processamento e deixa seu estado registrado.

## 5. Monte Carlo

```bash
.venv/bin/python Projetos/simular.py mc neblina_1 --samples 100 --workers 1 --profile debug
.venv/bin/python Projetos/simular.py mc neblina_1 --samples 1000 --workers 4 --all-scenarios
```

`--all-scenarios` executa os cenários declarados no projeto com população comum,
permitindo comparação pareada. `--scenario ballistic` escolhe apenas esse caso.
Defina incertezas e semente antes de aumentar a amostra. Sem dispersões
justificadas, repetir o mesmo voo não representa incerteza física.

O número de workers deve caber na memória e na CPU disponíveis. Casos que
falham permanecem registrados. Consulte amostras, falhas e convergência antes
de interpretar percentis ou probabilidades. Uma amostra pequena serve para
verificar o fluxo, não para justificar estimativas de cauda.

Para continuar uma campanha, mantendo seus dados e limites:

```bash
.venv/bin/python Projetos/simular.py mc neblina_1 --resume ID_DA_CAMPANHA
```

A campanha verifica as entradas congeladas antes de acrescentar resultados.
Não edite os artefatos de uma campanha para forçar uma retomada.

## 6. Ler resultados

Cada execução fica em `Projetos/<foguete>/Resultados/<id>/`. O terminal mostra
esse caminho. Abra o PDF para a visão de engenharia e as tabelas para análise.

| Artefato | Conteúdo |
| --- | --- |
| `inputs/` ou `config_snapshot/` | Cópia das entradas usadas |
| `run.json` ou `manifest.json` | Estado, identificação, versões e/ou hashes |
| `master_metrics.json` | Métricas determinísticas, unidades conforme o modelo |
| `timeseries.csv` / `timeseries.parquet` | Séries determinísticas para planilha/análise |
| `relatorio.pdf` | Relatório determinístico, quando solicitado |
| `trajectory.kml` | Trajetória geográfica |
| `atmosphere_input.*` / `atmospheres/` | Atmosfera utilizada |
| `scenarios/<cenario>/outputs.parquet` | Casos válidos Monte Carlo |
| `statistics.parquet`, `ecdf.parquet`, `sensitivity.parquet` | Estatística, distribuições e sensibilidade |
| `failures.parquet`, `convergence.parquet`, `plots/` | Falhas, convergência e figuras |

Os artefatos Monte Carlo ficam dentro de cada cenário. Não confunda apogeu AGL
(acima do solo) com ASL (nível do mar), velocidade de impacto com seu sinal,
nem uma referência simulada com medição. Preserve a pasta inteira ao compartilhar.
Resultados antigos foram movidos sem reescrever seus arquivos de evidência.

As novas execuções geram automaticamente `plots/index.html`, com figuras
2D/3D em PNG, SVG e PDF e legendas para relatórios. No Monte Carlo, há uma
galeria por cenário e uma comparação na raiz da campanha. O comando
`postprocess` redesenha resultados em uma pasta nova sem repetir a simulação.
Veja o [guia de pós-processamento](POS_PROCESSAMENTO.md).

## 7. Reconstruir um voo observado

Guarde os originais em `Projetos/<foguete>/Dados/`. Declare origem, caminhos,
unidades, referenciais, sensores e segmentos no arquivo
`telemetry/metadata/dataset.yaml`. A configuração física e o horário devem
corresponder ao foguete que realmente voou.

```bash
.venv/bin/python Projetos/simular.py telemetry audit neblina_1
.venv/bin/python Projetos/simular.py telemetry process neblina_1 --audit CAMINHO_DA_AUDITORIA
```

A primeira etapa verifica o bruto e sua qualidade. A segunda produz séries e
eventos observados, mantendo separados segmentos de relógio. Nenhuma delas
ajusta automaticamente parâmetros para fazer uma simulação coincidir com o voo.

As variantes físicas e suas evidências são declaradas em
`reconstruction/model_variants.yaml`. Para simular uma referência declarada:

```bash
.venv/bin/python Projetos/simular.py reference neblina_1 --variant NEBLINA1_CURRENT_MODEL_REFERENCE --output Projetos/neblina_1/Resultados/referencia
.venv/bin/python Projetos/simular.py replay Projetos/neblina_1/Resultados/referencia --output Projetos/neblina_1/Resultados/repeticao
```

A repetição usa entradas e atmosfera arquivadas, sem nova busca meteorológica.
Comparar a referência com observações exige alinhamento temporal por evento,
unidades e referenciais compatíveis e incertezas conhecidas. O modelo atual
não vira uma configuração de voo comprovada apenas porque é executável.

## 8. OpenRocket e testes

```bash
.venv/bin/python Projetos/simular.py import-ork original.ork --output inventario_para_revisao.yaml
.venv/bin/python -m pytest
```

A leitura OpenRocket gera um inventário para conferência e não altera o foguete.
Ela informa ausências e componentes não representados; não garante equivalência
entre simuladores nem deduz uma nova curva de empuxo pela geometria do motor.
O Neblina 2 aguarda esses dados e as propriedades reais de seus componentes.

Testes offline usam uma atmosfera padrão explícita e um modelo congelado,
sem consultar a rede. Referências históricas mais detalhadas estão em
`Referencias/`; não é necessário lê-las para o primeiro uso.

## Seletor no terminal

Execute `.venv/bin/python Projetos/simular.py` sem argumentos. Escolha o foguete,
a análise determinística, Monte Carlo ou ambas e os cenários por números separados
por vírgula. Monte Carlo usa uma população comum entre os cenários selecionados.
Também é possível usar `mc FOGUETE --scenarios nominal,ballistic --samples 100`.
Os dados físicos continuam nos YAMLs; selecionar um cenário não os reescreve.

Para meteorologia independente de MAGI, leia [o guia atmosférico](../Modelos/README.md).
Ele explica credenciais, cache offline, contrato CSV/metadata, comparação de
métodos e perfis externos em `Projetos/<foguete>/Atmosferas/`.
