from fastapi import APIRouter, Depends

import plataformas
from auth import operador_actual
from schemas import Catalogo

router = APIRouter(tags=["Catálogo"], dependencies=[Depends(operador_actual)])


@router.get("/catalogo", response_model=Catalogo)
def obtener_catalogo():
    """Fabricantes, tipos de dispositivo y módulos compatibles. No incluye los comandos:
    esos quedan en el backend, que es el único que los ejecuta."""
    return {
        "modulos": [{"id": id_, "nombre": nombre} for id_, nombre in plataformas.MODULOS.items()],
        "fabricantes": [
            {
                "id": fabricante["id"],
                "nombre": fabricante["nombre"],
                "tipos": [
                    {
                        "id": tipo,
                        "nombre": plataformas.TIPOS[tipo],
                        "sistema_operativo": plataforma["sistema_operativo"],
                        "modulos": list(plataforma["modulos"]),
                    }
                    for tipo, plataforma in fabricante["tipos"].items()
                ],
            }
            for fabricante in plataformas.FABRICANTES
        ],
    }
