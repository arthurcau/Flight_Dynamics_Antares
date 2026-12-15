# Plano inicial de verificação e validação (V&V)

Versão 0.1 — 2026-12-15. Este plano é independente da linguagem de implementação e do modelo do veículo. É uma proposta interna da equipe, não uma declaração de conformidade com a LASC 2027.

## 1. Antes de usar o regulamento

Guardar a edição oficial de 2027 e seu hash. Para cada regra aplicável: transcrever a referência exata (identificador, seção, página), registrar a interpretação da equipe, obter revisão de outro integrante e definir um método de verificação. Em caso de diferença com 2026, atualizar a matriz e manter o histórico da decisão. Não usar limites da edição anterior como critérios de aprovação.

## 2. Antes de avaliar um veículo

Definir missão, categoria, casos de voo e configuração física. Registrar fontes, unidades, eixos, incertezas e responsáveis em `REGISTRO_DADOS.csv`. Distinguir explicitamente: dado medido, estimativa fundamentada, hipótese de teste e dado ausente. Resultado com dado crítico ausente ou hipótese sintética não recebe rótulo de previsão oficial.

## 3. Verificação de método — sem geometria real

Preparar casos sintéticos independentes de qualquer veículo da equipe. Antes da execução, fixar entrada, solução de referência ou propriedade física, tolerância, versão da ferramenta e responsável. Prioridades:

| Tema | Prova planejada | Evidência |
| --- | --- | --- |
| Unidades e coordenadas | Transformações de eixos, sinais, AGL/ASL e fuso horário com exemplos calculados separadamente | Memória de cálculo e resultados |
| Integração numérica | Casos analíticos simples e estudo de refinamento de passo/tolerância | Erro e curva de convergência |
| Eventos | Ordem de saída da guia, apogeu, abertura e impacto em casos controlados | Linha do tempo com critérios de aceitação |
| Atmosfera | Perfil conhecido, interpolação, limites verticais e consistência de unidade | Dados de referência e comparação |
| Estatística | Repetição com semente fixa, distribuição sintética conhecida e tratamento de falhas | Amostras, sementes e diagnóstico |
| Pacote de entrega | Execução em outra máquina por integrante que não construiu o pacote | Instruções, ambiente e registro de execução |

Nenhum destes casos substitui ensaio ou validação do foguete real.

## 4. Validação experimental — quando houver dados

Antes de comparar previsão e medição, congelar métricas, tolerâncias, método de alinhamento temporal e conjunto de dados reservado para validação. Planejar comparações separadas para propulsão, recuperação, atmosfera e voo. Preservar arquivos brutos, calibração, configuração do ensaio, falhas e exclusões. Reportar resíduos e domínio de validade; não ajustar o modelo usando o mesmo conjunto reservado para validação.

## 5. Incerteza e cenários

Criar um registro por fonte de incerteza com distribuição, parâmetros, correlações e justificativa experimental. Até haver base, usar variações sintéticas apenas para testar o mecanismo computacional. Definir antecipadamente métricas de convergência, número máximo de execuções, semente e política para falhas. Casos condicionais de missão só serão fixados após categoria, arquitetura de recuperação e regulamento 2027.

## 6. Congelamento e revisão

Cada previsão destinada a decisão deve preservar: revisão do regulamento, revisão do veículo, dados de entrada, código/ferramenta, ambiente, semente, alterações locais, critérios, resultados e hashes. Um revisor deve conseguir repetir a execução e explicar divergências. A integração do MAGI em C entrará como uma fonte atmosférica versionada após o contrato de entrada/saída e seus testes próprios serem definidos.

## Critério para avançar

O plano estará pronto para execução oficial quando houver regulamento 2027 confirmado, responsáveis designados, configuração física congelada e critérios de aceitação definidos antes dos resultados. Até lá, cada atividade pode produzir evidência de preparação ou de verificação de software, mas não de conformidade do veículo.
