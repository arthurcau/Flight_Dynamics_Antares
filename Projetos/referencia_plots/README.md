# Referência de software para conferir os gráficos

Este foguete é exclusivamente um caso de teste. As entradas derivam de
`Solvers/Testes/fixtures/reference_project`, com atmosfera padrão sem vento.
As variações de Monte Carlo e os limites `TEST-*` são artificiais e não
representam medições, regulamentos ou limites de segurança da equipe.

O ensaio executou voos nominal e balístico e 30 realizações por cenário,
com semente 20261130. Os gráficos e tabelas estão em
`Resultados/<nome_da_run>/plots/`; as comparações de Monte Carlo ficam na raiz
da run e cada cenário mantém sua galeria dentro dela.

Abra o [índice da verificação](Resultados/ensaio_plots_20261130/index.html)
para acessar as galerias atuais, o relatório e as limitações encontradas.
As primeiras execuções foram preservadas no histórico; o índice aponta para
os resultados com as correções da extração de CP e dos eventos de abertura.

Para repetir os voos usando as configurações locais:

```bash
.venv/bin/python Projetos/simular.py run referencia_plots
.venv/bin/python Projetos/simular.py run referencia_plots --scenario ballistic --no-report
.venv/bin/python Projetos/simular.py mc referencia_plots --profile debug --samples 30 --workers 1 --scenarios nominal,ballistic
```

A janela reduzida de checkpoints `[5, 10, 20, 30]` usada no ensaio está registrada
em `Resultados/ensaio_plots_20261130/ensaio.json`. O perfil debug comum pode
produzir menos checkpoints. Trinta realizações exercitam o software; a
convergência e a precisão experimental exigem estudos próprios.
