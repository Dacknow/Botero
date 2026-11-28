# app/events/event_bus.py
# ─────────────────────────────────────────────────────────
# GENERACIÓN DE EVENTOS: patrón Observer/Pub-Sub.
# Los servicios publican eventos sin saber quién los escucha.
# Los listeners se suscriben sin saber quién publica.
#
# Esto es bajo acoplamiento — principio SOLID:
# Open/Closed: agregar un nuevo listener no modifica
# el código existente, solo se registra uno nuevo.
# ─────────────────────────────────────────────────────────
from datetime import datetime
from collections import defaultdict


class EventBus:
    """
    Bus de eventos central. Implementa el patrón Singleton
    para que toda la app comparta la misma instancia.
    """

    _instance = None  # Singleton: una sola instancia global

    def __new__(cls):
        """
        __new__ es metaprogramación: interceptamos la creación
        del objeto para garantizar que solo exista uno.
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._listeners  = defaultdict(list)
            cls._instance._event_log  = []
        return cls._instance

    def subscribe(self, event_name: str, callback):
        """
        Registra un listener para un tipo de evento.
        callback es la función que se ejecutará cuando
        ocurra ese evento.
        """
        self._listeners[event_name].append(callback)
        print(f"  [EventBus] Listener registrado: {event_name}")

    def publish(self, event_name: str, data: dict):
        """
        Publica un evento. Todos los listeners suscritos
        a ese evento se ejecutan automáticamente.
        """
        event = {
            "name":      event_name,
            "data":      data,
            "timestamp": datetime.utcnow().isoformat(),
        }
        self._event_log.append(event)
        print(f"  [EventBus] Evento publicado: {event_name} -> {data}")

        # Notificar a todos los listeners suscritos
        for callback in self._listeners[event_name]:
            callback(event)

    def get_log(self):
        """Retorna el historial completo de eventos."""
        return self._event_log


# Instancia global compartida — Singleton en acción
event_bus = EventBus()