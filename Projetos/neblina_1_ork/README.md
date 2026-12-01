# Neblina v1.9.2 — importação OpenRocket

O usuário confirmou que este arquivo representa a **montagem física que voou
na LASC 2026**, incluindo payload de 4 kg e recuperação. Ele passa a ser a
referência AS_FLOWN da montagem. A confirmação e o SHA-256 estão registrados em
[sources/as_flown_confirmation.yaml](sources/as_flown_confirmation.yaml).

Em esclarecimento posterior, o usuário identificou **Nominal_experimental /
Yaripo_teste__est_2** como baseado no ensaio estático real e a referência de
propulsão mais próxima do voo. Essa é agora a seleção de referência do projeto.
**Nominal Flight / Yaripo_2.1** fica classificado como previsão simulada do motor.
O registro está em [sources/propulsion_reference.yaml](sources/propulsion_reference.yaml).
As trajetórias de ambas as opções continuam sendo simulações, sem validação
contra as medições do voo nem declaração de equivalência exata do motor voado.

Foram lidos 53 componentes, nove configurações de motor e oito simulações
armazenadas no arquivo fornecido pela equipe. O padrão **original do ORK** é
`Simulation 1`, sem recuperação; ele foi preservado na fonte e no histórico.
As entradas importadas agora selecionam `Nominal_experimental`, com recuperação
no apogeu e principal a 400 m. Esses são os parâmetros da referência escolhida;
a taxa de amostragem e a correspondência exata com a recuperação voada continuam
pendentes. Os atrasos importados são 1 s e 0 s, respectivamente.

O estado permanece **INCOMPLETE**. Não foi executado um novo voo RocketPy deste
projeto. O Neblina 1 anterior e o arquivo `.ork` original foram preservados.
Os resultados da inspeção abaixo preservam o estado e as pendências conhecidos
antes dessa confirmação; seu registro histórico não foi reescrito.

- [Relatório de diferenças e pendências](Resultados/inspecao_ork_20261201/RELATORIO.md).
- [Seleção experimental e conferência da curva de propulsão](Resultados/selecao_experimental_20261201/RELATORIO.md).
- [Gráfico das origens de tempo das curvas](Resultados/selecao_experimental_20261201/plots/index.html).
- [Galeria de inspeção e referências salvas](Resultados/inspecao_ork_20261201/plots/index.html).
- [Verificação científica offline](Resultados/verificacao_conversao_20261201/report.html).
- [Relatório automático de conversão](sources/conversion.json).

O ORK descreve comprimento de 2,920 m, diâmetro de 155,5 mm e payload centrado
a 0,463 m do nariz. A referência experimental registra massa inicial de 33,003 kg
no cache; a previsão `Nominal Flight` registra 33,333 kg e a construção RocketPy
anterior usa 38,323 kg. Esses números não são pesagens independentes. As
convenções de massa do motor precisam ser reconciliadas antes da transferência.

A curva local `.eng` com designação compatível foi preservada como **candidata**,
sem ser ativada em `motor.thrust_source`. Ela termina em 6,586 s, enquanto o cache
experimental marca fim de queima em 8,277 s. O cabeçalho também declara massa
total menor que a massa de propelente. A origem do tempo e esses dados precisam
ser reconciliados; nenhum deslocamento temporal ou massa foram aplicados por
suposição.

Para reproduzir a seleção em uma nova importação, use
`--configuration Projetos/neblina_1_ork/sources/reference_selection.yaml`.

## Conversão automática

Origem: OpenRocket / Neblina_v1.9.2.ork
Estado: INCOMPLETE

A geometria convertida não implica equivalência entre os solvers. A fonte completa foi preservada.

## Recursos pendentes

- d16fe9ba-a127-4597-bc56-0a99630e2f01 (Tail cone): transição curva sem equivalente no builder
- motor: Seção obrigatória ausente ou inválida.
- vehicle.mass_properties.mass_without_motor: vehicle.mass_properties.mass_without_motor: informe um número finito.
- vehicle.mass_properties.center_of_mass_without_motor: vehicle.mass_properties.center_of_mass_without_motor: informe um número finito.
- vehicle.mass_properties.inertia.I11: vehicle.mass_properties.inertia.I11: informe um número finito.
- vehicle.mass_properties.inertia.I22: vehicle.mass_properties.inertia.I22: informe um número finito.
- vehicle.mass_properties.inertia.I33: vehicle.mass_properties.inertia.I33: informe um número finito.
- vehicle.drag.power_on: __missing__
- vehicle.drag.power_off: __missing__
- motor.dry_mass: motor.dry_mass: informe um número finito.
- motor.grain_number: motor.grain_number: informe um número finito.
- motor.grain_density: motor.grain_density: informe um número finito.
- motor.grain_outer_radius: motor.grain_outer_radius: informe um número finito.
- motor.grain_initial_height: motor.grain_initial_height: informe um número finito.
- motor.nozzle_radius: motor.nozzle_radius: informe um número finito.
- motor.throat_radius: motor.throat_radius: informe um número finito.
- motor.center_of_dry_mass_position: motor.center_of_dry_mass_position: informe um número finito.
- motor.grains_center_of_mass_position: motor.grains_center_of_mass_position: informe um número finito.
- motor.grain_separation: motor.grain_separation: informe um número finito.
- motor.grain_initial_inner_radius: motor.grain_initial_inner_radius: informe um número finito.
- motor.dry_inertia: Informe três ou seis valores finitos.
- motor.thrust_source: Informe a curva de empuxo; não é derivada da geometria externa.
- vehicle.motor_mount.position: vehicle.motor_mount.position: informe um número finito.
- launch.site.latitude: launch.site.latitude: informe um número finito.
- launch.site.longitude: launch.site.longitude: informe um número finito.
- launch.site.elevation: launch.site.elevation: informe um número finito.
- launch.rail.length: launch.rail.length: informe um número finito.
- launch.rail.inclination_deg: launch.rail.inclination_deg: informe um número finito.
- launch.rail.heading_deg: launch.rail.heading_deg: informe um número finito.
- launch.datetime: Informe data, hora e fuso válidos: Invalid isoformat string: 'NoneTNone'
- model.pending_import: Importação de projeto contém recursos pendentes; consulte sources/conversion.json antes da simulação.

## Hipóteses e diferenças

- 930efea9-1ba4-4ed4-9580-cc5d0a2dfbe3: perfil, espessura, filetes e rotação azimutal preservados na origem; lift/CP recalculados pelo RocketPy
- Resultados de simulação OpenRocket preservados; não usados como dados de voo medidos.

Consulte sources/conversion.json e config/. Nenhum motor, massa, inércia, perfil atmosférico ou propriedade estrutural ausente foi inventado.

A inspeção também verificou que o campo legado `vehicle.tail` do Neblina 1
atual não instala uma superfície aerodinâmica: o builder lê `vehicle.tails`,
que está vazio. Os valores antigos de tail cone na tabela são os declarados
no YAML, e não comprovam sua participação na dinâmica. Essa divergência
está documentada sem alterar a física das simulações anteriores.
