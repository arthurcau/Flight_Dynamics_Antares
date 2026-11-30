# Métodos atmosféricos independentes

Cada pasta contém um projeto executável. Copie a pasta de um método para outro
repositório e instale suas próprias dependências. Nenhum método novo importa
MAGI, `antares_fd` ou o benchmark. Os arquivos `profile_io.py`, `grids.py` e
`export_rocketpy.py` são cópias locais do contrato, não uma biblioteca obrigatória
compartilhada. Essa duplicação pequena mantém a portabilidade solicitada.

MAGI fica em `MAGI_Method/`, como projeto separado e preservado. As importações
Python `MAGI.*` e `magi.*` e a opção `environment.type: MAGI` permanecem válidas.
`MAGI.py` mantém a compatibilidade dos imports no checkout após a renomeação.
Não instale outros modelos
nele. O benchmark recebe arquivos concluídos; não baixa meteorologia nem executa
MAGI. Observações IGRA ficam fora da lista de métodos de previsão.

Leia [STATUS.md](STATUS.md) antes de escolher um método. **Código presente não
significa aquisição validada.** O documento registra os ensaios reais, bloqueios
e os métodos que ainda não foram implementados.

## Caminho mais curto

Na raiz do repositório, o seletor de foguetes é:

```bash
.venv/bin/python Projetos/simular.py
```

Para produzir uma referência atmosférica sem rede ou conta:

```bash
cd Solvers/Modelos/ISA_METHOD
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python main.py \
  --latitude -22.82 --longitude -47.07 \
  --datetime 2026-11-10T15:00:00Z \
  --min-altitude 0 --max-altitude 11000 --vertical-step 50 \
  --zero-wind --output results/campinas_isa
```

ISA representa uma atmosfera matemática de referência. `--zero-wind` declara
uma hipótese; esse vento não é uma medição nem uma previsão. Sem essa opção,
o resultado é parcial e não pode alimentar um voo RocketPy completo.

Para GFS, após instalar as dependências da sua pasta:

```bash
.venv/bin/python main.py \
  --latitude -22.82 --longitude -47.07 \
  --datetime 2026-11-10T15:00:00Z \
  --forecast-init 2026-11-10T12:00:00Z --forecast-lead 3 \
  --min-altitude 1000 --max-altitude 11000 --vertical-step 50 \
  --cache-dir cache --output results/campinas_gfs
```

O exemplo histórico depende da retenção do NOMADS. Após expirar, use o fixture
real documentado em `GFS_METHOD/tests/fixtures/` para a regressão offline, ou
selecione explicitamente outra inicialização disponível. O programa nunca troca
a data ou o produto automaticamente. GDAS é análise operacional; não é chamado
de FNL arquivado, de reanálise independente nem de previsão de três horas.

## Arquivos de cada método

| Arquivo | Uso |
| --- | --- |
| `main.py` | CLI de aquisição ou execução, processamento e exportação |
| `provider.py` | Cliente oficial e cache do produto, quando há aquisição remota |
| `grids.py` | Leitura GRIB/NetCDF, coordenadas, unidades e coluna vertical |
| `profile_io.py` | Contrato local, metadados, validação e figuras individuais |
| `export_rocketpy.py` | Exemplo executável da API pública `custom_atmosphere` |
| `configuration.example.json` | Configuração inicial; valores desconhecidos ficam nulos |
| `requirements.txt` / `requirements.lock` | Dependências diretas / versões transitivas registradas |
| `tests/check_*.py` | Ensaios analíticos; o GFS também tem fixture meteorológico real |
| `cache/` | Fontes e manifestos locais, fora do Git |
| `results/` | Perfis processados e figuras, fora do Git |

Instale gráficos com `pip install matplotlib==3.11.1`; instale o adapter opcional
com `pip install rocketpy==1.13.0`. NetCDF opcional requer `xarray` e `netCDF4`.
Essas opções não são obrigatórias para a implementação analítica ISA.

O contrato está em [CONTRATO.md](CONTRATO.md). As hipóteses e procedimentos
científicos estão em [CIENCIA.md](CIENCIA.md). Os métodos ainda pendentes e
os procedimentos de instalação dos solvers estão em [STATUS.md](STATUS.md).

## Credenciais

ERA5 precisa de conta Copernicus CDS, aceite dos termos dos dois produtos ERA5 e
configuração local conforme [a documentação CDS](https://cds.climate.copernicus.eu/how-to-api).
A implementação usa `cdsapi`, pede apenas uma caixa próxima do lançamento e
preserva os GRIBs de pressão e superfície. Sem credenciais, informa
`REQUIRES_CREDENTIALS`. Não há tentativa de substituir ERA5 por GFS.

MERRA-2 precisa de conta NASA Earthdata e autorização GES DISC. Configure
`EARTHDATA_USERNAME` e `EARTHDATA_PASSWORD` no ambiente local, ou `.netrc`, conforme
[a documentação earthaccess](https://earthaccess.readthedocs.io/en/stable/user/explanation/access/).
Não coloque credenciais em YAML, JSON, comandos versionados ou mensagens.
O cliente lê pequenos blocos de granules M2I3NPASM, preserva o subconjunto nativo
sem perda e seus URLs; não baixa o globo inteiro. Essa integração ainda precisa
de validação autenticada. Não envie senhas ou tokens ao assistente.

IFS/AIFS usam o cliente oficial ECMWF. Ele seleciona campos e níveis GRIB, mas
esta implementação não dispõe de recorte geográfico remoto. A aquisição exige
`allow_selected_global_fields: true` na configuração. O padrão recusa esse
tráfego. O processamento carrega apenas as células vizinhas. O orçamento é
verificado no arquivo obtido; o cliente não garante interrupção prévia por
bytes. Prefira um recorte nativo fornecido pelo usuário em conexões limitadas.
Não foram validadas aquisições ECMWF nesta entrega.

## Reprocessar e preservar resultados

Repita uma requisição com o mesmo `--cache-dir`, `--offline` e uma pasta de saída
nova. O SHA-256 identifica mudanças na fonte. `--force-download` renova apenas
a aquisição do mesmo produto; não pode ser usado com `--offline`.

Com `--source-file arquivo.grib2` ou `.nc`, declare a identificação exata do
produto no campo `source_dataset` da configuração do próprio método. Preencha
os fatos de origem conhecidos. Dados ausentes ficam nulos. A identificação
manual recebe uma marca explícita e não é tratada como autenticação do provedor.
Para previsões locais, declare também `forecast_initialization_utc` e
`forecast_lead_hours`; o instante válido ainda precisa conferir com o arquivo.

`--allow-partial` permite exportar somente a faixa realmente coberta. Essa opção
não preenche níveis faltantes e não resolve a ausência da atmosfera no solo.
As altitudes da CLI são geométricas MSL. Para solicitar 10 km AGL, informe a
cota conhecida da rampa e use `max-altitude = cota + 10000`; não atribua a cota
da célula global ao terreno real sem declarar essa aproximação.

## Usar um perfil no foguete

Copie `atmosphere.csv` e `metadata.json` para
`Projetos/<foguete>/Atmosferas/<metodo>/`. Em `config/environment.yaml`:

```yaml
schema_version: 1
environment:
  type: external_profile
  profile_directory: Atmosferas/GFS
```

O local e a data em `launch.yaml` precisam conferir com o perfil. O perfil deve
cobrir a elevação da rampa e toda a trajetória; lacunas abortam a execução.
A cópia de entradas preserva os dois arquivos para determinístico e Monte Carlo.
Velocidade vertical continua no CSV científico e não entra na dinâmica RocketPy
convencional. O programa não altera o código interno do RocketPy.

## Comparar métodos

Na pasta `ATMOSPHERE_BENCHMARK`, instale suas dependências e execute:

```bash
.venv/bin/python main.py \
  --profile GFS=/caminho/gfs_concluido --profile ISA=/caminho/isa_concluido \
  --output results/comparacao
```

Use `--reference NOME` para declarar a referência das diferenças. Um modelo
escolhido como referência não se torna uma observação. Sem referência explícita,
os números são diferenças entre métodos, não erros da atmosfera real.
Condições distintas são recusadas, salvo `--allow-mismatch`, que registra a
comparação como diagnóstico com separações explícitas.

Para voos, acrescente `--rocket-definition foguete.py`, latitude, longitude,
elevação e data. O arquivo Python deve expor `build()`, retornando um Rocket
novo e um dicionário com opções de Flight, por exemplo `rail_length`,
`inclination`, `heading`, `max_time` e tolerâncias. Esse arquivo é código
executável fornecido pelo usuário. O benchmark mantém as condições de voo,
recria o foguete por perfil e registra o hash da definição e as opções de voo.
Inclua também os arquivos de empuxo e aerodinâmica no seu registro de entradas.
Uma previsão de pouso por método não é uma distribuição probabilística calibrada.

## Validar com observações

`OBSERVACOES_IGRA/main.py` aceita a mesma localização/data e os limites
`--max-distance-km`, `--max-time-hours`, além de `--station ID` opcional.
Exporta níveis observados originais; não preenche lacunas. O benchmark pode
lê-los como referência, com reconhecimento explícito das diferenças de local
ou horário. Leia os avisos de representatividade e possível assimilação.

## Verificar uma pasta isoladamente

```bash
.venv/bin/python main.py --help
.venv/bin/python tests/check_contract.py
```

ISA: execute também `tests/check_isa.py`. GFS: execute
`tests/check_interpolation.py` e `tests/check_real_gfs.py`. Os dois primeiros
usam casos matemáticos construídos; o último processa GRIB NOAA real preservado.
Nenhum teste unitário com arrays artificiais é apresentado como aquisição real.

## Repetir a demonstração disponível

Na raiz do repositório, com as dependências dos métodos escolhidos instaladas:

```bash
.venv/bin/python Solvers/Modelos/demonstrar_campinas.py \
  --methods isa,gfs,geosfp,igra --compare --offline \
  --cache-dir Projetos/Modelo/Resultados/atmosferas_campinas_20261110_v2/cache \
  --output Projetos/Modelo/Resultados/nova_comparacao_atmosferica
```

Sem um cache compatível, remova `--offline` para solicitar as fontes oficiais,
respeitando disponibilidade e credenciais. Saídas existentes não são sobrescritas.
GFS/GDAS/GEFS/ECMWF atualmente adquirem prazos inteiros de horas; o leitor de
arquivos multitemporais e os métodos ERA5/MERRA-2/GEOS-FP também têm interpolação
temporal documentada. Um horário indisponível provoca erro explícito.

A identidade de cada produto está em `METHOD_CONFIGURATION`, no seu `main.py`;
parâmetros de uma execução ficam na CLI e no JSON opcional. Use uma venv por
método. O [relatório de verificação](VERIFICACAO.md) distingue testes analíticos,
fontes autênticas, instalação isolada e os bloqueios restantes.
