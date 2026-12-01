# Simulação de foguetes — Antares

O programa usa RocketPy e MAGI para simular foguetes, analisar incertezas e
comparar modelos com dados de voos reais. A entrada fica em `Projetos/simular.py`; sem argumentos, abre o seletor no terminal.

## Onde trabalhar

```text
Projetos/                       ← escolha ou crie um foguete aqui
  simular.py                    ← selecionar análises e cenários
  simular_gui.py                ← interface desktop para os mesmos comandos
  Modelo/                       ← ponto de partida para um foguete novo
  neblina_1/
    config/                     ← veículo, motor, lançamento, atmosfera e incertezas
    aero/                       ← curvas aerodinâmicas
    motors/                     ← curvas de empuxo
    Dados/                      ← dados reais preservados
    Resultados/                 ← saídas geradas, separadas por execução
  neblina_2/                    ← projeto preliminar, com dados pendentes
Solvers/                        ← implementação compartilhada
  antares_fd/                   ← construção, integração, análises e relatórios
  Modelos/                      ← métodos atmosféricos independentes e benchmark
    MAGI_Method/                ← código e dados do MAGI
  Testes/                      ← verificações físicas e de software
  Documentacao/                ← guia de uso e referências técnicas
```

Para configurar um foguete, trabalhe em `Projetos/`. Para alterar como o
programa calcula, trabalhe em `Solvers/`. Dados e resultados pertencem ao
respectivo foguete. Arquivos e pastas ocultos são configurações das ferramentas.

## Instalar e executar

Use Python 3.12 ou 3.14. No Linux/macOS:

```bash
bash setup.sh
.venv/bin/python Projetos/simular.py
.venv/bin/python Projetos/simular_gui.py
.venv/bin/python Projetos/simular.py check neblina_1
.venv/bin/python Projetos/simular.py run neblina_1
.venv/bin/python Projetos/simular.py mc neblina_1 --samples 100 --workers 1
.venv/bin/python Projetos/simular.py run neblina_1 --scenarios nominal,ballistic --atmospheres ISA --jobs 2 --offline
```

O seletor aceita múltiplos foguetes, cenários e atmosferas. `batch` também aceita
vários projetos na linha de comando. Resultados e logs ficam em cada foguete;
projetos incompletos são identificados antes do cálculo. Veja as opções de
provedores e paralelismo no [guia de uso](Solvers/Documentacao/COMO_USAR.md).

No desktop, `simular_gui.py` oferece simulações, todos os comandos da CLI,
logs ao vivo e acesso aos resultados. Usa Tkinter (no Ubuntu, `python3-tk`
para o Python padrão do sistema; outras versões precisam do pacote correspondente).
No servidor/HPC, `simular.py` funciona sem display nem Tkinter. O botão
“Copiar comando para HPC” gera uma chamada relativa à raiz do repositório;
instale o ambiente no destino e ajuste caminhos de arquivos externos.

MAGI é a atmosfera principal. Configure local e horário antes de executar;
a aquisição meteorológica precisa de dados disponíveis ou cache compatível.
A atmosfera padrão é uma opção explícita para testes, sem substituição silenciosa.

Para converter um projeto existente de OpenRocket ou RASAero:

```bash
.venv/bin/python Projetos/simular.py import-rocket desenho.ork --project novo_foguete
```

O [guia do conversor](Solvers/Documentacao/IMPORTAR_FOGUETES.md) explica os
formatos aceitos, dados complementares e relatório de fidelidade. Recursos
sem equivalência ou dados ausentes ficam explícitos antes de permitir o voo.

As saídas ficam em `Projetos/<foguete>/Resultados/<execucao>/`. O terminal
informa a pasta criada. Cada execução preserva as entradas e sua identificação.
Os arquivos de dependências fixam as versões verificadas do ambiente.

Toda simulação gera uma galeria em `plots/index.html`, com figuras 2D/3D,
eventos, legendas e exportações PNG, SVG e PDF. Campanhas Monte Carlo incluem
galerias por cenário e comparações na raiz da campanha. Consulte o
[guia do pós-processamento](Solvers/Documentacao/POS_PROCESSAMENTO.md), incluindo
o comando `postprocess` para redesenhar resultados offline.

A extensão opcional de [flexão e vibrações](Solvers/Documentacao/VIBRACOES.md)
estima frequências, modos e resposta às cargas aerodinâmicas, com animação
didática na própria run. As propriedades estruturais atuais do Neblina 1 são
fictícias para demonstração; a extensão ainda não foi validada contra o voo.

O [guia de uso](Solvers/Documentacao/COMO_USAR.md) explica instalação no Windows,
criação de foguetes, variações, falhas, Monte Carlo e reconstrução de voos.
O [mapa dos solvers](Solvers/README.md) orienta quem vai desenvolver o código.

O Neblina 2 permanece preliminar até completar suas massas, posições e motor.
Os resultados atuais do Neblina 1 representam o modelo disponível; comparações
com voo exigem confirmar a configuração, o horário e os referenciais dos sensores.

Para verificar matemática, física e regressões sem rede:

```bash
.venv/bin/python Solvers/Testes/verificar.py --perfil rapido
```

O [guia dos testes científicos](Solvers/Testes/README.md) explica os perfis
completo e atmosférico, as referências, tolerâncias e relatórios de evidências.
Uma aprovação dos testes não substitui a validação experimental do voo.

Os métodos atmosféricos independentes estão em [Solvers/Modelos](Solvers/Modelos/README.md).
GFS e GDAS têm aquisições reais demonstradas; ISA é referência matemática.
ERA5/MERRA-2 aguardam credenciais locais. Consulte o [status por método](Solvers/Modelos/STATUS.md)
para distinguir integrações verificadas de código ainda não validado e métodos pendentes.
