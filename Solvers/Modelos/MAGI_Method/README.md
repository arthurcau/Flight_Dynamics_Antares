# MAGI — modelo atmosférico

MAGI é o modelo atmosférico principal do simulador. Reúne aquisição
meteorológica (BALTHASAR), climatologia (MELCHIOR), interpolação e física
atmosférica (CASPER), classificação e exportação de perfis.

O simulador usa `interface.py`; configure o modelo em
`Projetos/<foguete>/config/environment.yaml` e o lançamento em `launch.yaml`.
A interface retorna perfis completos, com origem e cobertura declaradas.

- `balthasar.py`: aquisição meteorológica e cache.
- `melchior.py`: climatologia histórica, quando há dados disponíveis.
- `casper.py` e `magi/casper/`: física, interpolação e ensembles.
- `interface.py`: entrada utilizada pelos solvers de voo.
- `dados_cache/`: cache operacional.
- `Dados_auxiliares/`: arquivos meteorológicos antigos preservados.
- `tests/`: verificações do modelo atmosférico.

O cache não comprova por si só a origem observacional. Sem dados históricos
válidos, a climatologia é indisponível; não se geram observações fictícias.
`MAGI_App.py` é um estudo independente e tem processamento ao importar;
não o importe para obter o ambiente de um voo.

As instruções gerais estão em `../../Documentacao/COMO_USAR.md`.
