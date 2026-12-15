# Observações e decisões para uso futuro

Revisão documental: 2026-12-15. Escopo: documentação oficial pública de 2026 arquivada em `referencias/2026/`, estado desta branch e trabalho independente de software solicitado pela equipe.

## Constatações

1. A [página de documentação oficial](https://www.lasc.space/documentation) encontrada se apresenta como a coleção da edição 2026. É referência histórica, não autorização para aplicar seus limites ou prazos à LASC 2027.
2. O RCSM 2026, seção 10, páginas PDF 55–57, trata de simulações reproduzíveis, modelo fiel ao veículo, cenários de voo e atualização dos dados medidos na revisão de lançamento. Isso orienta o planejamento da equipe, sujeito a conferência em 2027.
3. A edição 2026 pede casos nominal e balístico; outros casos dependem da categoria e do sistema de recuperação (RCSM 2026, CRS 10.1.10–10.1.13, páginas PDF 56–57). A categoria do projeto 2027 ainda não está registrada aqui.
4. Regras de orientação, vento, saída da guia e margem de estabilidade aparecem em FLT 4.3 do RCSM 2026, páginas PDF 31–32. Os números dessa edição **não foram transferidos** para critérios de aceitação de 2027.
5. O apêndice A do RCSM 2026, páginas PDF 58–61, descreve conteúdo de relatório, incluindo análise das simulações e riscos. O formato final de 2027 exige nova confirmação.
6. O projeto atual não possui geometria congelada de um veículo 2027. Nenhum resultado prévio do diretório `results/` foi tratado como evidência de conformidade para esse veículo.

## Decisões de trabalho

- Manter matriz, plano e registro de dados em arquivos de texto/CSV, sem importação de módulos do repositório.
- Não definir agora o protocolo do MAGI em C nem adaptar a integração Python; essa decisão dependerá da implementação e de seus testes de contrato.
- Deixar valores desconhecidos em branco, sem completar com números do template ou de foguetes anteriores.
- Exigir revisão da fonte e interpretação antes de converter uma referência histórica em requisito oficial de 2027.

## Próximas evidências externas necessárias

- Regulamento e cronograma oficiais da edição 2027, com edição, revisão e data.
- Categoria e missão selecionadas; responsáveis por dinâmica de voo, propulsão, recuperação, aviônica e revisão independente.
- Fichas de medição e ensaio do veículo quando o projeto físico amadurecer.
- Especificação e testes do MAGI em C quando o outro trabalho estiver estável.

## Limite desta revisão

Este material é preparação documental. Não é auditoria completa dos três PDFs, avaliação de segurança, homologação, previsão de voo nem parecer oficial da LASC.
