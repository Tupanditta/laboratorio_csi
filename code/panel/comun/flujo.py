"""Formato de los datos en vivo (*Server-Sent Events*)."""

import json


def evento(tipo: str, datos: dict) -> str:
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    return f"event: {tipo}\ndata: {texto}\n\n"
