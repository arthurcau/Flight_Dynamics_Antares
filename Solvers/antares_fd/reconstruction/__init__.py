"""Leitura, reconstrução e comparação de voos observados."""
from .audit import audit_dataset, classify_gps
from .telemetry import ParsedTelemetry, TelemetryParseError, parse_telemetry_log
from .models import ModelVariant, load_model_variants, parse_model_variants
from .residuals import Alignment, ComparisonBasis, compare_time_series, summarize_residuals

__all__ = ["ParsedTelemetry", "TelemetryParseError", "audit_dataset", "classify_gps",
           "parse_telemetry_log", "ModelVariant", "load_model_variants", "parse_model_variants",
           "Alignment", "ComparisonBasis", "compare_time_series", "summarize_residuals"]
