# Converter OpenRocket e RASAero para RocketPy

O conversor cria uma pasta de foguete pronta para o fluxo da suíte, preserva
a fonte completa e informa o que foi convertido, aproximado ou ficou pendente.
Funciona offline e não exige instalar OpenRocket, RASAero ou Java.

**Não existe equivalência automática universal entre os três programas.**
`.ork` pode conter extensões, estágios e referências a motores externos.
`.CDX1` descreve sobretudo a forma externa e parâmetros de simulação, não
um inventário estrutural completo. Não é possível obter rigidez, massa de
cada componente ou detalhes internos de um motor quando não estão na fonte.
Preservar esses arquivos não significa executar toda sua física no RocketPy.

## Uso

Na raiz do repositório:

```bash
.venv/bin/python Projetos/simular.py import-rocket meu_foguete.ork --project meu_foguete
.venv/bin/python Projetos/simular.py import-rocket desenho.CDX1 --project outro_foguete

# Quando existem dados complementares que não estão no projeto original:
.venv/bin/python Projetos/simular.py import-rocket meu_foguete.ork --project meu_foguete_completo --configuration complemento.yaml

.venv/bin/python Projetos/simular.py check meu_foguete_completo
.venv/bin/python Projetos/simular.py run meu_foguete_completo
```

O nome identifica uma pasta nova em `Projetos/`. O conversor nunca sobrescreve
um foguete existente, inclusive se apenas a capitalização do nome for diferente.
Erros de leitura/arquivos inválidos não deixam um projeto pela metade.
Uma conversão válida mas incompleta cria o projeto e retorna código de saída 2.
Código 0 significa que as entradas passam na validação local, com as hipóteses
declaradas; não certifica equivalência científica nem um voo bem sucedido.

| Arquivo criado | Conteúdo |
| --- | --- |
| `config/*.yaml` | Geometria, massa, motor, recuperação, lançamento e ambiente no contrato da suíte |
| `config/components.yaml` | Inventário OpenRocket, incluindo dados ainda incompletos |
| `config/model.yaml` | Origem e bloqueio de recursos sem conversão implementada |
| `sources/original.ork` ou `sources/original.CDX1` | Bytes originais, sem modificar |
| `sources/conversion.json` | SHA-256, versões, componentes, resoluções de raios, hipóteses, pendências e validação |
| `sources/import_configuration.yaml` | Complemento fornecido, quando usado |
| `motors/`, `aero/`, `Atmosferas/` | Apenas dados explicitamente fornecidos ou extraídos |
| `README.md` | Relatório legível e motivos de indisponibilidade |

Gráficos e análises posteriores seguem o padrão
`Projetos/<foguete>/Resultados/<run>/`. O comando antigo `import-ork` continua
produzindo apenas um inventário; use `import-rocket` para criar o projeto.

## Cobertura e fidelidade

| Recurso | Tratamento atual |
| --- | --- |
| ORK em XML, ZIP e GZip | Leitura com limites de expansão/profundidade; fonte integral preservada |
| CDX1 `FileVersion 2` | Leitura XML; detecção pela raiz, sem depender da extensão |
| Comprimentos, diâmetros e posições | ORK em SI; CDX1 em polegadas, rampa/altitudes em pés; conversão para metros |
| Aletas no CDX1 | `Location` é medido desde a traseira do componente até a borda de ataque; referência convertida explicitamente |
| Ogivas | Cônicas, elipsoidais e variantes ogive/Haack com correspondência definida; perfis sem equivalência ficam bloqueados |
| Tubos e transições cônicas | Forma externa, comprimento e raio; a influência aerodinâmica é calculada pelo RocketPy |
| Aletas trapezoidais, elípticas e livres ORK | Forma, número, posição e cant; polígonos livres passam pela API FreeFormFins |
| Ângulo cant do ORK | Já é gravado em graus por FinSetSaver; não converter novamente de radianos |
| Aletas CDX1 | Trapezoidais em corpo cilíndrico; perfil e parâmetros não usados ficam na fonte/relatório |
| Componentes internos | Inventário preservado; massa/CG/tensor só são agregados quando o inventário fecha matematicamente |
| Massa e CG carregados do RASAero | Preservados como evidência; não confundidos com massa/CG sem motor |
| Motores | Configurações e identificadores preservados; seleção padrão ou `motor_config_id` explícito |
| RSE embutido no ORK | Curva de empuxo extraída em s/N; RSE completo preservado; sem inferir grãos ou inércia |
| Recuperação | Área/CD e disparo por apogeu ou altitude; overrides da configuração selecionada respeitados |
| Dados de rampa CDX1 | Comprimento em ft e ângulo em relação à vertical convertidos; local, azimute e horário continuam exigidos |
| Tabela aerodinâmica RASAero | Cd power-on/off em Alpha explicitamente selecionado; Sref conferida |
| Multistage, pods, clusters e tube fins | Preservados e sinalizados como recursos sem dinâmica equivalente implementada |
| Scripts e controladores OpenRocket | Nunca executados; extensão ativa bloqueia importação como modelo completo |
| Vibração | Material/densidade são preservados; módulo elástico e amortecimento não são inventados |

O lift, o CP e os momentos são calculados pelo RocketPy a partir da geometria.
Importar uma curva Cd não importa automaticamente todas as tabelas de força e
momento do RASAero. Filetes, espessura/perfil das aletas, detalhes de juntas e
acabamento permanecem rastreáveis, mas não se tornam efeitos físicos só por
existirem no arquivo. A comparação entre solvers deve usar condições iguais e
registrar essas diferenças, nunca ser apresentada como cópia numericamente exata.

## Complemento: apenas o que falta

O YAML aceita `schema_version: 1`, `motor_config_id`, `sections`, `files` e
`rasaero_aerodynamics`. `sections` usa os mesmos campos dos YAMLs já existentes
na suíte. Não troca o referencial importado: origem no nariz, eixo para a cauda.
Os dados fornecidos explicitamente têm prioridade e ficam arquivados.

Exemplo de estrutura **incompleta**, para preencher com os próprios dados:

```yaml
schema_version: 1
# motor_config_id: UUID da configuração ORK; opcional se há uma padrão inequívoca
sections:
  vehicle:
    mass_properties:
      method: measured
      mass_without_motor: null
      center_of_mass_without_motor: null
      inertia: {I11: null, I22: null, I33: null}
    motor_mount: {enabled: true, position: null}
  # motor: campos do config/motor.yaml do seu motor caracterizado
  # launch: campos de config/launch.yaml, incluindo local, rampa e horário
  # recovery: amostragem/atraso reais dos dispositivos; não usar valores fictícios
  # environment: usar MAGI ou outro perfil já disponível; padrão só por escolha explícita
files:
  motors/empuxo.eng: dados_do_motor/empuxo.eng
  aero/power_on.csv: curvas/power_on.csv
  aero/power_off.csv: curvas/power_off.csv
```

Os arquivos de `files` são relativos à pasta do complemento; os destinos são
relativos ao foguete, restritos a `motors/`, `aero/` e `Atmosferas/`. As leis de
arrasto em `sections.vehicle.drag` precisam referenciar as curvas copiadas.
Não se interpreta um caminho de arquivo como código Python.

Um nome como G80 ou Yaripo não define sozinho a curva de empuxo, as inércias,
a distribuição de propelente ou a origem axial. O builder atual usa SolidMotor:
sem esses dados ele permanece pendente. Recuperação exige atraso de abertura
e taxa de amostragem explícitos. Atmosfera e localização não são reconstruídas
de um único valor de vento superficial.

## CSV aerodinâmico do RASAero

Exporte a tabela em Aero Plots → File → Export → To CSV File. No complemento:

```yaml
rasaero_aerodynamics:
  file: curvas/rasaero.csv
  alpha_deg: 0.0
  reference_area_m2: null   # informar Sref real, convertida para m²
  extend_to_mach_zero: false
```

Cabeçalhos reconhecidos: `Mach`, `Alpha`, `CD Power-Off`, `CD Power-On`.
Aceita separador vírgula, ponto-e-vírgula ou tabulação; para decimal com vírgula
use CSV separado por ponto-e-vírgula ou campos corretamente entre aspas.
Outros ângulos são excluídos com contagem no relatório; não são promediados.
Mach duplicado no mesmo Alpha é erro. Cd negativo/não finito é erro.

A referência `Sref` deve coincidir com `π Dref²/4`, em m². O conversor não
supõe essa área a partir dos valores de Cd. Se a tabela começar em Mach 0,01,
ela não cobre a saída do repouso. `extend_to_mach_zero: true` autoriza
explicitamente manter o primeiro Cd constante até zero; essa aproximação fica
registrada. Sem autorização, o relatório bloqueia esse uso inicial. Fora do
domínio tabulado continua proibida a extrapolação.

## Verificação

A suíte usa dois arquivos autênticos do repositório oficial OpenRocket, com
revisão fixa, licença e origem em `Solvers/Testes/fixtures/design_import/`.
Eles comprovam leitura de arquivos reais e identificação de pendências, não
uma validação física de todos os recursos.

Casos artificiais verificam conversão de unidades, posição das aletas,
recuperação, overrides, empuxo embutido, segurança de caminhos e ausência de
valores inventados. A integração converte um foguete de referência nos dois
formatos, constrói os objetos RocketPy e compara CP, massa e trajetória com a
mesma referência offline. Esses dados são testes de software, não resultados
reais de competição.

Fontes: [especificação ORK](https://openrocket.readthedocs.io/en/latest/dev_guide/file_specification.html),
[leitores/exportadores RASAero do OpenRocket](https://github.com/openrocket/openrocket/tree/5496188d8e1e9d48b4c15af8fb75332a5f62b920/core/src/main/java/info/openrocket/core/file/rasaero),
[manual RASAero II](https://www.rasaero.com/dloads/RASAero%20II%20Users%20Manual.pdf),
[API RocketPy](https://docs.rocketpy.org/en/latest/reference/classes/Rocket.html).

## Arquivo real do Neblina

O projeto [neblina_1_ork](../../Projetos/neblina_1_ork/README.md) foi importado de
`Neblina_v1.9.2.ork`, fornecido pela equipe. Esse caso revelou e passou a testar
duas referências importantes: uma aleta que ultrapassa o tubo não desloca o
próximo componente axial; botões de rampa usam o centro inferior e comprimento
axial de referência zero, inclusive com separação negativa entre instâncias.
O relatório também indexa configurações e simulações salvas, explicitamente
separadas de observações reais e de resultados reexecutados.
