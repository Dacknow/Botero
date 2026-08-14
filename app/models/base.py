# app/models/base.py
# ─────────────────────────────────────────────────────────
# METAPROGRAMACIÓN: usamos una metaclase y __init_subclass__
# para que cada modelo genere automáticamente sus métodos
# CRUD (save, delete, find) sin repetir código.
#
# Es como darle superpoderes a todos los modelos hijos
# automáticamente — sin que cada uno tenga que pedirlos.
# ─────────────────────────────────────────────────────────
from app import db


class CRUDMixin:
    """
    Mixin que inyecta operaciones CRUD en cualquier modelo
    que lo herede. Esto es metaprogramación: definimos
    comportamiento genérico que se adapta al modelo concreto
    en tiempo de ejecución.
    """

    @classmethod
    def create(cls, **kwargs):
        """Crea y guarda un registro. cls es el modelo concreto."""
        instance = cls(**kwargs)
        db.session.add(instance)
        db.session.commit()
        return instance

    @classmethod
    def find_by_id(cls, id):
        """Busca por ID — cls.query es dinámico según el modelo."""
        return cls.query.get(id)

    @classmethod
    def find_all(cls):
        """Retorna todos los registros del modelo concreto."""
        return cls.query.all()

    @classmethod
    def update(cls, id, **kwargs):
        """Actualiza campos de un registro existente."""
        instance = cls.query.get(id)
        if not instance:
            return None
        # __dict__ nos permite iterar los campos dinámicamente
        for key, value in kwargs.items():
            if hasattr(instance, key):
                setattr(instance, key, value)
        db.session.commit()
        return instance

    @classmethod
    def delete(cls, id):
        """Elimina un registro por ID."""
        instance = cls.query.get(id)
        if not instance:
            return False
        db.session.delete(instance)
        db.session.commit()
        return True

    def to_dict(self):
        """
        Convierte el modelo a diccionario automáticamente
        usando __table__.columns — metaprogramación pura:
        no sabemos qué columnas tiene el modelo, pero
        las descubrimos en tiempo de ejecución.
        """
        return {
            col.name: getattr(self, col.name)
            for col in self.__table__.columns
        }