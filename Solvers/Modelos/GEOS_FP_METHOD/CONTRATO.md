# Contrato atmosférico 1.0

Cada saída concluída contém `atmosphere.csv` e `metadata.json`. `atmosphere.nc`
é opcional; o CSV permanece disponível para consumidores leves. O contrato não
obriga nenhum runtime compartilhado. Os métodos podem ser movidos para Git
independentes. Não há ensemble novo nem fusão implícita de modelos.

## Coordenadas e variáveis

Latitude em graus norte, longitude em graus leste normalizada para [-180,180),
instantes ISO 8601 com fuso explícito convertidos para UTC. Nesta implementação,
`altitude_m` é altitude geométrica MSL. Conversões a partir de geopotencial usam
o raio esférico COESA 6 356 766 m e ficam declaradas nos metadados. O contrato
não estabelece que um datum vertical de origem seja idêntico ao geóide local.

| Coluna | Unidade / sentido |
| --- | --- |
| `altitude_m` | m, geométrica MSL, estritamente crescente |
| `pressure_pa` | Pa, pressão absoluta positiva |
| `temperature_k` | K, temperatura absoluta positiva |
| `wind_u_ms` | m/s, componente da velocidade **para leste** |
| `wind_v_ms` | m/s, componente da velocidade **para norte** |
| `vertical_velocity_ms` | m/s, movimento do ar para cima positivo; opcional |
| `pressure_vertical_velocity_pas` | Pa/s, omega original; opcional |
| `density_kgm3` | kg/m³; derivação seca/úmida identificada |
| `specific_humidity_kgkg` | kg/kg, umidade específica entre 0 e 1 |
| `relative_humidity_pct` | %, quando disponível |
| `wind_speed_ms` | m/s, módulo do vento horizontal |
| `wind_direction_deg` | graus, direção meteorológica **de onde vem**; indefinida no vento calmo |
| `speed_of_sound_ms` | m/s; aproximação de ar seco com gamma=1,4 identificada |
| `wind_shear_s-1` | 1/s, módulo do gradiente vertical do vetor horizontal |

Os cinco primeiros campos são necessários para um perfil RocketPy completo.
Métodos parciais exportam células vazias para os campos ausentes e registram
`missing_variables`, `complete_profile: false` e limitações. Campo vazio não é
zero. NRLMSIS não inventa pressão ou vento. ISA exige seleção explícita do vento
nulo. Não há extensão vertical automática ou substituição por outro método.

Os adaptadores RocketPy exigem `altitude_reference: geometric_MSL` ou o valor
`geometric_MSL_spherical_geopotential_conversion_when_required` produzido pelos
métodos. Perfis AGL ou em altura geopotencial precisam de conversão explícita
antes da importação; a cota da rampa não é somada automaticamente.

## Metadados obrigatórios

As chaves abaixo estão sempre presentes. Fatos não conhecidos são `null` e
recebem explicação em `metadata_unavailable_reason` e nas notas específicas:

```text
method_name, method_version, provider, source_dataset, dataset_version,
source_url, retrieval_timestamp_utc, requested_datetime_utc,
actual_valid_datetime_utc, forecast_initialization_utc, forecast_lead_hours,
requested_latitude, requested_longitude, source_grid_coordinates,
horizontal_resolution, vertical_level_type, original_vertical_levels,
altitude_reference, surface_elevation_m, interpolation_methods,
extrapolation_methods, original_units, missing_variables, uncertainty_notes,
quality_flags, software_version, processing_timestamp_utc
```

`forecast_initialization_utc` e `forecast_lead_hours` são nulos para ISA,
reanálises, observações e a análise GDAS. Para previsões, só recebem valores
obtidos da requisição explícita, dos dados nativos ou de proveniência fornecida
identificadamente pelo usuário. Inicialização não comprova o horário de
publicação; disponibilidade antes do lançamento exige comprovação separada.

Para simular um voo, `actual_valid_datetime_utc` deve ser conhecido e coincidir
com o lançamento. Uma referência sem validade meteorológica, como ISA, precisa
de `method_category: EMPIRICAL_REFERENCE` e das marcas
`REFERENCE_ATMOSPHERE_NOT_WEATHER` e `NOT_DATE_SPECIFIC` em `quality_flags`, com
inicialização e prazo de previsão nulos. Sua validade permanece `null` no perfil
e nos arquivos de proveniência; nunca recebe a data do voo como validade inferida.
Nas configurações de lançamento, horas com `Z` ou offset preservam esse instante;
`timezone` é aplicado somente a horas locais sem offset.

`surface_elevation_m` é a cota informada pelo usuário, quando conhecida.
`source_surface_elevation_m` guarda separadamente o terreno da célula do modelo.
Os valores não são confundidos. Membros são identificados por `member` e nunca
são automaticamente calculados como média. `raw_file`, `sha256`, `source_request`
e `profile_sha256` preservam integridade e origem do processamento.

## Verificações

O produtor verifica comprimentos, valores finitos obrigatórios, ordem vertical,
positividade de pressão/temperatura/densidade, pressão decrescente e cobertura.
Uma comparação hidrostática aproximada gera aviso a partir de desvio de 30%;
não corrige ou suaviza estruturas automaticamente. Essa regra não é uma prova
de validade meteorológica. A validação observacional é uma etapa distinta.

A interpolação espacial exige coordenadas nativas identificadas. A grade
regular usa as células vizinhas; grades nativas não estruturadas usam célula
mais próxima explicitamente identificada. Não há interpolação bilinear falsa
sobre ICON. Interpolação temporal exige horários que cerquem o pedido no mesmo
produto; a vertical usa log(p) e valores lineares para as outras variáveis.
Lacunas obrigatórias internas e extrapolação são recusadas.

O benchmark é consumidor de leitura. Seus relatórios e figuras ficam em uma
saída própria. Diferenças entre dois modelos não recebem interpretação de erro
observacional sem referência declarada e avaliação de representatividade.
