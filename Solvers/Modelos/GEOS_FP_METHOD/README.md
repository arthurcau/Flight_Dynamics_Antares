# GEOS-FP — análise operacional NASA independente

A implementação usa `inst3_3d_asm_Np`, por OPeNDAP, para selecionar células e
horários vizinhos antes de carregar os dados. Não baixa o arquivo global de
aproximadamente 464 MB. O cache preserva um subconjunto nativo sem perda, seus
URLs, unidades, coordenadas e SHA-256. É análise operacional; não é reanálise
nem previsão disponível antecipadamente. O fluxo de previsão GEOS-FP permanece
pendente.

Instale `requirements.lock` em uma venv própria e execute `main.py --help` e
`tests/check_contract.py`. O [guia comum](../README.md) descreve a CLI, gráficos,
cache offline, arquivo nativo e exportação opcional para RocketPy.

O gateway GrADS omite unidades no DAS. A implementação restaura apenas as
variáveis explicitamente documentadas na
[especificação NASA v2.0, 2026](https://gmao.gsfc.nasa.gov/media/publications/zbly36ziNFDQeVqPhUoFbmYmvh/GEOS_5_FP_File_Specification_ON4v2_0_fqkxorzhgte_FgpliLt.pdf).
H é interpretado como altura geopotencial conforme o
[glossário GEOS](https://gmao.gsfc.nasa.gov/media/gmao_products/IqPeIBhIWLGrweILfVPj9Vmdoc/GEOS-5_Filespec_Glossary.pdf),
convertida explicitamente para geométrica. PHIS e PS descrevem o terreno do
modelo, não a rampa medida. O arquivo e os metadados registram essas hipóteses.

O caso Campinas de 2026-11-10 15 UTC foi adquirido e processado com fonte NASA
autêntica. Isso não demonstra acurácia local ou cobertura até o solo. Consulte
[o status](../STATUS.md) e [as hipóteses físicas](CIENCIA.md).

## Exemplo de comando completo

Os valores abaixo identificam um caso; não garantem disponibilidade perpétua
do arquivo. Substitua `COTA_MEDIDA_EM_METROS`, quando presente, pela cota conhecida
da rampa. Não use o terreno interpolado como medição do local. Configurações
locais devem ser preenchidas conforme as hipóteses documentadas.

```bash
.venv/bin/python main.py --latitude -22.82 --longitude -47.07 \
  --datetime 2026-11-10T15:00:00Z --min-altitude 1000 --max-altitude 11000 \
  --vertical-step 50 --cache-dir cache --output results/campinas
```

A faixa é geométrica MSL e não comprova 10 km AGL desde a rampa real.
Leia o contrato e as hipóteses físicas incluídos nesta própria pasta.
