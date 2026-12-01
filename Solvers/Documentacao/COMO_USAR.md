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

### Desktop e HPC/SSH

```bash
# Máquina com ambiente gráfico
.venv/bin/python Projetos/simular_gui.py

# Servidor, terminal ou sessão SSH
.venv/bin/python Projetos/simular.py --help
```

A interface desktop usa **Tkinter**, que acompanha muitas instalações Python.
No Ubuntu, `python3-tk` atende ao Python padrão da distribuição. Se usar outra
versão Python, instale o pacote Tk correspondente ao intérprete da `.venv`.
Tkinter e display não são exigidos pelo terminal nem pelos testes headless.
Em uma sessão SSH sem display, use `simular.py`; a GUI informa essa condição
com uma mensagem e código 2, sem iniciar cálculos.

Na GUI:

1. **Simulações:** selecione foguetes, cenários e atmosferas com Ctrl/Shift ou
   os botões Todos/Limpar. Configure análise, estudos simultâneos, workers, casos,
   perfil, offline e PDF. “Verificar entradas” analisa cada projeto marcado;
   “Executar simulações” aciona o mesmo `batch` da CLI.
2. **Todas as ferramentas:** escolha um dos 13 comandos atuais. Os campos são
   gerados a partir do parser real, incluindo opções de voo individual, lote,
   Monte Carlo/retomada, verificação, importação ORK/RASAero, auditoria e
   processamento de telemetria, referência, replay, gráficos, PDF e compactação.
   Campos com * são obrigatórios. IDs de variantes e campanhas são os mesmos
   usados na CLI; caminhos podem ser digitados ou escolhidos por diálogo.
3. **Resultados:** escolha o foguete, atualize as runs e abra pastas, galerias,
   relatórios ou logs. Essas ações leem artefatos existentes.

O console mostra a saída real dos processos, com progresso indeterminado durante
o cálculo. Uma conclusão com pendências/erro mantém o código de saída e o log;
nenhum resultado fictício é apresentado como sucesso. A janela permanece
responsiva. “Cancelar execução” interrompe os processos e descendentes no
Linux; ao fechar a janela, aguarda-se o encerramento. Ela coordena uma chamada
ativa por vez; o paralelismo de voos/campanhas é controlado pelo próprio lote.

Os gráficos permanecem na run do foguete. O log integral da chamada fica em
`Projetos/<foguete>/Resultados/interface_<data>_<id>/console.log`, acompanhado
de `session.json`. Importações de projetos novos só recebem esse registro
depois de o importador criar o projeto; uma tentativa que não crie projeto
mantém o log na janela e permite “Salvar último log”. O console retém os últimos
200 mil caracteres para limitar memória, enquanto o arquivo conserva a saída.

“Copiar comando para HPC” gera uma chamada `.venv/bin/python Projetos/simular.py ...`
para executar na raiz do repositório remoto. Caminhos internos são relativos;
ajuste caminhos externos e instale as dependências no servidor. Esse botão
copia texto, não abre SSH nem envia trabalhos ao cluster.

Uma importação incompleta pode conter dados disponíveis no OpenRocket que o
conversor ainda não fechou, parâmetros numéricos a escolher e dados externos
realmente ausentes. Consulte `sources/conversion.json`; não trate toda pendência
como falta de medição ou como equivalência científica entre os solvers.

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

### Vários voos e atmosferas ao mesmo tempo

Sem argumentos, o seletor agora aceita **vários foguetes, cenários e atmosferas**.
Separe números por vírgulas. Projetos com entradas pendentes recebem uma indicação
no menu e um diagnóstico antes de qualquer cálculo.

```bash
.venv/bin/python Projetos/simular.py
.venv/bin/python Projetos/simular.py run neblina_1 --scenarios nominal,ballistic --atmospheres ISA --jobs 2 --offline --no-report
.venv/bin/python Projetos/simular.py batch neblina_1 neblina_2 --scenarios nominal,ballistic --atmospheres MAGI,ISA --jobs 2
.venv/bin/python Projetos/simular.py batch neblina_1 --analysis both --scenarios nominal,ballistic --atmospheres MAGI,ISA --jobs 2 --workers 1 --samples 100
```

O lote executa o produto das seleções. Dois foguetes × dois cenários × duas
atmosferas produzem oito voos determinísticos. Monte Carlo mantém os cenários
da mesma atmosfera numa campanha, com população comum e cenários executados em
sequência; campanhas de atmosferas diferentes podem rodar simultaneamente.
A semente de cada projeto é preservada entre atmosferas.

`--jobs` limita estudos simultâneos; `--workers` limita os casos paralelos de
**cada** campanha. O produto não pode superar seis CPUs ou a quantidade disponível,
se menor. Comece com `--jobs 2 --workers 1` em uma máquina com 8 GB disponíveis.
Não há garantia automática de memória livre; reduza o paralelismo se necessário.

Seleções aceitas:

| Seleção | Comportamento |
| --- | --- |
| `configured` | Mantém `config/environment.yaml` de cada foguete |
| `MAGI` | Usa a interface pública MAGI no instante UTC do lançamento |
| `ISA` | Gera referência analítica independente, com vento zero explicitamente selecionado |
| `ERA5`, `MERRA2`, `GDAS` | Executa a CLI independente de aquisição/reprocessamento de reanálise/análise |
| `GFS`, `IFS`, `GEFS`, `AIFS`, `AIFS_ENS` | Executa a CLI independente de previsão, com inicialização e prazo explícitos |
| `GEOS_FP` | Usa a integração existente de análise GEOS-FP |
| `profile:Atmosferas/<pasta>` | Lê CSV/metadados já concluídos dentro do foguete |

ISA não representa o tempo observado. Métodos remotos mantêm suas exigências de
credenciais, dependências e disponibilidade; estar no seletor não significa que
foram validados novamente neste lote. Consulte `Solvers/Modelos/STATUS.md`.
Não há substituição automática de um método que falhou por outro.

Para opções de provedores, crie `config/atmospheres.yaml` em cada foguete. Os
caminhos são relativos à sua pasta; o JSON de configuração pertence à CLI do
método. Não inclua credenciais neste arquivo. Exemplo de **formato**, cujos
instantes devem ser ajustados ao lançamento:

```yaml
schema_version: 1
atmospheres:
  max_height_agl_m: 10000
  vertical_step_m: 50
  methods:
    GFS:
      forecast_init: "2026-11-10T12:00:00Z"
      forecast_lead: 3
      # configuration: config/gfs_request.json
      # source_file: Dados/atmosfera/gfs_native.grib2
      # cache_dir: Dados/atmosfera/cache_gfs
      # offline: true
      timeout_s: 600
    GEFS:
      forecast_init: "2026-11-10T12:00:00Z"
      forecast_lead: 3
      member: 0
```

A previsão deve ser válida no instante do lançamento: inicialização + prazo.
Uma data histórica exige arquivo autêntico do período; o programa não solicita
uma previsão atual para substituí-la. GEFS/AIFS ENS exigem membro individual.
`--offline` encaminha reprocessamento local às CLIs e recusa consultas MAGI;
para MAGI offline selecione um perfil exportado. Arquivos nativos/configurações
informados são copiados para a pasta do método antes do processamento. O cache
explicitamente indicado é reutilizado; na ausência dele, fica no lote.

Cada projeto recebe `Resultados/lote_<data>_<id>/batch.json`, os diagnósticos,
as entradas congeladas, os perfis externos e `jobs/job_<n>/execution.log`.
O manifesto aponta para a **run do voo ou campanha**, também em `Resultados/`,
onde ficam gráficos, galeria HTML, tabelas e atmosfera efetivamente usada.
Uma falha mantém seu diagnóstico e permite que as outras tarefas terminem.
O comando retorna código 1 se alguma tarefa falhou ou ficou bloqueada.

`neblina_1_ork` ainda é uma importação pendente: massa/CG/inércias, motor,
arrasto, lançamento, recuperação e o tail cone precisam ser concluídos/revisados
conforme `sources/conversion.json`. Selecionar uma atmosfera não preenche essas
lacunas. O seletor não reutiliza silenciosamente os dados do `neblina_1`.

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
