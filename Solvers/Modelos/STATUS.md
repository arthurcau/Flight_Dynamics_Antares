# Status de implementação e evidências

Data: 2026-11-19. A especificação integral ainda não está concluída. Esta entrega
estabelece o contrato, clientes independentes, referência ISA, benchmark e
observações; a tabela distingue execução comprovada de código ainda não validado.
Não há resultados fabricados para preencher métodos pendentes.

`VERIFIED` significa processamento autêntico de ponta a ponta do caso descrito,
não demonstração de acurácia ou certificação para lançamento. Equações analíticas
têm ensaios próprios, sem serem chamadas de aquisição meteorológica real.

| Método | Categoria | Estado | Evidência / limitação |
| --- | --- | --- | --- |
| MAGI (`MAGI_Method/`) | Projeto independente existente | Preservado | Pasta renomeada, com conteúdo preservado e compatibilidade de imports `MAGI.*`/`magi.*`; não é dependência dos métodos novos |
| ISA | Referência analítica | VERIFIED — referência | Execução local, teste de fronteiras COESA e continuidade; não representa tempo meteorológico |
| ERA5 | Reanálise histórica | REQUIRES_CREDENTIALS | Cliente CDS e processamento GRIB implementados; sem aquisição autenticada, contas ainda não configuradas |
| MERRA-2 | Reanálise histórica | REQUIRES_CREDENTIALS | Cliente Earthdata M2I3NPASM e extração em blocos implementados; sem teste autenticado |
| JRA-3Q | Reanálise histórica | NOT_IMPLEMENTED | É necessário definir distribuidor autorizado, acesso e fixture real antes de escrever downloader |
| GDAS | Análise operacional | VERIFIED | NOAA 0,25°, Campinas, 2026-11-10 12 UTC; não é implementação do arquivo histórico FNL |
| FNL arquivado | Análise histórica operacional | NOT_IMPLEMENTED | Arquivo e autenticação do distribuidor ainda não integrados |
| GFS | Previsão numérica operacional | VERIFIED | NOAA 0,25°, Campinas, 2026-11-10 15 UTC, inicialização 12 UTC, prazo +3 h; fixture original de 72 677 bytes |
| IFS | Previsão numérica operacional | IMPLEMENTED_NOT_VALIDATED | Cliente ECMWF oficial, modelo/run explícitos; sem aquisição real demonstrada; seleção remota é de campos globais, exige opção explícita |
| ICON GLOBAL | Previsão numérica operacional | NOT_IMPLEMENTED | Distribuição nativa e malha externa exigem integração específica e verificação da mudança de distribuição indicada para 2026-11-30 |
| GEOS-FP análise | Análise operacional NASA | VERIFIED | NASA NCCS, Campinas, 2026-11-10 15 UTC, subconjunto nativo real e unidades/altura conferidas na especificação v2.0 e no glossário GEOS; previsão GEOS-FP não implementada |
| GEFS | Ensemble operacional | IMPLEMENTED_NOT_VALIDATED | Cliente por membro; arquivo membro 1/2026-11-17 00 UTC/+15 h listado, mas transferência retornou HTTP 500; nenhum dado foi substituído pela média |
| AIFS Single | Previsão por aprendizado de máquina | IMPLEMENTED_NOT_VALIDATED | Cliente oficial com model=aifs-single; níveis/campos ainda precisam de ensaio real |
| AIFS ENS | Ensemble por aprendizado de máquina | IMPLEMENTED_NOT_VALIDATED | Cliente seleciona controle/membro individual, nunca média automática; ensaio real pendente |
| AICON | Previsão por aprendizado de máquina | NOT_IMPLEMENTED | Precisa de confirmação dos produtos 3D acessíveis e dos campos/níveis necessários |
| BAM | Previsão numérica brasileira | NOT_IMPLEMENTED | Acesso programático a campos 3D e arquivo histórico ainda não estabelecidos |
| Eta | Previsão regional brasileira | NOT_IMPLEMENTED | Distribuição, domínio, campos e inicialização do produto precisam de confirmação |
| WRF-ARW | Solver numérico local | IMPLEMENTED_NOT_VALIDATED | Fluxo WPS/real/wrf, extrator, exemplo leve e Slurm; binários e dados iniciais/contorno não instalados; nenhum wrfout real processado |
| BRAMS | Solver numérico local | NOT_IMPLEMENTED | Instalação, caso autêntico e decodificação nativa ainda pendentes; não há execução comprovada |
| MPAS-A | Solver numérico local | NOT_IMPLEMENTED | Malha, inicialização e extrator nativo pendentes; indicado para ambiente de pesquisa/HPC |
| NRLMSIS 2.0 | Modelo empírico parcial | EXPERIMENTAL | pymsis 2.0 executado com drivers reais; somente densidade e temperatura, sem validação observacional ou perfil completo |
| NOAA IGRA | Observações, fora dos métodos | VERIFIED — aquisição/leitura | BRM00083779, MARTE (AERO), 2026-11-10 12 UTC; distância 87,8 km e diferença −3 h; representatividade local não demonstrada |
| ATMOSPHERE_BENCHMARK | Consumidor de arquivos | VERIFIED — casos demonstrados | Comparação de perfis reais GFS/GEOS-FP e ISA, diagnóstico IGRA e voos com foguete hipotético; validação de desempenho de lançamento real permanece pendente |

## Demonstração Campinas

Local solicitado: −22,82°, −47,07°, 2026-11-10 15 UTC. Foram adquiridos GFS
+3 h válido nesse instante, GDAS às 12 UTC e observação IGRA às 12 UTC.
GEOS-FP forneceu um subconjunto real às 15 UTC; H é altura geopotencial,
conforme o glossário NASA, e recebe conversão geométrica explicitamente registrada. ISA é referência, não meteorologia desse dia.

A faixa comum de demonstração é 1 000–11 000 m geométricos MSL. A cota real da
rampa não foi fornecida, e os níveis de pressão não cobrem confiavelmente o
solo. Portanto, **não se afirma atendimento do requisito de 10 km AGL desde a
rampa real**. A elevação da célula do modelo não foi promovida a medição local.

O benchmark executou um foguete inteiramente hipotético, com rampa a 1 000 m
para verificar software. Esse ensaio não é desempenho real do Neblina ou de um
lançamento de Campinas. Para comparar voos reais, forneça configuração revista,
cota da rampa e um perfil completo até o solo.

ERA5/MERRA-2 não têm resultado real nesta entrega porque faltam credenciais.
IFS/AIFS não foram baixados em escala global para aparentar completude.
No GEFS, o erro de transferência permanece visível. A data alternativa
2026-11-17 do ensaio GEFS foi escolhida explicitamente devido à retenção curta;
não foi apresentada como reconstrução de 2026-11-10.

## Verificação executada e pendente

- Regressão atual do simulador: 458 testes e quatro subtestes passaram em
  2026-11-19; o teste paralelo executou com sockets locais disponíveis.
- Foram acrescentadas 198 regressões para snapshots atmosféricos, offsets de
  horário, validade nula, os 13 adaptadores independentes e isolamento WRF.
  Um caso Monte Carlo real RocketPy integrou um perfil externo de referência
  sem MAGI, preservando CSV, metadados, hashes e validade meteorológica nula.
- Ruff 0.17.5, a versão fixada no projeto, aprovou a verificação estática.
- Métodos independentes: 120 testes científicos/de contrato e 14 verificações
  de ajuda da CLI passaram; casos analíticos são separados dos fixtures reais.
- Todos os novos CLIs foram executados com `--help`; contratos portáteis possuem
  testes analíticos de UTC, unidades, altitude, log(p), umidade, omega e faltas.
- GFS conserva um fixture NOAA autêntico, separado de arrays analíticos.
- Pastas copiadas para `/tmp`, fora do repositório e sem MAGI, foram executadas
  com dependências científicas instaladas. Isso não equivale a instalar cada
  método do zero: a instalação limpa foi feita para o ambiente isolado GDAS.
- Nesse ambiente isolado, GFS, GEOS-FP e ISA passaram fora do repositório, sem
  MAGI importável. O wheel GFS também foi construído, instalado separadamente e
  processou o GRIB autêntico em 201 níveis.
- Locks por método registram dependências transitivas Linux/CPython 3.14.
  Instalação limpa de todos os métodos em todas as plataformas permanece pendente.
- Não há validação observacional abrangente, ranking de acurácia universal,
  ensaio HPC ou voo real reproduzido pelos métodos novos nesta demonstração.

## Correções da revisão de integração — 2026-11-19

O coletor compartilhado de entradas inclui os dois arquivos do perfil externo
selecionado. Snapshots Monte Carlo e de reconstrução preservam esses arquivos
e conferem seus hashes, sem copiar caches brutos. Os adaptadores independentes
e o simulador exigem altitude geométrica MSL e validade meteorológica conhecida.
Somente referências explicitamente declaradas e independentes de data podem
manter validade nula, inclusive durante arquivamento e replay. Horários com
offset explícito preservam seu instante ao converter para UTC.

O fluxo WRF copia os recursos de execução e as tabelas ativas WPS, sem vincular
diretórios da instalação ou reutilizar logs e saídas antigas. Os testes usam
estágios simulados para verificar isolamento de arquivos; **não constituem uma
execução científica WRF**. O estado `IMPLEMENTED_NOT_VALIDATED` permanece.

## Próximas etapas reproduzíveis

1. Configurar CDS/Earthdata localmente e aceitar os termos dos produtos.
   Executar cada cliente com o caso Campinas, preservar fontes, repetir offline,
   conferir níveis, superfície, unidades e importar no RocketPy se houver cobertura.
2. Completar a ligação física à superfície com campos nativos/observações.
   Exigir origem da cota e avaliar impacto do relevo nas células de interpolação.
3. Validar IFS/AIFS por execução real com parâmetros publicados para a data e
   versão do produto; registrar indisponibilidade de níveis/campos, sem substituição.
4. Repetir a requisição GEFS exata quando o NOMADS permitir a transferência e
   preservar membro, inicialização e prazo. Não usar geavg ou gespr como membro.
5. Ampliar casos GEOS-FP além do subconjunto real já preservado, mantendo a
   análise separada dos arquivos de previsão; a interpretação de H já foi
   conferida no glossário oficial, sem inferir que o terreno global seja o local.
6. Para ICON/AICON, revisar o [diretório DWD](https://opendata.dwd.de/weather/nwp/),
   contrato vigente após a mudança anunciada, identificadores de malha e variáveis.
   Só então criar downloader e interpolação nativa com teste real.
7. Para JRA-3Q, seguir [a distribuição JMA](https://www.data.jma.go.jp/jra/html/JRA-3Q/index_en.html),
   registrar o distribuidor autorizado, termos e credenciais antes da integração.
8. Para BAM/Eta, confirmar os produtos 3D com
   [CPTEC/INPE](https://previsaonumerica.cptec.inpe.br/bam). Produtos de mapas ou
   superfície não substituem T/p/altura/u/v em toda a coluna. Documentar domínio
   regional, versão, formato e prazo antes de implementar acesso nativo.
9. Instalar WRF/WPS conforme [o procedimento](WRF_METHOD/README.md), fornecer
   dados reais e executar primeiro a malha pequena. Registrar commits, namelists,
   condições iniciais/contorno, hashes e logs. Validar extrator com wrfout real.
10. Instalar [BRAMS](https://github.com/BRAMS-MODEL/brams) em pasta externa.
    Revisar compatibilidade dos compiladores/MPI e obter o caso meteorológico
    autêntico indicado pelo projeto (~722 MB). Validar saída GrADS/HDF nativa antes
    de escrever a exportação comum. O guia do projeto é antigo; não se afirma que
    suas versões de MPI sejam as atuais recomendadas para esta máquina.
11. Para [MPAS-Atmosphere](https://mpas-dev.github.io/atmosphere/), preparar malha,
    executável de inicialização e `atmosphere_model` com arquivos namelist/streams
    da mesma versão. Registrar condições externas e recursos; começar pelo caso
    tutorial real, não por uma malha operacional grande.
12. Executar casos com observações próximas e ensaios de voo com geometria,
    massa/inércia, motor e recuperação confirmados. Avaliar representatividade,
    dados assimilados e incertezas de sensores, aerodinâmica e propulsão.

## Candidatos futuros

| Candidato | Dados úteis / cobertura | Acesso e limitações | Decisão atual |
| --- | --- | --- | --- |
| GEM/GDPS | Global, produtos GRIB2 e campos em pressão | [ECCC Datamart](https://eccc-msc.github.io/open-data/msc-data/nwp_gdps/readme_gdps-datamart_en/), HTTPS/AMQP; licença, níveis e retenção do arquivo histórico devem ser registrados por produto | Candidato útil, sem implementação |
| GRAPES | Cobertura depende do produto CMA | Produto 3D autorizado, licença, autenticação e histórico não confirmados nesta investigação | Não implementar até confirmar fonte e variáveis |
| HRRR | Domínios CONUS/Alasca | [NOAA](https://nomads.ncep.noaa.gov/get_ds_descr.php?file=HRRR_txt.html); não cobre Campinas | Inaplicável ao caso brasileiro |
| NCEP/NCAR Reanalysis 1 | Histórico global, 2,5°, 17 níveis de pressão | [NOAA PSL](https://psl.noaa.gov/data/reanalysis/); produção encerrada em 2026-03-17 | Somente referência histórica legada, não produto operacional atual |
| ERA5-Land | Superfície continental, não coluna 3D completa | [CDS](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land), termos/conta do produto | Suplemento de superfície; não substitui ERA5 |

## Situação das fases

A fundação possui código e exemplos funcionais. As fases históricas e de
previsão permanecem parcialmente implementadas; credenciais e integrações reais
pendentes impedem declará-las completas. Fases de modelos brasileiros,
BRAMS/MPAS, experimentos regionais e validação científica abrangente continuam
abertas. O benchmark é opcional e funcional para os casos demonstrados; não é
um gerador atmosférico nem uma dependência dos métodos.

O relatório de execução está em [VERIFICACAO.md](VERIFICACAO.md). Os artefatos
locais finais estão em
`Projetos/Modelo/Resultados/atmosferas_campinas_20261110_v2/`.
