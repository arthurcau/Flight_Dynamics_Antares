# Estratégia de simulações da Antares para a próxima LASC

Data da análise: 2026-11-22. Referências de avaliação: critérios LASC 2025
e explicação pública do prêmio de 2026, fornecidos pelo usuário.
Os pesos e bônus da próxima edição ainda precisam de confirmação.

**Objetivo:** produzir evidência de que a simulação descreve o foguete construído,
orienta decisões de engenharia e prevê resultados dentro de incertezas justificadas.
A evolução do software deve servir a esse objetivo.

## 1. Evidências disponíveis e limite desta análise

Foram examinados o código e os arquivos atuais de configuração, os documentos
de reconstrução do Neblina 1, artefatos de uma campanha Monte Carlo e o notebook
histórico `rocketPy_neblina.ipynb`, recuperado do commit `dff5723`.
O notebook foi lido sem executar suas células.

A consulta web recuperou a página histórica do repositório da Airumã e a
identificação de `RocketpyAiruma git.ipynb`. O download direto retornou HTTP 404
em 2026-11-22. O serviço de consulta encontrou respostas antigas do arquivo,
mas recusou entregá-las devido ao limite de tamanho. Não foi possível ler
suas células. As buscas locais e no histórico Git não encontraram uma cópia
identificada como Airumã; as buscas no Drive conectado também não localizaram
esse notebook. Isso não exclui uma cópia com outro nome ou fora desses locais.

Portanto, esta é uma **análise documental do trabalho vencedor e uma avaliação
do estado da Antares**. Uma revisão do algoritmo da Airumã, célula por célula,
continua dependente do arquivo original. Não se atribui a eles código que não
foi examinado, nem se presume que a implementação atual da Antares descenda
diretamente daquele notebook.

Fontes externas consultadas:

- [Repositório histórico da Airumã](https://github.com/ClaraGuerreiroo/Mission03-Airuma-Rocketpy).
- [Notebook identificado na página histórica](https://github.com/ClaraGuerreiroo/Mission03-Airuma-Rocketpy/blob/main/RocketpyAiruma%20git.ipynb).
- [Explicação do prêmio pela RocketPy](https://www.linkedin.com/posts/rocketpy_rocketpy-lasc2026-rocketry-activity-7505321974676643840-Xrfc).
- [Relato da AIAA sobre a Airumã na IREC](https://aerospaceamerica.aiaa.org/institute/aiaa-supports-the-next-generation-of-rocket-engineers-at-irec/),
  publicado em 2026-08-07; é uma fonte sobre o projeto físico, não sobre as células do notebook.
- [Documentação oficial da LASC](https://www.lasc.space/documentation), cuja página
  consultada apresenta a documentação de 2026.

O texto da RocketPy e a captura dos critérios de 2025 também foram fornecidos
diretamente pelo usuário. Não foi obtida a ficha individual de avaliação da
Antares; este documento não estima sua nota por critério.

## 2. O que o trabalho vencedor demonstra

Segundo a publicação da própria RocketPy, a Airumã apresentou:

- Modelo de grão Finocyl, diagnóstico de Kn e regressão de queima, com comparação
  contra dois canais de dados de ensaio estático.
- Monte Carlo de 200 execuções com verificação de convergência.
- Instrumentação embarcada e dados de voo aceitos para o bônus de validação.
- Decisões de projeto vinculadas a resultados específicos da simulação.

Esses são fatos documentados pela avaliação, não uma auditoria independente de
seus algoritmos. Dois canais do mesmo ensaio ajudam a confrontar medições, mas
não equivalem a dois experimentos independentes. O formato Jupyter aparece no
repositório; não há evidência de que o formato, isoladamente, tenha determinado
a classificação.

Uma segunda fonte, a AIAA, relata desvios de 0,76% no impulso total e 3,20%
no pico de empuxo em ensaio estático. Também associa a escolha do perfil de
empuxo à saída segura da rampa e à manutenção do voo propulsado abaixo do regime
transônico. São resultados relatados sobre propulsão; não são erros de apogeu
nem comprovam a precisão de todas as fases do voo. A análise presente não
reprocessou os dados brutos desses ensaios. [Fonte AIAA](https://aerospaceamerica.aiaa.org/institute/aiaa-supports-the-next-generation-of-rocket-engineers-at-irec/).

A lição aplicável à Antares é construir uma cadeia rastreável:

**pergunta de engenharia → entradas medidas → modelo → verificação → incertezas
→ comparação de alternativas → decisão → confronto com experimento/voo.**

O benefício de uma melhoria deve aparecer nessa cadeia. Por exemplo, melhorar
a previsão de saída da rampa precisa ajudar a escolher uma configuração ou
uma condição operacional, com limites e evidências apresentados.

## 3. Traduzir a avaliação em entregáveis

O material de 2025 destaca profundidade de uso do RocketPy, inovação, integração
com o projeto e clareza/fidelidade das entradas. Menciona também bônus por uma
contribuição válida ao GitHub do RocketPy até 7 de novembro. Esse prazo e esse
bônus são históricos; não devem ser presumidos para a próxima edição.

O texto de 2026 apresenta a seguinte composição:

| Critério | Pontos-base | Evidência que a Antares deve preparar |
| --- | ---: | --- |
| Abrangência da simulação | 250 | Veículo real, motor, aerodinâmica, recuperação, atmosfera, lançamento e eventos coerentes |
| Análise estocástica com ferramentas RocketPy | 125 | Distribuições justificadas, população rastreável, convergência por saída e tratamento de falhas |
| Decisões apoiadas em simulação | 125 | Alternativas comparáveis, critérios de escolha, resultado e decisão registrada |
| Comunicação e qualidade dos dados | 300 | Gráficos interpretáveis, fontes, unidades, incertezas e entradas compatíveis com o foguete apresentado |
| Postura da equipe | 100 | Capacidade de explicar hipóteses, reproduzir resultados e reconhecer limitações |
| Apogeu simulado versus observado | 100 | Previsão identificada antes do voo e medição com referência e incerteza conhecidas |
| Total | 1000 | Conjunto coerente de evidências |

Em 2026, o multiplicador de 1,25 foi aplicado a voos validados com dados de IMU,
com entrega antes da cerimônia. A aprovação depende da organização; possuir uma
IMU, por si só, não comprova elegibilidade. A Antares deve confirmar previamente
o formato aceito, os canais exigidos e os prazos da próxima edição.

A pontuação publicada da Airumã foi 1249,4/1250, próxima ao teto histórico.
Se o mesmo sistema continuar, superar tecnicamente outra equipe pode resultar
em empate de pontuação. Não é possível prometer primeiro lugar pela adição de
funcionalidades nem prever o que a concorrente desenvolverá.

## 4. Estado concreto da Antares

| Área | Evidência atual | Lacuna para uma entrega competitiva |
| --- | --- | --- |
| Simulação nominal e falhas | Construtores compartilhados, cenários, métricas e arquivos por execução | Demonstrar que as entradas representam a configuração efetivamente construída |
| Monte Carlo | Amostras reproduzíveis, retomada, estatísticas, dispersão, sensibilidade e análise de cenários pareados | Sustentar as distribuições e dependências com medições; publicar convergência adequada às métricas escolhidas |
| Atmosfera | MAGI separado; métodos independentes e benchmark com limitações declaradas | Validar no local e horário do voo, incluindo cobertura até a rampa e vento na recuperação |
| Dados de voo | Leitura, auditoria, segmentação e APIs de resíduos | Resolver calibração, referenciais, tempo e observabilidade antes de alegar precisão |
| Apresentação | Figuras e relatórios automáticos já implementados | Organizar uma narrativa curta, com decisões e resultados principais facilmente encontráveis |
| Neblina 2 | Hipóteses de configuração e inventário de componentes | Completar massas, posições, inércias, curva do motor e dados do projeto real |

### 4.1 Incertezas ainda não medidas

Em [uncertainties.yaml](../../Projetos/neblina_1/config/uncertainties.yaml),
diversos parâmetros estão explicitamente classificados como `LEGACY_ASSUMPTION`.
Exemplos: dispersão de massa, multiplicadores de arrasto e condições da rampa.
Executar mais amostras dessas hipóteses melhora a estimativa numérica do modelo
assumido, mas não demonstra que a dispersão represente o foguete real.

O [amostrador](../antares_fd/simulation/uncertainty.py) oferece distribuições
escalares e mantém `correlation_group` como metadado; esse campo não implementa
uma distribuição conjunta. Dependências físicas relevantes precisam de um
método próprio e validado. Impulso, duração de queima, consumo de massa e curva
de empuxo não devem receber perturbações independentes sem justificativa.

Para propriedades fixas mal conhecidas, também é necessário distinguir erro de
medição e desconhecimento do modelo de variabilidade entre montagens ou voos.
Repetir a pesagem da mesma montagem caracteriza a medição; não caracteriza,
sozinho, uma população de montagens diferentes.

### 4.2 Conclusão de execução e convergência são evidências diferentes

Foi examinado o artefato local da campanha
`20261117T205137.340716Z_neblina_1_42`. Seu manifesto registra perfil `debug`
e 100 casos; o resumo registra execução completa, mas convergência das métricas
e do ranking de sensibilidade ainda falsa. Isso serve como evidência de
funcionamento da campanha, não como demonstração de convergência científica.
Não se generaliza essa constatação a todas as campanhas existentes.

O número de execuções deve atender às saídas: apogeu, saída da rampa, deriva,
velocidade de toque e probabilidades de violação podem exigir amostras distintas.
Uma média estável não assegura percentis extremos ou riscos raros bem estimados.
Falha numérica, falha física imposta e probabilidade real de falha de um componente
também precisam permanecer separadas.

### 4.3 Reconstrução do Neblina 1

O [relatório de reconstrução](Referencias/Neblina1_Postflight_Reconstruction.md)
registra ausência de coordenadas GPS válidas, calibração e orientação dos sensores
não documentadas, saltos do relógio e possíveis saturações. O
[registro de variantes](../../Projetos/neblina_1/reconstruction/model_variants.yaml)
mantém separadas configuração pré-voo, configuração voada e referência atual.

Não há base nesse conjunto para transformar o pico barométrico registrado em
validação completa de trajetória, atitude ou previsão pré-voo. Ajustar parâmetros
até coincidir com esse pico também não demonstraria capacidade preditiva.

Nos YAML atuais, o lançamento está marcado como planejado às 10h30 e o alvo
atmosférico MAGI está às 15h00 locais. Essa configuração deve ser conciliada com
registros reais antes de uma comparação histórica. Não se modifica retrospectivamente
uma previsão congelada para fazê-la parecer mais precisa.

### 4.4 Neblina 2 e fontes formais

O [inventário do Neblina 2](../../Projetos/neblina_2/config/components.yaml) ainda
é parcial, e sua [curva de empuxo](../../Projetos/neblina_2/config/motor.yaml)
está pendente. As mudanças solicitadas são perguntas de projeto a estudar;
não são melhorias de desempenho já demonstradas.

O [registro de requisitos](../../Projetos/neblina_1/config/requirements.yaml)
cita referências como `LASC 2027 Section 4.2` e revisões que não foram conferidas
contra um documento oficial nesta análise. Cada requisito deve receber documento,
edição e seção verificáveis antes de integrar a submissão. Um limite adotado pela
equipe deve ser identificado como requisito interno, sem atribuição normativa
não comprovada.

## 5. Prioridades recomendadas

| Prioridade | Trabalho | Condição de conclusão |
| --- | --- | --- |
| P0 | Confirmar regulamento, formato de avaliação e bônus da edição-alvo | Matriz de critérios, entregáveis, responsáveis e prazos aprovada pela equipe |
| P0 | Definir o foguete real e as fontes das entradas | Geometria, massa, CG, inércia, motor, recuperação e rampa identificados por configuração |
| P0 | Planejar instrumentação e entrega pós-voo | Canais, calibração, referenciais, relógio, armazenamento e procedimento de recuperação testados |
| P1 | Confrontar os subsistemas com dados | Ensaios de propulsão e recuperação, metrologia e avaliação de incerteza documentados |
| P1 | Demonstrar decisões do Neblina 2 | Alternativas avaliadas com condições comparáveis e decisão quantitativamente justificada |
| P1 | Produzir apresentação reproduzível | Notebook executável do início ao fim e exportação HTML legível sem rede |
| P2 | Diferencial atmosférico validado | Experimento no local/horário pertinente, observações e impacto nas decisões de voo |
| P2 | Aprimorar métodos estatísticos e otimização | Método escolhido para uma pergunta concreta, com ganho demonstrado sobre a referência |

Instrumentação tem dependência de hardware e ensaios; precisa começar cedo.
Software de comparação e notebook podem avançar paralelamente, sem apresentar
dados ainda não coletados como resultados.

### 5.1 Decisões que o Neblina 2 pode tornar demonstráveis

| Pergunta | Comparação proposta | Resultados relevantes |
| --- | --- | --- |
| Onde posicionar payload e eletrônica? | Configurações viáveis com propriedades de massa recalculadas | CG, inércias, margem de estabilidade ao longo do voo e efeito na dispersão |
| Qual configuração de motor atende à missão? | Curvas coerentes com o projeto e os ensaios reais | Saída da rampa, aceleração, Mach, pressão dinâmica e apogeu |
| Qual estratégia de recuperação escolher? | Alternativas nominais e modos de falha, usando os mesmos casos quando aplicável | Deriva, velocidade/energia de toque, condições de abertura e área de recuperação |
| Qual condição de lançamento aceitar? | Inclinação, azimute e janelas meteorológicas sob restrições do campo | Probabilidade de atender à missão e dispersão geográfica |
| Onde investir em novas medições? | Sensibilidade e identificação das maiores fontes de incerteza | Redução demonstrável da incerteza de uma decisão |

Cada estudo deve registrar hipótese, entradas e fontes, alternativas, métricas,
restrições, resultados, justificativa da decisão e condição que exigiria revisão.
Sensibilidade estatística, isoladamente, não comprova causalidade.

### 5.2 Como preparar validação útil

Planejar com aviônica, propulsão, recuperação e operações os dados necessários:

- Pressão bruta e temperatura dos barômetros, com calibração e referência vertical.
- Acelerômetros e giroscópios com escala, bias, orientação, faixa e filtragem documentados.
- Coordenadas e qualidade da solução GNSS, quando disponíveis, preservando a distinção entre datum horizontal e vertical.
- Relógio monotônico, vínculo com UTC e registros identificáveis dos eventos de voo.
- Massa, configuração final, motor instalado e condições reais da rampa.
- Arquivo bruto recuperável e ferramenta de inspeção pronta antes da competição.

Escolher faixas e taxas de aquisição a partir dos fenômenos previstos e de
ensaios do sistema de medição. Não substituir dados saturados, perdidos ou
indisponíveis por uma reconstrução sem hipóteses e incerteza declaradas.

Separar três produtos: previsão anterior ao voo, reconstrução das condições
efetivamente voadas e modelo ajustado depois do voo. Reservar observações ou
ensaios independentes para avaliar ajustes; um mesmo dado usado no ajuste não
deve ser apresentado como validação independente.

## 6. Papel do notebook

Recomendação: um notebook de análise por foguete, por exemplo
`Projetos/neblina_2/analise.ipynb`, chamando os módulos existentes em `Solvers/`.
Os parâmetros físicos permanecem em `config/` e os resultados em `Resultados/`.
Essa proposta não exige GUI nem novos níveis de diretórios.

O notebook deve apresentar:

1. Missão, configuração analisada e perguntas de engenharia.
2. Origem das entradas e desenho do foguete, CG/CP e propriedades de massa.
3. Verificações de propulsão, aerodinâmica, recuperação e atmosfera.
4. Voo nominal, eventos e limites relevantes.
5. Incertezas, convergência, sensibilidade, dispersão e falhas.
6. Comparação de alternativas e decisões justificadas.
7. Comparação com ensaios e voo, quando suportada pelos dados.
8. Limitações, identificação da execução e conclusões operacionais.

No notebook histórico do Neblina foram encontrados gráficos RocketPy, três
configurações de recuperação e uma varredura de apogeu por massa. Há também
parâmetros físicos nas células, caminhos externos e uma célula que limpa os
paraquedas depois de adicioná-los. Executar todas as células naquela ordem
altera a configuração que o leitor poderia esperar dos títulos.

A nova apresentação deve construir objetos novos a cada execução, passar pelo
mesmo núcleo usado na CLI e identificar os artefatos carregados. A sequência
"reiniciar kernel e executar tudo" deve produzir resultados coerentes. Não se
deve duplicar o motor físico dentro do notebook nem depender de execução manual
fora de ordem.

### Figuras principais

| Figura | Pergunta que deve responder |
| --- | --- |
| Entrada experimental e modelo, com resíduos | O modelo descreve o ensaio dentro dos limites de medição? |
| CG, CP e estabilidade ao longo do voo | A configuração mantém as margens adotadas nas fases relevantes? |
| Altitude, velocidade, aceleração e eventos | O voo previsto é coerente e atende à missão? |
| Atmosfera e diferenças observacionais | Qual condição foi usada e quão bem é conhecida? |
| Convergência por saída e sensibilidade | A amostra sustenta a conclusão e quais entradas mais a influenciam? |
| Pontos de queda e contornos de contenção | Onde o foguete pode cair sob as hipóteses simuladas? |
| Alternativas de projeto | Qual escolha oferece o compromisso mais adequado? |
| Previsão e observação, com resíduos e incerteza | O que foi previsto corretamente e o que permanece sem explicação? |

Cada figura deve identificar caso/configuração, unidade, referência AGL/MSL,
evento temporal, fonte e principal conclusão. Um intervalo de resultados do
Monte Carlo não deve ser confundido com intervalo de confiança de sua estimativa.
Uma elipse gaussiana deve vir acompanhada dos pontos e das limitações da hipótese.

Gráficos 3D servem à orientação espacial; vistas 2D, séries e tabelas são
necessárias para comparações quantitativas. Preservar PNG/SVG/PDF para submissão
e HTML com recursos incorporados para apresentação sem internet.

## 7. Diferenciais defensáveis para o próximo ciclo

Não é possível saber como a Airumã evoluirá. A própria publicação de 2026 relata
que várias equipes já apresentavam controladores, integrações OpenRocket,
dispersão georreferenciada e automação meteorológica. Esses recursos não devem
ser tratados como novidade exclusiva da Antares.

Três linhas de evolução têm relação direta com as lacunas examinadas:

1. **Previsão validada de ponta a ponta.** Entradas medidas, previsões congeladas,
   ensaios e voo observável, preservando a separação entre ajuste e validação.
2. **Projeto robusto do Neblina 2.** Comparações que expliquem decisões reais de
   distribuição de massa, propulsão, recuperação e condições de lançamento.
3. **Atmosfera com impacto demonstrado.** MAGI e poucos métodos independentes
   confrontados com observações pertinentes, mostrando consequências para
   apogeu, deriva e decisões operacionais.

O caso atmosférico de Campinas existente no repositório é demonstração de
software. Conforme o [status](../Modelos/STATUS.md), usa uma faixa comum de
1000–11000 m MSL e foguete hipotético; não valida a atmosfera desde a rampa real
de Iacanga. Diferença entre modelos também não mede, sozinha, erro meteorológico.
O MAGI permanece um projeto separado: a comparação consome suas saídas.

A expansão para muitos provedores, solvers regionais pesados ou interfaces deve
aguardar uma pergunta que justifique seu custo. Um estudo pequeno, reproduzível
e experimentalmente confrontado deve preceder uma ampliação de escopo.

## 8. Próximos entregáveis verificáveis

1. Recuperar o notebook original da Airumã, caso o usuário ainda possua a cópia.
2. Confirmar a rubrica da edição-alvo e obter a ficha individual da Antares.
3. Fechar o inventário de dados do Neblina 2 e suas fontes, incluindo o arquivo OpenRocket quando disponível.
4. Definir com os subsistemas o plano de medições e instrumentação.
5. Preparar um estudo de decisão do Neblina 2 com dados suficientes, sem completar lacunas por suposição silenciosa.
6. Montar o notebook de apresentação sobre o núcleo existente.
7. Executar uma campanha com critérios de convergência definidos antes da análise.
8. Ensaiar o fluxo de congelamento pré-voo, recuperação dos dados e submissão pós-voo dentro do prazo.

Nenhum destes itens deve ser marcado concluído pela existência de código ou de
um gráfico. A conclusão exige a evidência indicada e sua identificação de origem.

## 9. Programa experimental: voo do Neblina, Pitot e tail cone ventilado

Atualização de escopo informada pelo usuário em 2026-11-22: os dados do voo do
Neblina já estão disponíveis, e o próximo voo terá tubo de Pitot e um
`vented tail cone`. O Pitot registrará pressão diferencial, pressão estática e
temperatura. O conceito preliminar do tail cone prevê provavelmente quatro
entradas entre as quatro aletas e dutos internos conduzindo ar à saída por dentro
do tail cone. O objetivo declarado é reduzir arrasto de pressão, principalmente
na fase não propelida. A existência e a magnitude desse benefício ainda precisam
de verificação. Geometria final, calibrações e condições efetivamente instaladas
permanecem pendentes; sensores na base/cavidade não foram confirmados.

### 9.1 Usar o voo existente como primeiro caso experimental

A análise deve começar pelos dados preservados, sem aguardar o próximo voo.
Os produtos imediatos são: diagnóstico dos canais, confronto entre os dois
barômetros, segmentação do relógio, indicação de lacunas/saturações e tabela de
observações com suas incertezas e limitações. Esses resultados ajudam a escolher
a instrumentação do próximo foguete e a evitar a repetição dos problemas.

Em paralelo, reunir registros de lançamento, configuração voada, firmware,
calibrações, vídeos e informações de operação. Parte das limitações atuais é
de metadados recuperáveis. Conforme cada vínculo for estabelecido, liberar a
comparação correspondente: primeiro observações compatíveis, depois resíduos
temporais, eventos e identificação de parâmetros que sejam observáveis.

O voo pode orientar ajustes do modelo. A identificação precisa mostrar quais
parâmetros os dados realmente distinguem e como a incerteza foi propagada.
Reservar dados/ensaios não usados no ajuste quando possível. Um único voo não
determina automaticamente a distribuição de variabilidade de toda a família
de foguetes; tampouco fornece todos os estados de voo.

### 9.2 Pitot: comparar dados de ar e prever a leitura do instrumento

O Pitot fornece informação sobre o escoamento relativo à sonda. Sua conversão
em velocidade depende do sistema de pressão e de sua calibração. Os três canais
confirmados pela equipe devem ser preservados como dados brutos, com calibração,
unidades, sincronização e definição da temperatura medida, além do resultado de
velocidade calculado. A pressão total pode ser obtida da pressão estática e da
diferença de pressão conforme o sinal e a calibração do transdutor.
[Fundamentos NASA](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/pitot-static-tube-speedometer/).

Na aproximação de gás perfeito e desaceleração isentrópica subsônica, uma sonda
alinhada pode ser descrita por:

\[
\Delta p = p_t-p_s,
\qquad
\frac{p_t}{p_s}=
\left(1+\frac{\gamma-1}{2}M^2\right)^{\gamma/(\gamma-1)},
\qquad V_{ar}=M\sqrt{\gamma R T_s}.
\]

Aqui, \(T_s\) é a temperatura estática do ar, e não necessariamente a temperatura
da eletrônica ou de uma sonda sem correção de recuperação. A pressão de impacto
\(\Delta p\) não deve ser identificada automaticamente com
\(q_\infty=\rho V_{ar}^2/2\) quando a compressibilidade for relevante. Choques
exigem outro tratamento; os limites de alinhamento dependem da sonda e de sua
calibração. [Relações isentrópicas NASA](https://www.grc.nasa.gov/www/k-12/airplane/isentrop.html).

Uma análise especialmente útil será calcular a leitura de pressão esperada a
partir do voo simulado e compará-la diretamente à leitura registrada. Incluir
erros de instalação, referência estática e resposta temporal do sistema de
medição. Assim, o teste confronta uma previsão observável, sem depender apenas
de uma velocidade já processada. [Calibração Pitot-estática — SFTE](https://society-of-flight-test-engineers.github.io/quarto-handbook/04-pitot-statics.html).

Experimentos propostos:

- Confrontar velocidade relativa ao ar, Mach e pressão de impacto previstos
  com dados calibrados na janela de operação válida do Pitot.
- Investigar o arrasto durante a subida após a queima, combinando dados de ar,
  massa conhecida, aceleração calibrada, orientação e demais forças relevantes.
- Quantificar quanto o resultado depende da atmosfera e da calibração do sensor.

O Pitot convencional isolado não determina o vetor tridimensional do vento.
Se a atmosfera MAGI for usada na conversão dos dados, essa dependência deve
aparecer no relatório; o resultado não constitui validação independente de todas
as variáveis do MAGI. Próximo do apogeu ou fora dos limites de alinhamento,
avaliar a qualidade da leitura antes de usar a velocidade derivada.

### 9.3 Tail cone ventilado: hipótese testável e configuração comparável

O conceito informado é uma ventilação passiva da região traseira: captar ar
entre as aletas e conduzi-lo pelo interior do tail cone. A hipótese de trabalho
é elevar a pressão na região de base e reduzir sua contribuição ao arrasto,
com maior interesse na subida não propelida após a queima. A literatura experimental
mostra que o efeito da ventilação depende de sua implementação; resultados
de outra geometria ou regime não fornecem um fator de redução para o Neblina.
[Experimento NACA sobre ventilação de base](https://ntrs.nasa.gov/api/citations/19930090053/downloads/19930090053.pdf).

A métrica principal deve ser a alteração do **arrasto total**. As entradas e
os dutos também alteram o escoamento e podem introduzir perdas; uma melhora na
pressão de base não garante benefício líquido. Estudar separadamente as fases
propelida e não propelida, pois o escoamento da tubeira muda a condição de base.

Para CFD, as entradas discretas e a interação com as quatro aletas devem estar
representadas. Um modelo axisimétrico não resolve essa geometria; qualquer uso
de simetria precisa ser compatível com o domínio e as condições estudadas.
Começar com poucas condições pertinentes à subida após a queima, verificar
convergência de malha e das forças, e ampliar a faixa conforme a pergunta de
engenharia. Escoamento variável no tempo pode exigir análise adicional.

O estudo deve registrar a geometria e o caminho do ar, comparar alternativas
com e sem ventilação e contabilizar alterações de massa, CG e inércia.
Confrontar CFD/ensaios adequados e, se disponível, pressão na base ou cavidade.
Uma única tomada de pressão não representa automaticamente a distribuição
completa de pressão nem o arrasto total do foguete.

É recomendável discutir com a aviônica tomadas de pressão específicas na base
ou cavidade, referidas à pressão estática externa. O Pitot mede dados de ar e
não mede diretamente a pressão de base. Essas tomadas ajudariam a investigar
o mecanismo de ventilação, enquanto a dinâmica do voo informa o comportamento
global. Sua quantidade e posição dependem do CAD e do objetivo do ensaio.

O construtor atual chama `Rocket.add_tail` para representar a transição
geométrica. Essa chamada não define entradas/saídas de ventilação nem resolve
o escoamento interno. Incorporar o efeito aerodinâmico exige coeficientes
justificados e identificados por configuração, incluindo a distinção entre
motor em queima e desligado. Não aplicar redução arbitrária de Cd.
[API RocketPy](https://docs.rocketpy.org/en/latest/reference/classes/Rocket.html).

Comparar diretamente os voos do Neblina 1 e 2 não isola o tail cone, pois motor,
massas, distribuição interna e atmosfera também mudam. Usar comparações
controladas em ensaios e simulação; repetir casos Monte Carlo pareados quando
fisicamente compatível. Declarar o que um único voo permite atribuir ao dispositivo.

### 9.4 Entrega competitiva proposta

| Estudo | Evidência e gráfico principal | Decisão apoiada |
| --- | --- | --- |
| Voo anterior como referência experimental | Canais observados, resíduos permitidos e limitações | Quais entradas e medições precisam de revisão |
| Pitot simulado versus registrado | Pressão de impacto e velocidade, com resíduos e incerteza | Adequação do modelo e da cadeia de medição |
| Arrasto na subida após a queima | Identificação por janela válida, com incerteza e dados independentes quando disponíveis | Revisão da curva aerodinâmica e das margens |
| Tail cone com/sem ventilação | Pressão/força e desempenho das alternativas sob condições comparáveis | Escolha da configuração e benefício demonstrado |
| Propagação das incertezas | Efeito sobre apogeu, dispersão e requisitos | Robustez da decisão e prioridades de novos ensaios |

Esses estudos devem integrar o notebook de análise do foguete e o núcleo
existente. A meta é demonstrar medição, explicação física e decisão rastreável;
novos sensores e geometrias oferecem oportunidades que ainda precisam ser
convertidas em resultados verificáveis.
