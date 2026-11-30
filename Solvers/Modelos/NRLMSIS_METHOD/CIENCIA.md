# Hipóteses e mecanismos científicos

Este software separa aquisição de produtos meteorológicos, equações de
referência e solução numérica local. ERA5/MERRA-2 são reanálises já calculadas
pelos centros; GFS/IFS são previsões já produzidas; AIFS é previsão por aprendizado
de máquina; WRF resolve equações atmosféricas nos binários externos. Nenhuma
transferência de arquivo é descrita como executar localmente ERA5 ou GFS.

## Processamento de produtos em níveis de pressão

1. A requisição identifica método, data válida, execução de previsão e membro.
   A configuração não procura silenciosamente outro produto ou outro dia.
2. A fonte original fica no cache com requisição, data de aquisição e SHA-256.
   MERRA-2 guarda um subconjunto decodificado sem perda das coordenadas nativas,
   conservando os URLs originais; essa representação é declarada.
3. O leitor seleciona coordenadas e horários antes de carregar as variáveis.
   A grade regular usa interpolação bilinear; uma grade não estruturada usa a
   célula física mais próxima e expõe essa limitação. Vento relativo à grade
   exige rotação documentada; o leitor genérico o recusa.
4. Pressão hPa é convertida para Pa. Temperatura Celsius é convertida para K.
   Unidades ausentes ou incompatíveis interrompem o processamento.
5. Geopotencial Φ em m²/s² é convertido para altura geopotencial H=Φ/g0.
   A altitude geométrica segue z=R·H/(R−H), com g0=9,80665 m/s² e R=6 356 766 m.
   Essa aproximação esférica não resolve o datum vertical geodésico local.
6. Níveis abaixo do terreno são removidos por pressão/altura de superfície
   disponíveis, ou cota explícita do usuário quando não há esse campo.
   As células globais não representam detalhadamente o terreno da rampa.
7. O perfil é reamostrado em altitude. Usa-se interpolação linear de log(p),
   e linear de T, q, u e v. Não se interpola através de faltas obrigatórias
   internas, nem se extrapola para completar o solo ou o topo.
8. Com q disponível, calcula-se Tv=T·[1+(1/ε−1)q], ε=0,62198 e
   ρ=p/(Rd·Tv), Rd=287,05287 J/(kg K). Sem q usa-se ar seco e um aviso.
   Som usa sqrt(1,4·Rd·T), identificado como aproximação seca.
9. Omega em Pa/s pode gerar w≈−omega/(ρg0), hipótese hidrostática identificada.
   O omega original permanece no CSV. Campo w não é automaticamente velocidade
   geométrica; suas unidades são verificadas.
10. CSV, metadados e figuras são exportados sem alterar a fonte.

Quando existe pressão de superfície, o leitor usa a menor pressão de todas
as células/horários de suporte como limiar conservador: só retém níveis acima
do terreno em todas elas. Isso evita usar preenchimentos abaixo do solo na
interpolação, ao custo de omitir alguns níveis próximos ao terreno interpolado.
Quando há somente cota informada, a máscara depende dessa hipótese explícita.
Nenhuma dessas opções reconstrói a camada superficial local. Ainda não há
ligação ao solo com T2m/vento a 10 m nesta entrega.

O gateway DAP GEOS-FP omite unidades em variáveis do seu DAS. O método específico
as restaura conforme a especificação NASA Office Note 4 v2.0 (2026), registrando
cada campo alterado e a referência. H é altura geopotencial, conforme o glossário
GEOS, e recebe a conversão geométrica. Não se infere essa unidade para arquivos
genéricos sem proveniência.

## ISA

Equações por camadas em altura geopotencial, com gradientes de temperatura e
integração hidrostática. Camadas isotérmicas usam exponencial; outras usam lei
de potência. O teste verifica valores publicados e continuidade nas fronteiras
COESA 1976. É uma referência compatível com ISA na faixa 0–86 km, sem
meteorologia específica de local/data.

Fonte: [U.S. Standard Atmosphere 1976](https://ntrs.nasa.gov/citations/19770009539).

## NRLMSIS 2.0

A chamada fixa explicitamente `version=2.0` em pymsis. Usa densidade e temperatura
empíricas; os drivers F10.7/Ap são preservados com fonte e avisos sobre valores
interpolados ou previstos. O programa exige ondulação do geóide N para converter
H_MSL em h_elipsoidal=H_MSL+N, pois a API recebe altitude WGS84 elipsoidal.
Uma aproximação N=0 só é aceitável se declarada com sua limitação.
Não há perfil de pressão nem vento fabricado. RocketPy recusa o perfil parcial.

Fonte: [API pymsis](https://swxtrec.github.io/pymsis/reference/generated/pymsis.msis.calculate.html).

## Comparação e observações

Métricas são calculadas apenas na faixa de sobreposição; sem extrapolação.
Diferença vetorial usa sqrt((Δu)²+(Δv)²); RMSE vetorial usa a raiz da média
da soma dos quadrados. Direção usa diferença circular em [−180°,180°).
Correlação não é calculada para séries constantes ou direção circular.
Não se compara direção de vento calmo como se fosse definida.

IGRA usa pressão em Pa, temperatura em décimos de Celsius, altura geopotencial
MSL, velocidade em décimos de m/s e direção meteorológica FROM. Converte
u=−V·sen(θ), v=−V·cos(θ). Preserva faltas e remove valores marcados -8888/-9999;
os indicadores de processamento originais ficam no arquivo bruto. Distância e
diferença de horário são obrigatoriamente relatadas. Amostras em alturas sem
observação não recebem a mesma interpretação que uma medição direta.

Fonte: [formato oficial IGRA](https://www.ncei.noaa.gov/pub/data/igra/data/igra2-data-format.txt).
Observações assimiladas não constituem validação inteiramente independente.
Telemetria de foguete depende também de empuxo, arrasto, recuperação e sensores;
não é medida direta de vento sem reconstrução justificada.

## RocketPy

Usa somente a API pública `custom_atmosphere`: pressão, temperatura e vento u/v.
A densidade úmida usa um `Function` público; temperatura real continua sendo
usada para som e viscosidade. O adapter não modifica fontes nem métodos privados
do RocketPy. A comparação mantém foguete, opções de rampa e tolerâncias,
variando apenas a entrada atmosférica. Exceder a cobertura interrompe o voo.

Fonte: [custom_atmosphere](https://docs.rocketpy.org/en/latest/user/environment/1-atm-models/custom_atmosphere.html).
Uma previsão de pouso por método não é estimativa probabilística de dispersão.
