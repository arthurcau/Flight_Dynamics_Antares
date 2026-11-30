# WRF-ARW independente — IMPLEMENTED_NOT_VALIDATED

Há um fluxo real WPS → real.exe → wrf.exe e um extrator nativo. Não existem
binários WRF/WPS nem dados de inicialização instalados nesta máquina; o fluxo
não foi executado e não produz resultados meteorológicos demonstrados nesta
entrega. O extrator ainda exige validação com um wrfout autêntico.

Siga a [instalação oficial](https://www2.mmm.ucar.edu/wrf/site/documentation/users_guide/compiling.html)
e [o fluxo WPS](https://www2.mmm.ucar.edu/wrf/site/documentation/users_guide/wps.html).
Use os repositórios [WRF](https://github.com/wrf-model/WRF) e
[WPS](https://github.com/wrf-model/WPS) fora desta pasta. São necessários
compiladores C/Fortran compatíveis, bibliotecas NetCDF C/Fortran, zlib/libpng/JasPer
ou a opção GRIB2 correspondente da versão WPS, e MPI para paralelismo. Registre
os commits e as opções de compilação. Não altere os fontes dos solvers para
adaptá-los ao benchmark.

Instale somente as dependências Python desta pasta em uma venv. Preencha
`configuration.example.json` com caminhos absolutos das instalações, namelists,
Vtable correspondente ao produto e lista ordenada de GRIBs reais de condição
inicial/contorno. Preserve a origem, versão, validade e hashes desses dados.
Os GRIBs reduzidos do exemplo GFS deste repositório **não** contêm os campos
terrestres e de solo necessários para inicializar WRF.

Os dois namelists locais são um ponto de partida: uma malha 41 × 41, 35 níveis,
9 km, três horas e um worker. São exemplos revisáveis, não uma previsão validada
ou uma promessa de consumo de RAM. Ajuste `geog_data_path`, os níveis
`num_metgrid_levels` ao conteúdo real dos arquivos met_em e as opções de física
à versão instalada. Baixe os dados geográficos oficiais necessários ao domínio.
Faça geogrid/ungrib/metgrid e confirme os níveis antes de real/wrf. A célula
mais próxima do local precisa estar no interior do domínio.

```bash
.venv/bin/python main.py --configuration configuration.local.json \
  --latitude -22.82 --longitude -47.07 --datetime 2026-11-10T15:00:00Z \
  --min-altitude 1000 --max-altitude 11000 --vertical-step 50 \
  --num-workers 1 --cache-dir cache --output results/campinas
```

O fluxo cria um diretório de trabalho exclusivo fora das instalações externas.
Copia os recursos de execução do WRF, os namelists, a Vtable e as tabelas ativas
`geogrid/GEOGRID.TBL` e `metgrid/METGRID.TBL` do WPS. Logs e saídas anteriores
não são reutilizados. Diretórios da instalação não são vinculados ao trabalho;
os GRIBs de entrada têm links usados somente para leitura pelo ungrib. Registra
hashes das entradas/binários e logs por estágio. Falhas
interrompem a cadeia. `output_pattern` deve selecionar o arquivo que contém o
instante solicitado; nenhuma hora aproximada é substituída automaticamente.

Para processar um resultado já existente, use `--source-file wrfout_d01_...`
com `--offline`. O extrator usa P+PB, T+300, PH+PHB, desfaz o stagger de U/V/W,
rotaciona u/v para leste/norte e converte razão de mistura em umidade específica.
O vento vertical é preservado. A referência é a
[definição oficial das variáveis](https://www2.mmm.ucar.edu/wrf/site/documentation/users_guide/output.html).
A aproximação esférica para altura geométrica fica nos metadados.

Para HPC, `slurm.example.sh` reserva 24 tarefas e 48 GB. Configure os módulos,
o launcher MPI admitido pelo cluster, `maximum_workers` e os namelists de
pesquisa. Uma malha maior precisa de estudo de memória e convergência próprio.
Os arquivos são preparados; não se afirma que a configuração HPC foi executada.
