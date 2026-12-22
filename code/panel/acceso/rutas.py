"""Rutas bajo `/api/acceso`."""

import ipaddress
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from panel.acceso.logica import SESION_MS, Acceso, CredencialesIncorrectas, DemasiadosIntentos
from panel.comun.seccion import Papel, Usuario

# Con el prefijo `__Host-` el navegador exige que sea segura y de este servidor exacto.
COOKIE = "__Host-sesion"


class Credenciales(BaseModel):
    nombre: Annotated[str, Field(min_length=1, max_length=64)]
    contrasena: Annotated[str, Field(min_length=1, max_length=1024, repr=False)]


class QuienSoy(BaseModel):
    nombre: str
    papel: Papel


def _quien(usuario: Usuario) -> QuienSoy:
    return QuienSoy(nombre=usuario.nombre, papel=usuario.papel)


def origen_de(peticion: Request) -> str:
    """Dirección del dispositivo, para limitar los intentos (RNF-22).

    Tailscale Serve se conecta desde este mismo ordenador y añade la dirección real al
    final de X-Forwarded-For. Por verificar al desplegar (design.md, sección 10.3).
    """
    directo = peticion.client.host if peticion.client else "desconocido"
    if directo not in ("127.0.0.1", "::1"):
        return directo
    ultimo = peticion.headers.get("x-forwarded-for", "").rpartition(",")[2].strip()
    try:
        return str(ipaddress.ip_address(ultimo))
    except ValueError:
        return directo


def crear_rutas(acceso: Acceso) -> APIRouter:
    rutas = APIRouter()

    @rutas.post("/entrar")
    def entrar(credenciales: Credenciales, peticion: Request, respuesta: Response) -> QuienSoy:
        try:
            usuario, token = acceso.entrar(
                credenciales.nombre, credenciales.contrasena, origen_de(peticion)
            )
        except CredencialesIncorrectas:
            raise HTTPException(401, "Usuario o contraseña incorrectos") from None
        except DemasiadosIntentos:
            raise HTTPException(429, "Demasiados intentos. Prueba más tarde") from None
        if anterior := peticion.cookies.get(COOKIE):
            acceso.salir(anterior)
        respuesta.set_cookie(
            COOKIE, token, max_age=SESION_MS // 1000, path="/",
            secure=True, httponly=True, samesite="strict",
        )  # fmt: skip
        return _quien(usuario)

    @rutas.post("/salir", status_code=204)
    def salir(peticion: Request, respuesta: Response) -> None:
        acceso.salir(peticion.cookies[COOKIE])
        respuesta.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")

    @rutas.get("/yo")
    def yo(peticion: Request) -> QuienSoy:
        return _quien(peticion.state.usuario)

    return rutas
