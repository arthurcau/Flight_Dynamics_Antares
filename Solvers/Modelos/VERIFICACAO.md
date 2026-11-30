# Verificação da entrega — 2026-11-17

A entrega é incremental. Os ensaios abaixo verificam software e processamento
de fontes autênticas; não estabelecem acurácia universal de modelos nem
validação de um lançamento real.

| Grupo | Resultado |
| --- | --- |
| Regressão existente do simulador | 254 testes e quatro subtestes passaram; 51 avisos registrados |
| Entrada pelo terminal, perfis externos e configurações | 20 testes passaram |
| Contratos/equações e integrações científicas independentes | 120 testes passaram |
| Ajuda da CLI dos projetos novos | 14 execuções passaram |
| Análise estática | Ruff sem erros nos arquivos do repositório |
| Preservação MAGI | 167 arquivos comparados por SHA-256; nenhum alterado, removido ou acrescentado |
| Ambiente isolado sem MAGI | GFS: contrato, interpolação e GRIB real; GEOS-FP: NetCDF real; ISA: tabela analítica — passaram |
| Distribuição instalável GFS | Wheel construído, instalado separadamente e executado fora do repositório; gerou 201 níveis a partir do GRIB real |
| Falta de credenciais | ERA5 e MERRA-2 encerraram com REQUIRES_CREDENTIALS; sem dados de substituição |

Os grupos não devem ser somados como uma contagem de casos físicos distintos:
contratos são repetidos deliberadamente em cada projeto portável, e os testes
focados incluem casos da regressão existente.

## Fontes meteorológicas autênticas

GFS: Campinas, −22,82°, −47,07°, validade 2026-11-10 15 UTC, inicialização
12 UTC e prazo +3 h. Recorte NOAA/NCEP de 72 677 bytes. O fixture e o manifesto
estão em [GFS_METHOD/tests/fixtures](GFS_METHOD/tests/fixtures/README.md).

GDAS: mesmo ponto, análise 2026-11-10 12 UTC, adquirida do NOMADS. O horário
diferente é explícito; não se atribui a análise às 15 UTC.

GEOS-FP: mesmo ponto e validade 2026-11-10 15 UTC, serviço NASA NCCS. O cache
contém células/horários nativos, com unidades restauradas conforme a documentação
NASA e H interpretado pelo glossário como altura geopotencial. O fixture está
em [GEOS_FP_METHOD/tests/fixtures](GEOS_FP_METHOD/tests/fixtures/README.md).

IGRA: radiossonda BRM00083779, MARTE (AERO), hora nominal 2026-11-10 12 UTC.
A separação é 87,8 km e −3 h em relação ao pedido. A comparação é um diagnóstico
com limites de representatividade, não prova de vento observado na rampa.

ISA foi gerada pelas equações COESA, com vento nulo explicitamente selecionado.
NRLMSIS 2.0 foi executado com drivers solares/geomagnéticos reais e uma hipótese
de ondulação nula declarada para ensaio de software; fornece apenas densidade
e temperatura e permanece EXPERIMENTAL, sem validação observacional.

## Artefatos locais

A execução final está em:

```text
Projetos/Modelo/Resultados/atmosferas_campinas_20261110_v2/
  acceptance.json              comandos, resultados e limitações
  cache/                       fontes e manifestos preservados
  isa/                         referência analítica
  gfs/                         previsão NOAA +3 h
  gdas/                        análise NOAA às 12 UTC
  geosfp/                      análise NASA às 15 UTC
  igra/                        observações originais/QC
  comparison/                  diferenças e figuras atmosféricas
    flights/                   trajetórias e condições de recuperação
  observation_diagnostic/      comparação com a radiossonda e separações
```

Perfis incluem CSV, metadados e NetCDF. Figuras têm PNG, SVG e PDF. Os resultados
locais ficam fora do Git; os fixtures pequenos e seus manifestos ficam versionáveis.
Cada perfil registra versões e hashes do processamento e das dependências.

Os voos usam `ATMOSPHERE_BENCHMARK/example_rocket.py`, inteiramente hipotético,
e rampa a 1 000 m para testar software. Não representam desempenho do Neblina
nem estabelecem a cota de uma rampa de Campinas. A faixa meteorológica comparada
é 1 000–11 000 m geométricos MSL. A cota real e a ligação física até o solo ainda
são necessárias para demonstrar os 10 km AGL solicitados.

## Limites da verificação

A instalação limpa não foi repetida para todos os métodos/plataformas. Não
houve aquisição autenticada ERA5/MERRA-2, integração real IFS/AIFS, transferência
GEFS bem-sucedida, execução de solvers regionais ou validação de trajetória real
nesta etapa. Consulte [STATUS.md](STATUS.md) para os métodos ainda pendentes.
Nenhum teste com arrays construídos foi apresentado como aquisição de provedor.
