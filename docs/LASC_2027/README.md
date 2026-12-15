# Preparação de dinâmica de voo para a LASC 2027

Estado em 2026-12-15: **planejamento independente de software**. Não há geometria congelada do veículo nem regulamento de 2027 confirmado neste diretório. Nenhum limite ou prazo de 2026 deve ser apresentado como exigência de 2027.

## Arquivos

- [Fontes e cópias](FONTES.md): origem, revisão, páginas consultadas e SHA-256 dos documentos arquivados.
- [Matriz de rastreabilidade](MATRIZ_REQUISITOS.csv): itens da edição 2026 a conferir na edição 2027 e atividades internas de engenharia. `REFERENCIA_2026` não significa conformidade em 2027.
- [Plano de verificação e validação](PLANO_VV.md): evidências e critérios a definir antes dos ensaios e simulações oficiais.
- [Registro de dados](REGISTRO_DADOS.csv): entradas físicas e operacionais a solicitar, sem valores inventados.
- [Observações e decisões](OBSERVACOES.md): conclusões desta revisão e condições para avançar.

Este conjunto não importa nem altera código Python, C ou MAGI. A interface do MAGI em C deverá ser definida após a revisão de sua implementação e dos dados de entrada/saída.

## Como atualizar

1. Obter o regulamento oficial de 2027 e guardar a cópia original, URL, data de acesso e SHA-256 em `referencias/2027/`.
2. Comparar cada item da matriz com a edição nova, registrar seção, página e decisão de aplicabilidade. Não transportar automaticamente números, categorias ou prazos.
3. Nomear responsável e revisor, definir critérios quantitativos antes de observar resultados e ligar cada conclusão a uma evidência preservada.
4. Quando a geometria estiver definida, congelar uma revisão do veículo e preencher o registro de dados com medições e documentos de origem.
