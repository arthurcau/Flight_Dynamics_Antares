# Modelo para um novo foguete

Copie esta pasta e dê a ela o nome do foguete. Preencha os YAMLs em `config/`
e coloque suas curvas em `aero/` e `motors/`. Valores `null` são desconhecidos
e precisam de fontes antes da simulação.

Na raiz do repositório:

```bash
.venv/bin/python Projetos/simular.py check NOME_DO_FOGUETE
.venv/bin/python Projetos/simular.py run NOME_DO_FOGUETE
```

As saídas serão criadas em `Resultados/` dentro do novo projeto.
Leia o [guia de uso](../../Solvers/Documentacao/COMO_USAR.md).
