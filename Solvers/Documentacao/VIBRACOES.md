# Flexão estimada e evolução para um gêmeo digital

A suíte pode crescer como gêmeo digital por foguete, mantendo uma base de
cálculo comum. Trajetória, propulsão e recuperação já usam o RocketPy; esta
extensão adiciona flexão estrutural linear, sem alterar as equações do voo.
A expressão **gêmeo digital validado** exige comparar as previsões com medições
representativas. Ter uma geometria digital não comprova essa validação.

## Como executar

Edite `Projetos/<foguete>/config/vibration.yaml`. Há um modelo desativado em
`Projetos/Modelo/config/`. No Neblina 1 a análise está ativada com propriedades
estruturais **fictícias**, autorizadas apenas para demonstrar o software.
Comprimento, diâmetro e massa vêm da configuração do foguete e do RocketPy.

```bash
# Execução normal: usa a atmosfera configurada pelo projeto.
.venv/bin/python Projetos/simular.py run neblina_1

# Referência offline explícita: atmosfera padrão sem vento, não o voo real.
.venv/bin/python Projetos/simular.py run neblina_1 --reference-atmosphere --no-report
```

Os resultados ficam em `Projetos/<foguete>/Resultados/<run>/plots/vibracao/`.
A galeria principal tem um link para a análise estrutural. Não são necessárias
pastas de projeto adicionais, GUI, compiladores ou um solver externo.

Esta primeira versão liga a extensão ao comando determinístico `run`.
Campanhas Monte Carlo e `postprocess` de arquivos antigos não recalculam a
estrutura. Para produzir a extensão, execute um novo `run` com as entradas
estruturais presentes; o arquivo antigo de trajetória não contém todas as
resultantes aerodinâmicas necessárias. Ausência de configuração ou
`enabled: false` desativa a extensão. Erros são propagados e a run recebe
`FAILED`; não há substituição silenciosa de um modelo estrutural inválido.

## Entradas por foguete

| Campo | Significado e unidade |
| --- | --- |
| `schema_version` | Inteiro `1`, contrato desta configuração |
| `enabled` | Booleano; habilita a extensão |
| `data_status` | `DEMONSTRATION`, `ESTIMATED` ou `MEASURED`, referente às **entradas**, não à validação do resultado |
| `provenance` | Origem das propriedades e limitações; não deixar em branco |
| `model.boundary` | `free_free`, foguete livre após sair da rampa |
| `model.elements` | 8 a 128 divisões iniciais da viga |
| `model.modes` | 1 a 6 modos elásticos por plano; dois planos isotrópicos equivalentes |
| `model.damping_ratio` | Razão modal adimensional, entre 0 e 1; escalar ou lista por modo |
| `model.sections` | Seções contíguas cobrindo frações longitudinais de 0 a 1 |
| `start_fraction`, `end_fraction` | Fração do comprimento, desde o nariz em direção à cauda |
| `young_modulus_pa` | Módulo de Young isotrópico equivalente, Pa |
| `wall_thickness_m` | Espessura do tubo equivalente, m |
| `outer_diameter_m` | Opcional; diâmetro externo da seção, m; padrão: diâmetro de referência |
| `model.point_masses` | Lista opcional de `{station_m, mass_kg, name}` |
| `response.samples_per_period` | 16 a 100 amostras por período do modo mais rápido, para integração; padrão: 24 |

Para componentes localizados, `station_m` é sempre a distância desde o nariz.
A massa pontual deve **já fazer parte da massa total do RocketPy**. A extensão
subtrai sua soma e distribui uniformemente o restante. Não a acrescenta uma
segunda vez. Este modelo simplificado não identifica automaticamente a
distribuição real de massa a partir do CG e das inércias agregadas.

Uma seção pode representar o tubo equivalente de um trecho. Juntas são
perfeitamente rígidas nesta versão; separar seções não introduz uma mola no
acoplador. Módulo isotrópico de um tubo equivalente não representa todas as
propriedades de um laminado. A espessura determina rigidez, não uma segunda
estimativa de massa: o orçamento de massa continua vindo do RocketPy.

## Equações e mecanismos

O núcleo em `analysis/vibration.py` monta elementos de viga Euler–Bernoulli
com interpolação Hermite cúbica, dois graus de liberdade por nó: deslocamento
transversal e inclinação. Usa matriz de massa consistente e rigidez de flexão
`EI`, com `I = π (Do⁴ − Di⁴) / 64`. `I` é segundo momento de **área**, em m⁴;
não é a inércia de massa em kg m² configurada no RocketPy.

Resolve `K φ = ω² M φ`, normaliza `Φᵀ M Φ = I` e exclui os modos de translação
e rotação rígidas. Frequência natural não amortecida é `fn = ω / (2π)`.
O refinamento automático duplica as divisões e registra a diferença relativa
por modo. Frequências instantâneas versus tempo são problemas independentes
de massa congelada; não simulam dinâmica elástica com perda de massa.

Na costa, a massa e os modos ficam congelados. Em cada plano resolve:

```
q'' + 2 ζ ω q' + ω² q = Φᵀ F(t)
w(s,t) = N(s) Φ q(t)
```

`scipy.signal.lsim` integra a entrada linear por partes em grade uniforme.
A condição inicial é equilíbrio elástico com a carga do início da janela,
com velocidade modal zero. Não herda vibração da queima. A janela termina no
apogeu, fim da integração ou disparo de recuperação, o que ocorrer primeiro.

As resultantes públicas `R1`, `R2`, `M1`, `M2` vêm do RocketPy. Os momentos
usados pelo integrador são referidos ao centro de massa seco (CDM). Seja
`Δs = sCP − sCDM`, com `s` crescendo do nariz à cauda, oposto ao eixo corporal
e3. A força em CP é complementada por um binário em CDM:

```
Plano x: Fx = R1; binário conjugado a dwx/ds = −M2 − Δs R1
Plano y: Fy = R2; binário conjugado a dwy/ds = +M1 − Δs R2
```

Isso preserva força e momento aerodinâmicos totais. Não identifica a
verdadeira distribuição de pressão sobre o foguete. Diferentes distribuições
com as mesmas resultantes podem excitar modos diferentes. A aproximação e a
referência dos momentos foram verificadas na implementação instalada do
RocketPy, em `simulation/flight.py`, versão registrada na run.

A projeção modal exclui os movimentos rígidos. A extensão não soma novamente
as acelerações translacionais ou angulares do voo como cargas impostas.
Também não realimenta a trajetória: a solução original permanece intacta.

## O que os resultados significam

| Saída | Interpretação |
| --- | --- |
| `01_modos.*` | Formas relativas e frequências após a queima |
| `02_frequencias_voo.*` | Efeito da massa, usando modelos instantâneos independentes |
| `03_resposta_harmonica.*` | Deslocamento elástico por força senoidal unitária na cauda; mm/N |
| `04_resposta_costa.*` | Flexão em cinco estações, dois planos, mm; amplitude condicional |
| `05_cargas.*` | Resultantes aerodinâmicas utilizadas |
| `modos.gif` | Forma dos modos com amplitude arbitrária de ±6% do comprimento |
| `modos.csv`, `frequencias.csv` | Valores sem arredondar; formas normalizadas pela massa |
| `fonte_*.csv` | Amostras originais de cada resultante, sem reamostragem |
| `cargas_interpoladas_costa.csv` | União das grades e extremos da janela, interpolação linear |
| `resposta_condicional.csv` | Séries temporais de flexão em mm |
| `metadata.json` | Hipóteses, estado de validação, massa, CG equivalente versus RocketPy, cadência, convergência, versões e hash da configuração |

As figuras estáticas têm PNG 300 dpi, SVG e PDF. A animação usa a mesma fase
visual para todos os modos; sua velocidade de exibição **não é o tempo
físico**. Ela não representa amplitude prevista nem reprodução do voo.
Frequências naturais não demonstram que uma ressonância ocorreu.

O RocketPy fornece cargas aerodinâmicas de corpo rígido na resolução do voo;
não fornece automaticamente um espectro de vibração do motor ou buffeting.
A grade fina de integração modal não acrescenta essas informações. O relatório
registra o maior intervalo da fonte e a escala `1/(2 Δtmax)`, um diagnóstico
conservador de cadência, não uma banda certificada de amostras irregulares.
A amplitude calculada é **condicional às cargas resolvidas e às hipóteses
estruturais**, nunca uma previsão completa da vibração medida.

Não estão representados torção, modos locais das aletas, cascas, juntas
flexíveis, cisalhamento, inércia rotacional, slosh, efeito giroscópico,
compressão axial, flutter, acústica, vibração do motor ou choque de recuperação.
Deslocamentos grandes também exigem outro modelo; a teoria usada é linear.

## Dados reais e próximos aumentos de fidelidade

Para substituir os valores fictícios, registrar material/laminado, espessuras,
massas e posições de componentes, rigidez dos acopladores e condições de
montagem. Amortecimento pede fonte experimental ou hipótese com faixa de
incerteza. Não se deve ajustar E para compensar um erro de massa ou de junta
sem identificar essa ambiguidade.

O log exportado disponível do Neblina 1 contém amostras no trecho marcado
`DADOS DE VÔO` separadas por cerca de 180–190 ms. Isso limita a análise desse
arquivo a poucos hertz; não comprova a taxa interna do acelerômetro. Precisamos
do registro de alta taxa, taxa efetiva, eixos, faixa, filtro, saturação,
sincronização e posição/montagem de cada sensor para investigar modos de
maior frequência. Interpolar o log não recupera vibração perdida.

A validação deve separar movimento rígido, vibração estrutural, vibração de
motor e montagem do sensor. Um pico espectral sozinho não identifica um modo.
Comparar bandas por fase de voo, frequências, formas observáveis e incertezas;
quando possível, acrescentar ensaio modal ou decaimento livre instrumentado.

A direção do gêmeo digital mantém poucos lugares para trabalhar:

- `Projetos/<foguete>/config/`: propriedades, condições e origem dos dados.
- `Projetos/<foguete>/Dados/`: medições brutas preservadas e seus metadados.
- `Projetos/<foguete>/Resultados/<run>/`: previsões, comparações e limitações.
- `Solvers/antares_fd/`: cálculos compartilhados e verificações científicas.

Aumentos de fidelidade devem responder a uma pergunta verificável: recuperação
com cargas de abertura, Pitot calibrado para velocidade relativa ao ar,
arrasto do tail cone confrontado com pressão e costa medidas, identificação
estrutural, e só então acoplamentos que os dados justifiquem. Cada resultado
precisa de versão, incerteza, rastreabilidade e evidência de validação.

## Testes e referências

`unit/test_vibration.py` compara modos com raízes analíticas da viga uniforme
livre–livre, fechamento de massa/trabalho virtual, escalas de E e massa,
refinamento, reciprocidade da FRF, resposta nula/estática e resposta harmônica.
`integration/test_vibration_flight.py` usa um voo RocketPy offline real,
verifica repetição exata da resposta, preservação da solução rígida e
seleção explícita/arquivamento da atmosfera de referência. Os testes
unitários fazem parte da rotina `Solvers/Testes/verificar.py --perfil rapido`.
O perfil `--perfil cientifico` inclui também a integração de vibração com
RocketPy e a verificação de repetibilidade do voo.

Referências: [API Flight do RocketPy](https://docs.rocketpy.org/en/latest/reference/classes/Flight.html),
[SciPy lsim](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.lsim.html),
[NASA: modos normais de veículos lançadores](https://ntrs.nasa.gov/citations/19680012806).
O uso dessas referências não implica certificação pela NASA ou validação do
modelo estrutural real do Neblina 1.
