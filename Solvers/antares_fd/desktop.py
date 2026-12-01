"""Interface desktop opcional: formulários da CLI e execução isolada com Tkinter.

Nenhum modelo físico depende deste módulo. Somente a thread principal manipula
widgets; os processos de cálculo e a gravação do log ficam fora do event loop.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

from antares_fd.desktop_commands import (
    CommandSession,
    command_arguments,
    command_catalog,
    display_command,
    list_results,
    project_names,
)
from antares_fd.environment.selection import menu_methods
from antares_fd.simulation.scenarios import SCENARIOS

COMMAND_NAMES = {
    ("complete-ork",): "Concluir importação OpenRocket",
    ("run",): "Voo individual",
    ("batch",): "Lote de simulações",
    ("mc",): "Monte Carlo / retomar campanha",
    ("check",): "Verificar entradas",
    ("report",): "Gerar relatório PDF",
    ("archive",): "Compactar campanha",
    ("import-rocket",): "Converter OpenRocket / RASAero",
    ("import-ork",): "Inspecionar OpenRocket",
    ("telemetry", "audit"): "Auditar dados reais",
    ("telemetry", "process"): "Processar dados reais",
    ("reference",): "Simular variante de reconstrução",
    ("replay",): "Repetir referência arquivada",
    ("postprocess",): "Regerar gráficos",
}
LABELS = {
    "jar": "JAR oficial OpenRocket 24.12",
    "engine_export": "Pasta da exportação nativa",
    "launch_project": "Foguete com o lançamento de referência",
    "simulation": "Nome da simulação salva no ORK",
    "sampling_rate": "Avaliações da recuperação por segundo (Hz)",
    "project": "Foguete",
    "projects": "Foguetes (separados por espaços)",
    "scenario": "Cenário",
    "scenarios": "Cenários (vírgulas)",
    "atmospheres": "Atmosferas (vírgulas)",
    "analysis": "Tipo de análise",
    "jobs": "Estudos simultâneos",
    "workers": "Workers por campanha",
    "samples": "Casos Monte Carlo",
    "profile": "Perfil Monte Carlo",
    "resume": "ID da campanha a retomar",
    "all_scenarios": "Todos os cenários configurados",
    "offline": "Usar somente dados locais",
    "no_report": "Omitir PDF do voo",
    "reference_atmosphere": "Atmosfera padrão sem vento (referência explícita)",
    "run_id": "ID da campanha",
    "campaign_id": "ID da campanha",
    "metadata": "Metadados YAML",
    "source": "Origem",
    "output": "Destino novo",
    "file": "Arquivo OpenRocket / RASAero",
    "configuration": "Configuração complementar YAML",
    "audit": "Pasta da auditoria",
    "section": "Marcador de seção",
    "variant": "ID da variante",
    "archive": "Pasta da referência arquivada",
}
SCENARIO_NAMES = {
    "nominal": "Nominal",
    "ballistic": "Balístico",
    "main_at_apogee": "Principal no apogeu",
    "only_reefing": "Recuperação em etapas",
    "drogue_only": "Somente drogue",
}


class MultiSelect(ttk.Frame):
    """Lista com rolagem, seleção múltipla e controles explícitos de marcar/limpar."""

    def __init__(self, parent, title, height=7):
        super().__init__(parent, padding=8)
        ttk.Label(self, text=title, style="Section.TLabel").pack(anchor="w")
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, pady=5)
        self.listbox = tk.Listbox(
            frame,
            selectmode="extended",
            exportselection=False,
            height=height,
            activestyle="dotbox",
            borderwidth=1,
            selectbackground="#174970",
            selectforeground="white",
        )
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scrollbar.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        buttons = ttk.Frame(self)
        buttons.pack(fill="x")
        ttk.Button(
            buttons, text="Todos", command=lambda: self.listbox.selection_set(0, "end")
        ).pack(side="left")
        ttk.Button(
            buttons,
            text="Limpar",
            command=lambda: self.listbox.selection_clear(0, "end"),
        ).pack(side="left", padx=4)
        self.keys = []

    def populate(self, rows, defaults=()):
        """Recarregue rótulos mantendo identificadores independentes da apresentação."""
        self.listbox.delete(0, "end")
        self.keys = [key for key, _ in rows]
        for index, (key, label) in enumerate(rows):
            self.listbox.insert("end", label)
            if key in defaults:
                self.listbox.selection_set(index)

    def selected(self):
        """Retorne somente identificadores marcados pelo usuário."""
        return [self.keys[i] for i in self.listbox.curselection()]


class DesktopApp:
    """Organize simulações, ferramentas completas e resultados numa única janela."""

    def __init__(self, window: tk.Tk, root: Path):
        self.window, self.root = window, Path(root).resolve()
        self.session = None
        self.sessions = []
        self.pending = []
        self.closing = False
        self.specs = command_catalog()
        self.spec_by_label = {
            COMMAND_NAMES.get(s.path, " ".join(s.path))
            + "  ["
            + " ".join(s.path)
            + "]": s
            for s in self.specs
        }
        self.fields = {}
        self.path_buttons = []
        self.window.title("Antares · Dinâmica de voo")
        self.window.geometry("1180x860")
        self.window.minsize(900, 700)
        self.window.protocol("WM_DELETE_WINDOW", self.on_close)
        style = ttk.Style(window)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TFrame", background="#f4f6f8")
        style.configure("TLabel", background="#f4f6f8")
        style.configure("TButton", padding=(10, 6))
        style.configure("Title.TLabel", font=("Sans", 20, "bold"), foreground="#123c59")
        style.configure("Section.TLabel", font=("Sans", 11, "bold"))
        style.configure("Primary.TButton", foreground="white", background="#174970")
        header = ttk.Frame(window, padding=(16, 12))
        header.pack(fill="x")
        ttk.Label(header, text="ANTARES · DINÂMICA DE VOO", style="Title.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            header,
            text="Configure o estudo, acompanhe a execução e consulte os resultados.",
        ).pack(anchor="w", pady=(4, 8))
        workspace = ttk.Frame(header)
        workspace.pack(fill="x")
        ttk.Label(workspace, text="Repositório:").pack(side="left")
        self.workspace = tk.StringVar(value=str(self.root))
        ttk.Entry(workspace, textvariable=self.workspace, state="readonly").pack(
            side="left", fill="x", expand=True, padx=8
        )
        self.workspace_button = ttk.Button(
            workspace, text="Escolher pasta…", command=self.choose_workspace
        )
        self.workspace_button.pack(side="left")
        panels = ttk.Panedwindow(window, orient="vertical")
        panels.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        self.notebook = ttk.Notebook(panels)
        panels.add(self.notebook, weight=3)
        self.simulation = ttk.Frame(self.notebook, padding=10)
        self.tools = ttk.Frame(self.notebook, padding=10)
        self.results = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.simulation, text="  Simulações  ")
        self.notebook.add(self.tools, text="  Todas as ferramentas  ")
        self.notebook.add(self.results, text="  Resultados  ")
        self._build_simulation()
        self._build_tools()
        self._build_results()
        console = ttk.Frame(panels, padding=8)
        panels.add(console, weight=2)
        toolbar = ttk.Frame(console)
        toolbar.pack(fill="x")
        self.status = tk.StringVar(value="Pronto para executar.")
        ttk.Label(toolbar, textvariable=self.status, style="Section.TLabel").pack(
            side="left", fill="x", expand=True
        )
        self.cancel_button = ttk.Button(
            toolbar, text="Cancelar execução", state="disabled", command=self.cancel
        )
        self.cancel_button.pack(side="right")
        ttk.Button(toolbar, text="Salvar último log…", command=self.save_log).pack(
            side="right", padx=5
        )
        self.progress = ttk.Progressbar(console, mode="indeterminate")
        self.progress.pack(fill="x", pady=5)
        body = ttk.Frame(console)
        body.pack(fill="both", expand=True)
        self.console = tk.Text(
            body,
            height=7,
            wrap="word",
            state="disabled",
            background="#12212c",
            foreground="#e4edf3",
            insertbackground="white",
            font=("Monospace", 10),
            padx=10,
            pady=8,
        )
        scroll = ttk.Scrollbar(body, command=self.console.yview)
        self.console.configure(yscrollcommand=scroll.set)
        self.console.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.refresh_projects()
        self._poll_id = window.after(100, self.poll)

    def _build_simulation(self):
        """Ofereça seleção múltipla e controles de recursos para o comando batch."""
        tab = self.simulation
        actions = ttk.Frame(tab, padding=(8, 4))
        actions.pack(side="bottom", fill="x")
        holder = ttk.Frame(tab)
        holder.pack(fill="both", expand=True)
        canvas = tk.Canvas(holder, height=350, borderwidth=0, highlightthickness=0, background="#f4f6f8")
        scrollbar = ttk.Scrollbar(holder, command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.simulation = ttk.Frame(canvas)
        item = canvas.create_window((0, 0), window=self.simulation, anchor="nw")
        self.simulation.bind("<Configure>", lambda _:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e:canvas.itemconfigure(item,width=e.width))
        ttk.Label(
            self.simulation,
            text="Selecione um ou mais itens em cada lista (Ctrl/Shift). O lote combina as seleções.",
        ).pack(anchor="w")
        lists = ttk.Frame(self.simulation)
        lists.pack(fill="both", expand=True)
        for i in range(3):
            lists.columnconfigure(i, weight=1, uniform="selection")
        lists.rowconfigure(0, weight=1)
        self.projects = MultiSelect(lists, "Foguetes")
        self.scenarios = MultiSelect(lists, "Cenários")
        self.atmospheres = MultiSelect(lists, "Atmosferas independentes")
        for i, selector in enumerate((self.projects, self.scenarios, self.atmospheres)):
            selector.grid(row=0, column=i, sticky="nsew")
        self.projects.listbox.bind("<<ListboxSelect>>", self.refresh_atmospheres)
        self.scenarios.populate(
            [(s, SCENARIO_NAMES.get(s, s)) for s in SCENARIOS], ["nominal"]
        )
        settings = ttk.Frame(self.simulation, padding=(8, 5))
        settings.pack(fill="x")
        self.analysis = tk.StringVar(value="Determinística")
        self.jobs = tk.StringVar(value=str(min(os.cpu_count() or 1, 2)))
        self.workers = tk.StringVar(value="1")
        self.samples = tk.StringVar(value="100")
        self.profile = tk.StringVar(value="debug")
        self.offline = tk.BooleanVar(value=False)
        self.pdf = tk.BooleanVar(value=True)
        controls = [
            ("Análise", self.analysis, ("Determinística", "Monte Carlo", "Ambas")),
            ("Estudos simultâneos", self.jobs, None),
            ("Workers / campanha", self.workers, None),
            ("Casos Monte Carlo", self.samples, None),
            ("Perfil", self.profile, ("debug", "development", "official")),
        ]
        for column, (label, value, choices) in enumerate(controls):
            ttk.Label(settings, text=label).grid(
                row=0, column=column, sticky="w", padx=4
            )
            widget = (
                ttk.Combobox(
                    settings,
                    textvariable=value,
                    values=choices,
                    state="readonly",
                    width=18,
                )
                if choices
                else ttk.Entry(settings, textvariable=value, width=12)
            )
            widget.grid(row=1, column=column, sticky="ew", padx=4, pady=4)
            settings.columnconfigure(column, weight=1)
        flags = ttk.Frame(self.simulation, padding=(8, 0))
        flags.pack(fill="x")
        ttk.Checkbutton(
            flags, text="Somente dados locais / offline", variable=self.offline
        ).pack(side="left")
        ttk.Checkbutton(flags, text="Gerar PDF dos voos", variable=self.pdf).pack(
            side="left", padx=12
        )
        ttk.Label(
            self.simulation,
            text=f"Limite: estudos × workers ≤ {min(os.cpu_count() or 1, 6)} CPUs. ISA usa vento zero como referência; métodos remotos exigem dados disponíveis.",
        ).pack(anchor="w", padx=8, pady=4)
        ttk.Label(
            self.simulation,
            text="Importação pendente pode exigir conversão, escolha numérica ou dado externo. Consulte sources/conversion.json.",
        ).pack(anchor="w", padx=8)
        self.run_button = ttk.Button(
            actions,
            text="Executar simulações",
            style="Primary.TButton",
            command=self.run_simulations,
        )
        self.run_button.pack(side="left")
        self.check_button = ttk.Button(
            actions, text="Verificar entradas", command=self.check_projects
        )
        self.check_button.pack(side="left", padx=6)
        ttk.Button(
            actions, text="Copiar comando para HPC", command=self.copy_simulation
        ).pack(side="left")
        ttk.Button(
            actions,
            text="Guia de uso",
            command=lambda: self.open_path(
                Path(__file__).resolve().parents[1] / "Documentacao/COMO_USAR.md"
            ),
        ).pack(side="right")

    def _build_tools(self):
        """Gere campos para todos os comandos, inclusive os subcomandos de telemetria."""
        top = ttk.Frame(self.tools)
        top.pack(fill="x")
        ttk.Label(top, text="Ferramenta:").pack(side="left")
        self.tool_name = tk.StringVar(value=next(iter(self.spec_by_label)))
        self.tool_combo = ttk.Combobox(
            top,
            textvariable=self.tool_name,
            values=list(self.spec_by_label),
            state="readonly",
            width=58,
        )
        self.tool_combo.pack(side="left", fill="x", expand=True, padx=8)
        self.tool_combo.bind("<<ComboboxSelected>>", lambda _: self.render_form())
        ttk.Label(
            self.tools,
            text="Campos com * são obrigatórios. Opções e validações são as mesmas de simular.py.",
        ).pack(anchor="w", pady=5)
        holder = ttk.Frame(self.tools)
        holder.pack(fill="both", expand=True)
        canvas = tk.Canvas(
            holder, borderwidth=0, highlightthickness=0, background="#f4f6f8"
        )
        scrollbar = ttk.Scrollbar(holder, command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.form = ttk.Frame(canvas)
        item = canvas.create_window((0, 0), window=self.form, anchor="nw")
        self.form.bind(
            "<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(item, width=e.width))
        bottom = ttk.Frame(self.tools, padding=(0, 5))
        holder.pack_forget()
        bottom.pack(side="bottom", fill="x")
        holder.pack(fill="both", expand=True)
        self.tool_run = ttk.Button(
            bottom,
            text="Executar ferramenta",
            style="Primary.TButton",
            command=self.run_tool,
        )
        self.tool_run.pack(side="left")
        ttk.Button(bottom, text="Copiar comando para HPC", command=self.copy_tool).pack(
            side="left", padx=6
        )
        ttk.Button(bottom, text="Restaurar campos", command=self.render_form).pack(
            side="left"
        )

    def render_form(self):
        """Recrie um formulário a partir dos argumentos declarados, sem executá-los."""
        for child in self.form.winfo_children():
            child.destroy()
        self.fields = {}
        spec = self.spec_by_label[self.tool_name.get()]
        names = project_names(self.root)
        for row, action in enumerate(spec.actions):
            flag = isinstance(action, argparse._StoreTrueAction)
            default = action.default
            value = (
                bool(default)
                if flag
                else ""
                if default is None or default is argparse.SUPPRESS
                else str(default)
            )
            variable = tk.BooleanVar(value=value) if flag else tk.StringVar(value=value)
            self.fields[action.dest] = variable
            label = LABELS.get(action.dest, action.dest) + (
                " *" if action.required or not action.option_strings else ""
            )
            ttk.Label(self.form, text=label).grid(
                row=row, column=0, sticky="nw", padx=(2, 12), pady=6
            )
            if flag:
                ttk.Checkbutton(self.form, variable=variable).grid(
                    row=row, column=1, sticky="w"
                )
                continue
            choices = action.choices or (
                names
                if action.dest == "project" and spec.path != ("import-rocket",)
                else list(SCENARIOS)
                if action.dest == "scenario"
                else None
            )
            widget = (
                ttk.Combobox(self.form, textvariable=variable, values=list(choices))
                if choices
                else ttk.Entry(self.form, textvariable=variable)
            )
            widget.grid(row=row, column=1, sticky="ew", pady=5)
            if (
                action.dest == "project"
                and names
                and not variable.get()
                and spec.path != ("import-rocket",)
            ):
                variable.set(names[0])
            if action.type is Path:
                ttk.Button(
                    self.form,
                    text="Escolher…",
                    command=lambda a=action, v=variable: self.choose_path(
                        spec, a.dest, v
                    ),
                ).grid(row=row, column=2, padx=5)
            elif action.help:
                ttk.Label(self.form, text=action.help, wraplength=260).grid(
                    row=row, column=2, sticky="w", padx=6
                )
        self.form.columnconfigure(1, weight=1)

    def _build_results(self):
        """Liste runs por foguete e abra seus artefatos sem alterar resultados."""
        top = ttk.Frame(self.results)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="Foguete:").pack(side="left")
        self.result_project = tk.StringVar()
        self.result_combo = ttk.Combobox(
            top, textvariable=self.result_project, state="readonly"
        )
        self.result_combo.pack(side="left", fill="x", expand=True, padx=8)
        self.result_combo.bind("<<ComboboxSelected>>", lambda _: self.refresh_results())
        ttk.Button(top, text="Atualizar", command=self.refresh_results).pack(
            side="left"
        )
        table = ttk.Frame(self.results)
        table.pack(fill="both", expand=True)
        self.result_tree = ttk.Treeview(
            table,
            columns=("name", "kind", "status"),
            show="headings",
            selectmode="browse",
            height=7,
        )
        for key, label, width in [
            ("name", "Execução", 500),
            ("kind", "Tipo", 130),
            ("status", "Estado", 160),
        ]:
            self.result_tree.heading(key, text=label)
            self.result_tree.column(key, width=width, minwidth=80)
        scroll = ttk.Scrollbar(table, command=self.result_tree.yview)
        self.result_tree.configure(yscrollcommand=scroll.set)
        self.result_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.result_tree.bind("<Double-1>", lambda _: self.open_result("gallery"))
        actions = ttk.Frame(self.results, padding=(0, 8))
        actions.pack(fill="x")
        for label, kind in [
            ("Abrir pasta", "folder"),
            ("Abrir gráficos / relatório", "gallery"),
            ("Abrir log / manifesto", "log"),
        ]:
            ttk.Button(
                actions, text=label, command=lambda k=kind: self.open_result(k)
            ).pack(side="left", padx=(0, 6))
        self.result_paths = {}

    def refresh_projects(self, *, reset_form=False):
        """Atualize listas ao trocar workspace, sem importar projetos ou buscar dados."""
        names = project_names(self.root)
        selected = self.projects.selected()
        defaults = selected or (["neblina_1"] if "neblina_1" in names else names[:1])
        rows = []
        import yaml

        for name in names:
            model = self.root / "Projetos" / name / "config/model.yaml"
            note = ""
            if model.is_file():
                try:
                    document = yaml.safe_load(model.read_text(encoding="utf-8")) or {}
                    if not isinstance(document, dict) or not isinstance(
                        document.get("model", {}), dict
                    ):
                        raise ValueError("model.yaml deve conter um mapeamento")
                    if document.get("model", {}).get("pending_import"):
                        note = " · importação incompleta"
                except (OSError, ValueError, yaml.YAMLError):
                    note = " · verificar configuração"
            rows.append((name, name + note))
        self.projects.populate(rows, defaults)
        self.refresh_atmospheres()
        self.result_combo.configure(values=names)
        if self.result_project.get() not in names:
            self.result_project.set(
                defaults[0]
                if defaults and defaults[0] in names
                else names[0]
                if names
                else ""
            )
        if reset_form or not self.fields:
            self.render_form()
        self.refresh_results()

    def refresh_atmospheres(self, _event=None):
        """Mostre métodos independentes e perfis locais dos foguetes selecionados."""
        selected = self.atmospheres.selected() or ["configured"]
        paths = [self.root / "Projetos" / name for name in self.projects.selected()]
        self.atmospheres.populate(menu_methods(paths), selected)

    def simulation_arguments(self):
        """Valide a seleção e produza exatamente uma chamada batch da CLI."""
        projects, scenarios, atmospheres = (
            self.projects.selected(),
            self.scenarios.selected(),
            self.atmospheres.selected(),
        )
        if not projects or not scenarios or not atmospheres:
            raise ValueError(
                "Selecione ao menos um foguete, um cenário e uma atmosfera."
            )
        limit = min(os.cpu_count() or 1, 6)
        jobs, workers, samples = (
            int(self.jobs.get()),
            int(self.workers.get()),
            int(self.samples.get()),
        )
        if not 1 <= jobs <= limit or not 1 <= workers or jobs * workers > limit:
            raise ValueError(f"Estudos × workers deve estar entre 1 e {limit} CPUs.")
        if not 1 <= samples <= 20000:
            raise ValueError("Casos Monte Carlo deve estar entre 1 e 20000.")
        analysis = {
            "Determinística": "deterministic",
            "Monte Carlo": "mc",
            "Ambas": "both",
        }[self.analysis.get()]
        spec = next(s for s in self.specs if s.path == ("batch",))
        return command_arguments(
            self.root,
            spec,
            dict(
                projects=projects,
                scenarios=",".join(scenarios),
                atmospheres=",".join(atmospheres),
                analysis=analysis,
                jobs=str(jobs),
                workers=str(workers),
                samples=str(samples),
                profile=self.profile.get(),
                offline=self.offline.get(),
                no_report=not self.pdf.get(),
            ),
        )

    def run_simulations(self):
        """Inicie o estudo guiado e apresente erros de preenchimento na janela."""
        try:
            self.execute(self.simulation_arguments())
        except (ValueError, KeyError, tk.TclError) as exc:
            messagebox.showerror("Confira o estudo", str(exc), parent=self.window)

    def check_projects(self):
        """Enfileire a verificação local de cada foguete marcado, sem meteorologia."""
        names = self.projects.selected()
        if not names:
            messagebox.showerror(
                "Verificar entradas", "Selecione um foguete.", parent=self.window
            )
            return
        if self.session and self.session.running:
            return
        self.pending = [["check", name] for name in names[1:]]
        self.execute(["check", names[0]])

    def run_tool(self):
        """Execute qualquer comando através do formulário gerado pelo parser."""
        try:
            spec = self.spec_by_label[self.tool_name.get()]
            self.execute(
                command_arguments(
                    self.root, spec, {k: v.get() for k, v in self.fields.items()}
                )
            )
        except (ValueError, KeyError, tk.TclError) as exc:
            messagebox.showerror("Confira os campos", str(exc), parent=self.window)

    def execute(self, argv):
        """Inicie processo isolado; nunca execute o solver na thread gráfica."""
        if self.session and self.session.running:
            raise ValueError(
                "Aguarde ou cancele o estudo atual antes de iniciar outro."
            )
        session = CommandSession(self.root, argv)
        self.session = session
        self.sessions.append(session)
        self.append("\n$ " + display_command(self.root, argv) + "\n")
        self.set_busy(True)
        self.progress.start(15)
        self.status.set("Iniciando execução…")
        session.start()

    def poll(self):
        """Atualize logs/estado no Tk; processos e leitores não manipulam widgets."""
        if self.session:
            self.append(self.session.read_output())
            if self.session.running:
                elapsed = __import__("time").time() - self.session.started.timestamp()
                self.status.set(
                    ("Cancelando" if self.session.cancel_requested else "Em execução")
                    + f" · {elapsed:.0f} s"
                )
            elif self.session.returncode is not None and not getattr(
                self.session, "shown", False
            ):
                self.session.shown = True
                # Consuma blocos finais antes de anunciar a conclusão.
                while True:
                    text = self.session.read_output()
                    if not text:
                        break
                    self.append(text)
                code = self.session.returncode
                self.status.set(
                    "Concluído."
                    if code == 0
                    else "Cancelado."
                    if self.session.cancel_requested
                    else f"Execução com pendências ou erro (código {code}). Consulte o log."
                )
                self.append(f"\nProcesso encerrado: código {code}.\n")
                for path in self.session.saved_logs:
                    self.append("Log salvo: " + str(path) + "\n")
                if self.session.error:
                    self.append(self.session.error + "\n")
                self.progress.stop()
                self.set_busy(False)
                if self.session.projects:
                    self.result_project.set(self.session.projects[0])
                self.refresh_projects()
                if self.pending and not self.closing:
                    self.execute(self.pending.pop(0))
        if self.closing and not (self.session and self.session.running):
            for session in self.sessions:
                session.close()
            self.window.destroy()
            return
        self._poll_id = self.window.after(100, self.poll)

    def append(self, text):
        """Mantenha o console limitado a 200 mil caracteres; o log integral fica em disco."""
        if not text:
            return
        self.console.configure(state="normal")
        self.console.insert("end", text)
        count = self.console.count("1.0", "end-1c", "chars")[0]
        if count > 200000:
            self.console.delete("1.0", f"1.0+{count - 200000}c")
        self.console.see("end")
        self.console.configure(state="disabled")

    def set_busy(self, busy):
        """Impeça comandos simultâneos na janela; o paralelismo pertence ao lote."""
        state = "disabled" if busy else "normal"
        for widget in (
            self.run_button,
            self.check_button,
            self.tool_run,
            self.workspace_button,
        ):
            widget.configure(state=state)
        self.cancel_button.configure(state="normal" if busy else "disabled")

    def cancel(self):
        """Interrompa a chamada atual e descarte verificações ainda enfileiradas."""
        self.pending.clear()
        if self.session:
            self.session.cancel()

    def on_close(self):
        """Aguarde o encerramento dos cálculos antes de destruir a janela."""
        self.closing = True
        self.cancel()
        self.status.set("Encerrando processos e salvando logs…")

    def copy_argv(self, argv):
        """Copie a chamada da CLI para terminal, script Slurm ou sessão SSH."""
        self.window.clipboard_clear()
        self.window.clipboard_append(display_command(self.root, argv, portable=True))
        self.status.set(
            "Comando copiado. Execute na raiz do repositório no destino; ajuste caminhos externos."
        )

    def copy_simulation(self):
        """Copie a configuração guiada após validar os campos locais."""
        try:
            self.copy_argv(self.simulation_arguments())
        except (ValueError, KeyError, tk.TclError) as exc:
            messagebox.showerror("Confira o estudo", str(exc), parent=self.window)

    def copy_tool(self):
        """Copie qualquer comando preenchido na aba de ferramentas."""
        try:
            self.copy_argv(
                command_arguments(
                    self.root,
                    self.spec_by_label[self.tool_name.get()],
                    {k: v.get() for k, v in self.fields.items()},
                )
            )
        except ValueError as exc:
            messagebox.showerror("Confira os campos", str(exc), parent=self.window)

    def choose_workspace(self):
        """Troque o workspace apenas quando não houver processo ativo."""
        if self.session and self.session.running:
            return
        path = filedialog.askdirectory(
            parent=self.window, title="Pasta que contém Projetos/", initialdir=self.root
        )
        if not path:
            return
        if not (Path(path) / "Projetos").is_dir():
            messagebox.showerror(
                "Pasta inválida",
                "Escolha a pasta que contém Projetos/.",
                parent=self.window,
            )
            return
        self.root = Path(path).resolve()
        self.workspace.set(str(self.root))
        self.refresh_projects(reset_form=True)

    def choose_path(self, spec, key, variable):
        """Use diálogos de arquivo/pasta de acordo com a entrada real do comando."""
        options = dict(
            parent=self.window, initialdir=self.root, title=LABELS.get(key, key)
        )
        is_file = (
            key in {"file", "metadata", "configuration", "jar"}
            or key == "source"
            and spec.path == ("telemetry", "audit")
        )
        if key == "output" and spec.path == ("import-ork",):
            value = filedialog.asksaveasfilename(**options, defaultextension=".yaml")
        elif is_file:
            value = filedialog.askopenfilename(**options)
        else:
            value = filedialog.askdirectory(**options, mustexist=key != "output")
        if value:
            variable.set(value)

    def refresh_results(self):
        """Releia estados de runs existentes, sem abrir arquivos automaticamente."""
        self.result_tree.delete(*self.result_tree.get_children())
        self.result_paths = {}
        if not self.result_project.get():
            return
        try:
            rows = list_results(self.root, self.result_project.get())
        except (OSError, ValueError) as exc:
            self.append("Erro ao listar resultados: " + str(exc) + "\n")
            return
        for index, row in enumerate(rows):
            key = str(index)
            self.result_tree.insert(
                "", "end", iid=key, values=(row["name"], row["kind"], row["status"])
            )
            self.result_paths[key] = row["path"]

    def open_result(self, kind):
        """Abra galeria/relatório ou manifesto por solicitação explícita do usuário."""
        selection = self.result_tree.selection()
        if not selection:
            messagebox.showinfo(
                "Resultados", "Selecione uma execução na lista.", parent=self.window
            )
            return
        folder = self.result_paths[selection[0]]
        candidates = (
            ["plots/index.html", "report.html", "relatorio.pdf", "evidence_report.pdf"]
            if kind == "gallery"
            else [
                "console.log",
                "batch.json",
                "run.json",
                "manifest.json",
                "report.json",
            ]
            if kind == "log"
            else []
        )
        target = next(
            (folder / name for name in candidates if (folder / name).is_file()), folder
        )
        self.open_path(target)

    def open_path(self, path):
        """Abra um artefato com o aplicativo local, sem executar comandos via shell."""
        path = Path(path).resolve()
        if not path.exists():
            messagebox.showerror("Arquivo indisponível", str(path), parent=self.window)
            return
        try:
            if path.suffix == ".html":
                webbrowser.open(path.as_uri())
            elif os.name == "nt":
                os.startfile(path)
            else:
                subprocess.Popen(
                    ["open" if sys.platform == "darwin" else "xdg-open", str(path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except OSError as exc:
            messagebox.showerror("Não foi possível abrir", str(exc), parent=self.window)

    def save_log(self):
        """Exporte o log integral da última chamada, inclusive quando ela falhou."""
        if not self.session or not self.session.log.exists():
            messagebox.showinfo(
                "Log", "Ainda não há log de execução.", parent=self.window
            )
            return
        folder = (
            self.root
            / "Projetos"
            / (self.projects.selected() or [""])[0]
            / "Resultados"
        )
        path = filedialog.asksaveasfilename(
            parent=self.window,
            title="Salvar último log",
            initialdir=folder if folder.exists() else self.root,
            initialfile="console.log",
            defaultextension=".log",
        )
        if path:
            try:
                shutil.copyfile(self.session.log, path)
            except OSError as exc:
                messagebox.showerror(
                    "Não foi possível salvar", str(exc), parent=self.window
                )


def launch(root: Path) -> int:
    """Abra o desktop ou explique ausência de display; CLI permanece independente."""
    if not (root / "Projetos").is_dir():
        print("Repositório inválido: não há Projetos/ em " + str(root), file=sys.stderr)
        return 2
    try:
        window = tk.Tk()
    except tk.TclError as exc:
        print(
            "Não foi possível abrir a GUI: "
            + str(exc)
            + ". Use uma sessão gráfica local; em SSH/HPC execute Projetos/simular.py.",
            file=sys.stderr,
        )
        return 2
    DesktopApp(window, root)
    window.mainloop()
    return 0
