# Neblina 1

`config/`, `aero/` e `motors/` descrevem o modelo disponível do foguete.
`Dados/` preserva os arquivos reais; `Resultados/` reúne as execuções antigas
e novas. `telemetry/` contém metadados e utilitários de voo observado, e
`reconstruction/` registra as variantes físicas e seus limites de evidência.

Na raiz do repositório:

```bash
.venv/bin/python Projetos/simular.py check neblina_1
.venv/bin/python Projetos/simular.py run neblina_1
.venv/bin/python Projetos/simular.py mc neblina_1 --samples 100 --workers 1
```

A configuração atual é uma referência de modelo. A data real, o horário,
a atmosfera e a montagem que voou precisam de confirmação independente;
ter arquivos executáveis não comprova uma configuração as-flown. Os metadados
de `reconstruction/model_variants.yaml` preservam essas distinções.

Consulte o [guia de uso](../../Solvers/Documentacao/COMO_USAR.md) e a
[descrição dos dados](telemetry/README.md) para reconstrução.
