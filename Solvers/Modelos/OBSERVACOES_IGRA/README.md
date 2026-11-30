# Observações NOAA IGRA

Fonte observacional independente da lista de métodos. O programa baixa a lista
de estações, escolhe a mais próxima com cobertura anual ou o ID solicitado e
processa o arquivo original da estação. Registra distância e diferença de
horário e preserva faltas e dados brutos. Não transforma uma estação distante
em medição do local de lançamento.

Instale `requirements.lock` em uma venv própria, execute `main.py --help` e
`tests/check_contract.py`. Veja [o guia](../README.md) e
[os mecanismos/QC](CIENCIA.md). Autenticação não é necessária para o arquivo
público NOAA; os termos e referências do provedor continuam aplicáveis.

A demonstração Campinas usa BRM00083779, MARTE (AERO), a 87,8 km do ponto
solicitado e com hora nominal 2026-11-10 12 UTC, três horas antes do pedido.
Isso verifica aquisição e leitura; não demonstra representatividade da rampa.

O CSV usa níveis observados originais, não a resolução regular pedida para
modelos. `vertical-step` não inventa observações entre níveis. `--station` permite
seleção explícita; limites padrão são 150 km e seis horas, ajustáveis. Uma fonte
com observações possivelmente assimiladas não comprova validação inteiramente
independente de uma reanálise ou previsão.
