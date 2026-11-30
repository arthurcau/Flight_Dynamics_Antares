# Comparação de atmosferas e voos

Este aplicativo apenas lê perfis concluídos. Não gera meteorologia, não executa
outros métodos e não escreve nas árvores de origem. Instale `requirements.lock`
em uma venv própria e consulte `main.py --help` e [o guia](../README.md).

A comparação atmosférica gera CSVs de diferenças por altitude, JSON de métricas,
figuras PNG/SVG/PDF e verificação dos hashes de entrada. Campos ausentes ficam
identificados. Referência, validade, separações e limitação da grade são explícitos.

Instale RocketPy 1.13.0 para a comparação opcional de voos. Uma definição
fornecida pelo usuário deve expor `build() -> (rocket, launch_keywords)`.
Cada atmosfera recebe um foguete novo com os mesmos parâmetros e semente inicial.
O usuário deve manter a factory determinística e preservar seus arquivos de apoio.

`example_rocket.py` é um foguete hipotético, com empuxo e arrasto simplificados,
para testar a integração de software. Não representa Neblina, uma curva medida
nem um lançamento real. Escolher elevação de 1000 m em um ensaio de software não
estabelece que essa seja a cota de uma rampa em Campinas.

As saídas de voo incluem métricas, trajetória, eventos de recuperação, latitude e
longitude de pouso pela API RocketPy, séries temporais e custo medido da integração.
O tempo não inclui aquisição de meteorologia. Uma previsão de pouso por perfil é
comparação de cenários, sem interpretação de distribuição probabilística calibrada.

Para validar contra IGRA, use o perfil observado como `--reference`, reconheça
as diferenças de local/horário com `--allow-mismatch` e examine os metadados de
separação. Concordância entre modelos não comprova acurácia.
