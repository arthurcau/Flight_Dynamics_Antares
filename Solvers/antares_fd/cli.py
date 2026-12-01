"""Command line entry point for Antares Flight Dynamics campaigns."""

from __future__ import annotations

import argparse
import os
from pathlib import Path


MC_CAMPAIGN_ENVIRONMENT_KEYS = (
    "ANTARES_CAMPAIGN_DIR", "ANTARES_CAMPAIGN_ACTIVE", "ANTARES_CAMPAIGN_RUN_ID",
    "ANTARES_COMPACT_OUTPUTS", "ANTARES_CURRENT_SCENARIO", "ANTARES_MC_SCENARIO",
    "ANTARES_MC_TARGET", "ANTARES_MC_PROFILE", "ANTARES_MC_WORKERS", "ANTARES_MC_MAX",
)


def _project(root: Path, name: str) -> Path:
    """Localize o foguete selecionado em Projetos/."""
    from antares_fd.config.project import project_path
    try:
        return project_path(root, name)
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc


def _run_script(project_dir: Path) -> None:
    """Execute Monte Carlo pelas entradas congeladas da campanha ativa."""
    from antares_fd.config import load_project_config
    from antares_fd.simulation.monte_carlo import execute_monte_carlo
    campaign = os.environ.get("ANTARES_CAMPAIGN_DIR")
    inputs = Path(campaign) / "config_snapshot" if campaign else project_dir
    if not (inputs / "config").is_dir():
        inputs = project_dir
    execute_monte_carlo(load_project_config(inputs), inputs,
                        workspace_root=project_dir.parents[1], project_name=project_dir.name,
                        archive_atmospheres=True)


def build_parser() -> argparse.ArgumentParser:
    """Declare comandos e opções compartilhados pelo terminal e pela GUI.

    Construir o parser não executa solvers nem importa a biblioteca gráfica.
    A GUI lê esta declaração para oferecer todos os comandos e validar entradas.
    """
    parser = argparse.ArgumentParser(prog="simular.py")
    parser.add_argument("--repo-root", type=Path, help="repositório com Projetos/ e Solvers/ (ou defina ANTARES_FD_ROOT)")
    subparsers = parser.add_subparsers(dest="command", required=True)
    mc = subparsers.add_parser("mc", help="executar Monte Carlo, com opção de retomada")
    mc.add_argument("project")
    mc.add_argument("--scenario", default="nominal", choices=("nominal", "ballistic", "main_at_apogee", "only_reefing", "drogue_only"))
    mc.add_argument("--scenarios", help="lista de cenários separados por vírgula, com população comum")
    mc.add_argument("--profile", default="development")
    mc.add_argument("--resume", metavar="CAMPAIGN_ID")
    mc.add_argument("--workers", type=int)
    mc.add_argument("--all-scenarios", action="store_true", help="executar os cenários declarados com população comum")
    mc.add_argument("--samples", type=int, help="quantidade de casos (1–20000)")
    mc.add_argument("--atmospheres", "--atmosphere", help="métodos separados por vírgula: configured,MAGI,ISA,GFS,profile:Atmosferas/<pasta>")
    mc.add_argument("--jobs", type=int, help="campanhas simultâneas (jobs × workers limitado a 6 CPUs)")
    mc.add_argument("--offline", action="store_true", help="reprocessar dados locais sem consultas de rede")
    report = subparsers.add_parser("report", help="gerar PDF de uma campanha existente")
    report.add_argument("run_id")
    report.add_argument("--project", default="neblina_1")
    archive = subparsers.add_parser("archive", help="compactar uma campanha concluída")
    archive.add_argument("campaign_id")
    archive.add_argument("--project", default="neblina_1")
    telemetry = subparsers.add_parser("telemetry", help="analisar dados de voo observados")
    telemetry_subparsers = telemetry.add_subparsers(dest="telemetry_command", required=True)
    telemetry_audit = telemetry_subparsers.add_parser("audit", help="verificar dados brutos sem alterá-los")
    telemetry_audit.add_argument("project")
    telemetry_audit.add_argument("--metadata", type=Path, help="dataset metadata YAML (defaults to the project's telemetry metadata)")
    telemetry_audit.add_argument("--source", type=Path, help="override the raw source path declared by the metadata")
    telemetry_audit.add_argument("--output", type=Path, help="output directory (must not already exist)")
    telemetry_process = telemetry_subparsers.add_parser("process", help="reconstruir um trecho de voo auditado")
    telemetry_process.add_argument("project")
    telemetry_process.add_argument("--audit", type=Path, required=True, help="verified telemetry audit directory")
    telemetry_process.add_argument("--section", help="section marker (default: sole marker in project metadata)")
    telemetry_process.add_argument("--output", type=Path, help="pasta nova dentro dos resultados do foguete")
    run = subparsers.add_parser("run", help="simular um voo e gerar resultados")
    run.add_argument("project")
    run.add_argument("--scenario", default="nominal")
    run.add_argument("--no-report", action="store_true")
    run.add_argument("--reference-atmosphere", action="store_true", help="selecionar explicitamente atmosfera padrão sem vento (teste offline, não reconstrução meteorológica)")
    run.add_argument("--scenarios", help="cenários separados por vírgula")
    run.add_argument("--atmospheres", "--atmosphere", help="métodos separados por vírgula; ISA seleciona explicitamente vento zero")
    run.add_argument("--jobs", type=int, help="voos simultâneos (máximo 6 CPUs)")
    run.add_argument("--offline", action="store_true")
    batch = subparsers.add_parser("batch", help="executar projetos × cenários × atmosferas em paralelo")
    batch.add_argument("projects", nargs="+")
    batch.add_argument("--analysis", choices=("deterministic", "mc", "both"), default="deterministic")
    batch.add_argument("--scenarios", default="nominal", help="lista separada por vírgula")
    batch.add_argument("--atmospheres", "--atmosphere", default="configured", help="lista separada por vírgula; nenhum fallback entre métodos")
    batch.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 2), help="estudos simultâneos; use 1 em máquinas pequenas")
    batch.add_argument("--workers", type=int, default=1, help="workers por campanha MC; jobs × workers ≤ 6")
    batch.add_argument("--samples", type=int, default=100)
    batch.add_argument("--profile", default="debug")
    batch.add_argument("--no-report", action="store_true")
    batch.add_argument("--offline", action="store_true")
    check = subparsers.add_parser("check", aliases=["validate"], help="verificar entradas sem buscar meteorologia")
    check.add_argument("project")
    importer = subparsers.add_parser("import-ork", help="ler OpenRocket e salvar inventário para revisão")
    importer.add_argument("file", type=Path)
    importer.add_argument("--output", type=Path, required=True)
    design = subparsers.add_parser("import-rocket", help="converter OpenRocket .ork ou RASAero .CDX1 para um novo projeto RocketPy")
    design.add_argument("file", type=Path)
    design.add_argument("--project", required=True, help="nome da nova pasta em Projetos/")
    design.add_argument("--configuration", type=Path, help="YAML com dados complementares e arquivos de curvas")
    complete = subparsers.add_parser("complete-ork", help="concluir importação ORK com cálculo OpenRocket e uma simulação salva")
    complete.add_argument("project")
    complete.add_argument("--simulation", required=True, help="nome exato da simulação salva selecionada")
    complete.add_argument("--launch-project", required=True, help="projeto com condições de lançamento explicitamente escolhidas")
    engine = complete.add_mutually_exclusive_group(required=True)
    engine.add_argument("--jar", type=Path, help="JAR oficial OpenRocket 24.12; usado somente na conversão")
    engine.add_argument("--engine-export", type=Path, help="exportação nativa prévia com metadados e hashes")
    complete.add_argument("--sampling-rate", type=float, default=100., help="frequência numérica de avaliação da recuperação, Hz")
    reference = subparsers.add_parser("reference", help="simular uma referência identificada para comparação com voo observado")
    reference.add_argument("project")
    reference.add_argument("--variant", required=True)
    reference.add_argument("--output", type=Path, required=True)
    replay = subparsers.add_parser("replay", help="repetir referência com entradas e atmosfera arquivadas")
    replay.add_argument("archive", type=Path)
    replay.add_argument("--output", type=Path, required=True)
    postprocess = subparsers.add_parser("postprocess", help="redesenhar gráficos offline em uma pasta nova")
    postprocess.add_argument("source", type=Path, help="pasta de execução com dados do pós-processamento")
    postprocess.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Valide argumentos e execute comandos usando os mesmos solvers em HPC/desktop."""
    parser = build_parser()
    args = parser.parse_args(argv)
    root = Path(args.repo_root or os.environ.get("ANTARES_FD_ROOT") or Path(__file__).resolve().parents[2]).resolve()
    is_matrix = args.command == "batch" or (
        args.command in {"run", "mc"} and (
            args.atmospheres is not None or args.jobs is not None or args.offline
            or (args.command == "run" and args.scenarios is not None)
        )
    )
    if is_matrix:
        from antares_fd.simulation.batch import execute_batch
        from antares_fd.simulation.scenarios import SCENARIOS
        if getattr(args, "resume", None):
            parser.error("--resume reutiliza a atmosfera arquivada; retome sem --atmospheres/--jobs/--offline.")
        if getattr(args, "reference_atmosphere", False):
            parser.error("Para um lote de referência, selecione --atmospheres ISA (vento zero explícito).")
        if getattr(args, "all_scenarios", False) and args.scenarios:
            parser.error("Selecione --scenarios ou --all-scenarios, separadamente.")
        scenario_names = (
            list(SCENARIOS) if getattr(args, "all_scenarios", False)
            else (getattr(args, "scenarios", None) or getattr(args, "scenario", "nominal")).split(",")
        )
        try:
            result = execute_batch(
                root, args.projects if args.command == "batch" else [args.project],
                scenarios=[name.strip() for name in scenario_names],
                atmospheres=[name.strip() for name in (args.atmospheres or "configured").split(",")],
                analysis=args.analysis if args.command == "batch" else "mc" if args.command == "mc" else "deterministic",
                jobs=args.jobs if args.jobs is not None else min(os.cpu_count() or 1, 2),
                workers=args.workers if getattr(args, "workers", None) is not None else 1,
                samples=args.samples if getattr(args, "samples", None) is not None else 100,
                profile=getattr(args, "profile", "debug"),
                report=not getattr(args, "no_report", False), offline=args.offline,
            )
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        return result["exit_code"]
    if args.command == "postprocess":
        from antares_fd.reporting.postprocess import reprocess
        source, destination = args.source.resolve(), args.output.resolve()
        results = next((parent for parent in (source, *source.parents)
                        if parent.name == "Resultados" and parent.parent.parent == root / "Projetos"), None)
        if results is None:
            parser.error("A origem deve estar em Projetos/<foguete>/Resultados/<run>/.")
        if destination == results or not destination.is_relative_to(results):
            parser.error("Os gráficos devem ficar numa nova run em " + str(results))
        try:
            print(reprocess(source, destination))
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        return 0
    if args.command == "run":
        from antares_fd.simulation.execute import execute_run
        try:
            options = {"reference_atmosphere": True} if args.reference_atmosphere else {}
            output = execute_run(root, args.project, scenario=args.scenario, report=not args.no_report, **options)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(output)
        return 0
    if args.command in {"check", "validate"}:
        import json
        from antares_fd.config.check import validate_project
        result = validate_project(root, args.project)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["valid"] else 1
    if args.command == "import-ork":
        import yaml
        from antares_fd.config.openrocket import parse_openrocket
        report = parse_openrocket(args.file.read_bytes())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            yaml.safe_dump(report, stream, allow_unicode=True, sort_keys=False)
        print(args.output)
        return 0
    if args.command == "import-rocket":
        from antares_fd.config.design_import import import_design
        try:
            output, report = import_design(root, args.file, args.project, configuration=args.configuration)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(output)
        print("Conversão: " + report["status"])
        print("Relatório: " + str(output / "sources/conversion.json"))
        return 0 if report["ready_to_simulate"] else 2
    if args.command == "complete-ork":
        from antares_fd.config.openrocket_completion import complete_openrocket_project
        try:
            output = complete_openrocket_project(root,args.project,simulation_name=args.simulation,
                launch_project=args.launch_project,jar=args.jar,engine_export=args.engine_export,sampling_rate=args.sampling_rate)
        except (ValueError,OSError) as exc:
            parser.error(str(exc))
        print("Conversão concluída. Registro e backup: " + str(output))
        return 0
    if args.command == "reference":
        from antares_fd.reconstruction.models import load_model_variants
        from antares_fd.reconstruction.reference import run_current_reference
        project = _project(root, args.project)
        variants = load_model_variants(project / "reconstruction/model_variants.yaml")
        if args.variant not in variants:
            parser.error("Variante não declarada no projeto.")
        print(run_current_reference(project, variants[args.variant], args.output))
        return 0
    if args.command == "replay":
        from antares_fd.reconstruction.reference import replay_archived_reference
        print(replay_archived_reference(args.archive, args.output))
        return 0
    if not (root / "Projetos").is_dir():
        parser.error(f"No Projetos/ directory below {root}; pass --repo-root ou defina ANTARES_FD_ROOT")
    if args.command == "archive":
        project_dir = _project(root, args.project)
        from antares_fd.simulation.uq_campaign import MonteCarloCampaign, campaign_path_for

        try:
            campaign_path = campaign_path_for(root, project_dir.name, args.campaign_id)
        except ValueError as exc:
            parser.error(str(exc))
        manifest_path = campaign_path / "manifest.json"
        if manifest_path.is_symlink():
            parser.error(f"Campaign manifest cannot be a symlink: {manifest_path}")
        if not manifest_path.is_file():
            raise SystemExit(f"Campaign manifest not found: {manifest_path}")
        campaign = MonteCarloCampaign(project_dir.name, root, campaign_id=args.campaign_id)
        print(campaign.archive())
        return 0
    if args.command == "report":
        from antares_fd.reporting.pdf_report import FlightDynamicsReport
        from antares_fd.simulation.uq_campaign import campaign_path_for

        project_dir = _project(root, args.project)
        try:
            campaign_path = campaign_path_for(root, project_dir.name, args.run_id)
        except ValueError as exc:
            parser.error(str(exc))
        if not campaign_path.exists():
            raise SystemExit(f"Campaign not found: {campaign_path}")
        output = campaign_path / "evidence_report.pdf"
        FlightDynamicsReport.from_artifacts(campaign_path, project_dir=project_dir).generate(output)
        print(output)
        return 0
    if args.command == "telemetry":
        project_dir = _project(root, args.project)
        if args.telemetry_command == "audit":
            from antares_fd.reconstruction.audit_files import audit_project

            output = audit_project(
                project_dir,
                repo_root=root,
                metadata_path=args.metadata,
                source_path=args.source,
                output_dir=args.output,
            )
        else:
            import yaml

            from antares_fd.reconstruction.artifacts import process_audit_section

            metadata_path = project_dir / "telemetry" / "metadata" / "dataset.yaml"
            metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
            markers = metadata.get("section_markers", [])
            if args.section is None and len(markers) != 1:
                raise SystemExit("Pass --section when project metadata does not declare exactly one marker")
            section = args.section or markers[0]
            output = process_audit_section(
                args.audit,
                repo_root=root,
                section_marker=section,
                output_dir=args.output,
            )
        print(output)
        return 0
    if args.command != "mc":
        return 2
    from antares_fd.simulation.controller import run_campaign
    return run_campaign(root, _project(root, args.project), args, _run_script, parser)


if __name__ == "__main__":
    raise SystemExit(main())
