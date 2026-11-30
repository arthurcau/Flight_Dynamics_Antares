# ISA_METHOD

Independent mathematical reference. Uses the COESA 1976 dry-air layer equations,
compatible with ISA below 86 km. It is not meteorological data for the requested
location/date. No MAGI or other method is imported.

```bash
python -m pip install -r requirements.txt
python main.py --latitude -22.82 --longitude -47.07 --datetime 2026-11-10T15:00:00Z --min-altitude 0 --max-altitude 10000 --vertical-step 50 --zero-wind --output results/campinas_reference
```

Omit `--zero-wind` to export a partial thermodynamic reference with missing winds.
Zero wind is never labelled observed. CSV and metadata are always exported.
`--plots` additionally needs matplotlib; NetCDF export needs xarray/netCDF4.

RocketPy example (install `rocketpy==1.13.0` separately):

```bash
python export_rocketpy.py results/campinas_reference --latitude -22.82 --longitude -47.07 --elevation 0 --datetime 2026-11-10T15:00:00Z
```

The script exports/constructs atmospheric inputs, not rocket performance.
Reference: https://ntrs.nasa.gov/citations/19770009539

## Exemplo de comando completo

Os valores abaixo identificam um caso; não garantem disponibilidade perpétua
do arquivo. Substitua `COTA_MEDIDA_EM_METROS`, quando presente, pela cota conhecida
da rampa. Não use o terreno interpolado como medição do local. Configurações
locais devem ser preenchidas conforme as hipóteses documentadas.

```bash
.venv/bin/python main.py --latitude -22.82 --longitude -47.07 \
  --datetime 2026-11-10T15:00:00Z --min-altitude 1000 --max-altitude 11000 \
  --vertical-step 50 --cache-dir cache --output results/campinas --zero-wind
```

A faixa é geométrica MSL e não comprova 10 km AGL desde a rampa real.
Leia o contrato e as hipóteses físicas incluídos nesta própria pasta.
