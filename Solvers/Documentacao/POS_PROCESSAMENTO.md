# Pós-processamento automático

Os comandos de voo determinístico, referência, replay e Monte Carlo geram
uma galeria de figuras ao terminar. Não há GUI nem serviço adicional.
O pós-processador usa os dados da execução e funciona sem rede.

O comando `run` também gera uma [análise de flexão](VIBRACOES.md) quando há
`config/vibration.yaml` habilitado, com galeria em `plots/vibracao/` e animação
dos modos. A configuração estrutural e suas hipóteses acompanham a run.

```bash
.venv/bin/python Projetos/simular.py run neblina_1
.venv/bin/python Projetos/simular.py run neblina_1 --scenario ballistic --no-report
.venv/bin/python Projetos/simular.py mc neblina_1 --samples 100 --workers 1
.venv/bin/python Projetos/simular.py mc neblina_1 --samples 100 --workers 1 --scenarios nominal,ballistic
```

`--no-report` desativa apenas o relatório PDF consolidado; as figuras continuam
sendo produzidas. As opções físicas e os dados atmosféricos exigidos pelo voo
continuam sendo os configurados no projeto. O pós-processamento não corrige nem
preenche entradas incompletas de um foguete.

## Onde encontrar os arquivos

Para um voo, abra `Projetos/<foguete>/Resultados/<execucao>/plots/index.html`
no navegador. A página é local, sem JavaScript, mapas externos ou internet.

Dentro de `plots/`:

| Arquivo | Uso |
| --- | --- |
| `index.html` | Navegar pelas figuras, explicações e downloads |
| `*.png` | Imagens a 300 dpi, adequadas para apresentações e documentos |
| `*.svg` | Figuras vetoriais editáveis |
| `*.pdf` | Figuras vetoriais individuais para relatórios e LaTeX |
| `LEGENDAS.md` | Legendas técnicas prontas para adaptar ao relatório |
| `manifest.json` | Estado de cada figura, arquivos e motivos de indisponibilidade |
| `eventos.csv` | Instantes e valores dos eventos canônicos do voo |
| `series.csv` | Séries usadas para desenhar as figuras |
| `flight_data.json` | Métricas, séries e atmosfera fornecidas ao pós-processador |

Os arquivos canônicos de resultados, as entradas congeladas e a atmosfera
arquivada permanecem na pasta da execução. O JSON da galeria registra amostras
para visualização; não substitui as entradas nem a solução integral do RocketPy.

Em Monte Carlo, cada cenário tem sua galeria em
`scenarios/<cenario>/plots/index.html`. A galeria em `plots/index.html` na raiz
da campanha compara os cenários e informa os caminhos das galerias individuais.
Tabelas de resultados, falhas, correlações e diferenças acompanham os gráficos
quando seus dados estão disponíveis.

## Figuras de voo

| Figura | Interpretação |
| --- | --- |
| Visão geral | Altura, velocidade, velocidade vertical, Mach, pressão dinâmica e aceleração durante todo o voo |
| Trajetória 3D e projeções | Trajetória com cor por tempo, plano do solo e vistas laterais, com marcos de voo |
| Cronologia | Instantes, alturas e separação entre comando e abertura da recuperação |
| Propulsão | Empuxo, empuxo/peso, massa e impulso acumulado |
| Subida | Detalhe cinemático da propulsão e costa, com picos e eventos |
| Cargas aerodinâmicas | Max-Q e indicador Q·α |
| Estabilidade | Evolução de CG, CP e margem estática, incluindo valores negativos |
| Descida | Altura e velocidade vertical assinada, com eventos de recuperação |
| Fases do voo | Altura versus velocidade vertical, envelope Mach–q e taxa angular |
| Atmosfera | Vento, componentes U/V, direção, densidade e velocidade do som |
| Termodinâmica | Temperatura e pressão do perfil efetivamente arquivado |
| Atitude | Ângulo de ataque e módulo da taxa angular após saída da rampa |

As posições locais usam leste e norte positivos. AGL significa altura relativa
à elevação da rampa; ASL é a altitude do modelo atmosférico. A conversão usada
nas figuras é `AGL = ASL − elevação da rampa`. Ela não implica uma correção
geodésica entre datums diferentes.

O vento mostra a direção **para onde** o ar se move: azimute a partir do norte,
no sentido horário. Não é a direção meteorológica de origem. Em calmaria, a
direção não é desenhada. O desenho interrompe a linha ao cruzar 0°/360°.

O CP é avaliado no Mach de cada instante. O gráfico de estabilidade distingue
a margem de referência em Mach zero, exposta pelo RocketPy como `static_margin`,
da margem no Mach do voo. Posições de CG/CP, diâmetro e orientação permitem
conferir essa última pelo quociente entre a distância orientada e o diâmetro.
Os valores de altitude, pressão dinâmica e velocidade na abertura de um
paraquedas são amostrados no instante de abertura, após o atraso configurado.

Na versão 1.1, a extração corrigiu o uso de tempo como argumento de CP e a
repetição dos valores de comando nos eventos de abertura. Perfis antigos sem
a referência de CP não permitem aprovar esse gráfico; é necessário executar
novamente o voo. As equações e os parâmetros físicos do integrador não mudaram.

## Figuras Monte Carlo e comparação de cenários

- Histogramas com P05/P50/P95 e contagens válidas por grandeza.
- Distribuições acumuladas empíricas (ECDF), com unidades em painéis separados.
- Pousos no plano leste–norte e elipses da análise canônica, quando aplicáveis.
- Densidade espacial empírica em vistas 2D e 3D quando há dados suficientes.
- Histórico de convergência por checkpoint, quando registrado.
- Sensibilidade por associação de Spearman, quando calculável.
- Matriz de correlações entre saídas, com tabela de contagens válidas por par.
- Fração de casos que atende aos requisitos explicitamente configurados.
- Comparação das medianas e faixas P05–P95 dos cenários.
- Diferenças por realização em relação ao nominal, ou ao primeiro cenário
  disponível: os resultados são alinhados por `case_id`, independentemente
  da ordem das linhas. IDs sem par não são preenchidos.

O modo compacto do Monte Carlo conserva métricas escalares, não séries de todos
os voos. Por isso não se desenham trajetórias 3D individuais fictícias. A vista
3D da densidade de pouso representa **densidade por área**, não altura do foguete.
Para obter uma trajetória completa de uma configuração, execute seu voo
determinístico. Um Monte Carlo com um único caso pode verificar o fluxo de
software, mas não caracteriza dispersão ou convergência.

Os gráficos são gerados no final de cada cenário. As verificações intermediárias
de convergência da campanha oficial atualizam as tabelas sem redesenhar toda a
galeria em cada lote. O pós-processamento usa um processo e fecha as figuras
após exportação, evitando acumular centenas de objetos gráficos na memória.

## Redesenhar sem repetir a simulação

```bash
.venv/bin/python Projetos/simular.py postprocess \
  Projetos/neblina_1/Resultados/<execucao> \
  --output Projetos/neblina_1/Resultados/<nova_pasta>
```

O destino precisa ser uma pasta nova. Os arquivos da origem e seus hashes
permanecem intactos. A rotina usa `plots/flight_data.json` para voos e as tabelas
Parquet para campanhas. Voos anteriores à introdução da rotina não possuem
esse JSON e não podem ser redesenhados por esse comando. Campanhas antigas
com tabelas canônicas podem ser processadas. Não são consultadas APIs
meteorológicas nem chamados integradores durante o redesenho.

A CLI exige que a nova pasta pertença a `Projetos/<foguete>/Resultados/` do
mesmo projeto da origem. Assim, os gráficos redesenhados também ficam dentro
de uma run do foguete correspondente, sem dispersar saídas pelo repositório.

## Limites científicos e falhas

As imagens identificam a origem simulada e a execução. Curvas conectam amostras
interpoladas; máximos amostrados podem diferir dos extremos calculados pelo
integrador. Os eventos CSV preservam os registros canônicos. Resultados de
referência/replay continuam rotulados como referência de modelo, sem assumir
validação experimental.

A aceleração inercial não é a força específica de um acelerômetro. O indicador
Q·α não é momento fletor estrutural. Picos de desaceleração de abertura dependem
do modelo numérico de recuperação. As figuras não estabelecem um limite
universal de margem estática, velocidade segura de impacto ou carga estrutural.

P05–P95 é uma faixa de dispersão empírica, não um intervalo de confiança da
mediana. Elipses gaussianas não garantem contenção de uma população arbitrária.
As falhas de execução são contadas e divulgadas; os casos exportados podem
ser uma amostra enviesada. Correlação não demonstra causalidade ou precisão
do modelo em relação ao voo real.

Dados insuficientes deixam a figura `NOT_AVAILABLE`, com explicação no índice.
Erro de desenho/exportação registra `FAILED` e propaga a exceção; o programa
não declara sucesso completo ocultando a falha. Figuras de voo entram nos
hashes da execução/referência. As tabelas estatísticas canônicas continuam
sendo a fonte dos gráficos Monte Carlo.

Os métodos atmosféricos independentes e seu benchmark mantêm seus próprios
exportadores. Esta rotina não modifica MAGI nem cria dependência da aplicação
de voo nos projetos atmosféricos independentes.

## Verificar a rotina

```bash
.venv/bin/python Solvers/Testes/verificar.py --perfil completo
```

Os testes verificam eventos sem invenção, alinhamento de IDs, amostras vazias,
tratamento de falhas e fechamento de figuras. A integração executa um foguete
de referência offline, exporta os três formatos, confere métricas e hashes e
redesenha as figuras com os integradores bloqueados. Outro ensaio usa uma
população artificial explicitamente identificada para testar densidade 3D,
elipses e diferenças de cenários; não representa um voo real da equipe.
