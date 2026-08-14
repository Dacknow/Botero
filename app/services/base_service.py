# app/services/base_service.py
# ─────────────────────────────────────────────────────────
# HERENCIA Y POLIMORFISMO:
# BaseService es una clase abstracta — define el contrato
# que todos los servicios deben cumplir.
#
# Principio SOLID:
# - Liskov Substitution: cualquier servicio hijo puede
#   reemplazar a BaseService sin romper el sistema.
# - Interface Segregation: cada servicio implementa solo
#   lo que necesita.
# ─────────────────────────────────────────────────────────
from abc import ABC, abstractmethod
from app.events.event_bus import event_bus


class BaseService(ABC):
    """
    Clase base abstracta para todos los microservicios.
    ABC = Abstract Base Class — no se puede instanciar directamente.
    Obliga a los hijos a implementar los métodos abstractos.
    """

    # Nombre del servicio — cada hijo lo sobreescribe
    service_name: str = "base"

    def __init__(self):
        self.event_bus = event_bus
        print(f"  [Service] {self.service_name} inicializado")

    @abstractmethod
    def execute(self, **kwargs):
        """
        Método principal del servicio.
        @abstractmethod = los hijos DEBEN implementarlo.
        Esto es el contrato del polimorfismo.
        """
        pass

    @abstractmethod
    def validate(self, **kwargs) -> bool:
        """
        Valida los datos antes de ejecutar.
        Cada servicio define sus propias reglas de validación.
        """
        pass

    def emit_event(self, event_name: str, data: dict):
        """
        Método concreto heredado por todos los hijos.
        HERENCIA: los hijos no necesitan reimplementarlo,
        lo usan directamente.
        """
        self.event_bus.publish(
            f"{self.service_name}.{event_name}",
            data
        )

    def run(self, **kwargs):
        """
        Template Method pattern: define el flujo general.
        Los hijos personalizan validate() y execute()
        sin cambiar este flujo.
        """
        if not self.validate(**kwargs):
            raise ValueError(f"[{self.service_name}] Validación fallida")
        return self.execute(**kwargs)