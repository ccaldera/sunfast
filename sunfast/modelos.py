from dataclasses import dataclass


@dataclass(frozen=True)
class Usuario:
    """Identidad que viaja ligada al token. La empresa SIEMPRE sale de aquí."""

    email: str
    nombre: str
    empresa: str | None  # None para rol "equipo"
    rol: str  # "cliente" | "equipo"

    @property
    def es_equipo(self) -> bool:
        return self.rol == "equipo"
