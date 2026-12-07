"""Modelos de datos utilizados en el modulo."""

from pydantic import BaseModel


class TipoCambio(BaseModel):
    """Estructura de datos de tipo de cambio."""
    tiempo:    str
    casa:      str
    tc_compra: float
    tc_venta:  float
    spread:    str
    duracion:  str
