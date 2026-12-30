"""Trava única das métricas derivadas.

Dados reais ficam no schema `public`; dados sintéticos, no schema `synthetic`.
Com DERIVED_METRICS_ENABLED=false, a análise só enxerga o sintético.
"""

from app.config import get_settings

REAL = "public"
SYNTHETIC = "synthetic"


class DerivedMetricsDisabled(RuntimeError):
    pass


def derived_enabled() -> bool:
    return get_settings().derived_metrics_enabled


def analysis_schema() -> str:
    return REAL if derived_enabled() else SYNTHETIC


def require_derived(schema: str) -> None:
    if schema != SYNTHETIC and not derived_enabled():
        raise DerivedMetricsDisabled(
            "DERIVED_METRICS_ENABLED=false: análise permitida apenas sobre a base sintética."
        )
