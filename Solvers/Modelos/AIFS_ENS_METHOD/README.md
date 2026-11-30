# AIFS ENS

IMPLEMENTED_NOT_VALIDATED: cliente oficial e seleção explícita de modelo/execução disponíveis; aquisição real não foi demonstrada. Arquivo de origem ou configuração allow_selected_global_fields=true são necessários. O cliente não oferece recorte geográfico remoto neste fluxo; veja README do diretório pai.

Categoria científica: `MACHINE_LEARNING_ENSEMBLE`. Documentação oficial:
https://www.ecmwf.int/en/forecasts/datasets/open-data

## Instalação isolada

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python main.py --help
.venv/bin/python tests/check_contract.py
```

O lock registra versões transitivas do ambiente Linux CPython 3.14; plataformas
outras precisam de instalação/verificação próprias. Gráficos e RocketPy são
opcionais; veja [o guia comum](../README.md). `pyproject.toml` permite instalar a
pasta como projeto independente. Execute o script `main.py` desta pasta para
identificar claramente o método em uso.

## Executar

A CLI recebe `--latitude`, `--longitude`, `--datetime` UTC, limites geométricos
MSL e resolução. Use `--cache-dir cache` e uma pasta de saída nova.
O [exemplo Campinas](../README.md) mostra a sintaxe completa. Previsões exigem
`--forecast-init` e aceitam `--forecast-lead`; ensembles exigem `--member`.
Não use a mesma data para produtos que não a disponibilizem: documente o caso
alternativo e conserve a inicialização verdadeira.

O resultado inclui CSV e metadados. Use `--plots` para PNG/SVG/PDF e
`--output-format both` para NetCDF adicional. Para repetir, indique o mesmo cache,
`--offline` e uma pasta nova. Nenhum dado é inventado para esconder indisponibilidade.

`configuration.example.json` serve para registrar proveniência de um arquivo
nativo com `--source-file`. Um identificador declarado pelo usuário não é
verificação de identidade pelo provedor. Consulte [o contrato](CONTRATO.md),
[as hipóteses físicas](CIENCIA.md) e [o status completo](../STATUS.md).

## Responsabilidades do código

`main.py` coordena a requisição e exportação. `provider.py`, quando presente,
obtém apenas o produto identificado e preserva sua fonte. `grids.py`, quando
presente, extrai uma coluna, confere unidades e converte alturas. `profile_io.py`
valida, reamostra e exporta; `export_rocketpy.py` constrói um Environment com
API pública e recusa perfis incompletos. Esses arquivos são locais; MAGI e o
benchmark não são dependências.

## Exemplo de comando completo

Os valores abaixo identificam um caso; não garantem disponibilidade perpétua
do arquivo. Substitua `COTA_MEDIDA_EM_METROS`, quando presente, pela cota conhecida
da rampa. Não use o terreno interpolado como medição do local. Configurações
locais devem ser preenchidas conforme as hipóteses documentadas.

```bash
.venv/bin/python main.py --latitude -22.82 --longitude -47.07 \
  --datetime 2026-11-17T15:00:00Z --min-altitude 1000 --max-altitude 11000 \
  --vertical-step 50 --cache-dir cache --output results/campinas --forecast-init 2026-11-17T00:00:00Z --forecast-lead 15 --member 1 --surface-elevation COTA_MEDIDA_EM_METROS --configuration configuration.local.json
```

A faixa é geométrica MSL e não comprova 10 km AGL desde a rampa real.
Leia o contrato e as hipóteses físicas incluídos nesta própria pasta.
