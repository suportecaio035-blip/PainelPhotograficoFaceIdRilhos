"""
GhostWire Photo - Math Template Filters
=======================================
Filtros matemáticos para templates Django.
"""
from django import template

register = template.Library()


@register.filter
def subtract(value, arg):
    """Subtrai arg de value. Retorna int se ambos forem ints, caso contrário float."""
    try:
        v = float(value)
        a = float(arg)
        result = v - a
        # Retorna int se resultado for inteiro
        if result == int(result):
            return int(result)
        return result
    except (ValueError, TypeError):
        return value


@register.filter
def multiply(value, arg):
    """Multiplica value por arg."""
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return value


@register.filter
def divide(value, arg):
    """Divide value por arg."""
    try:
        return float(value) / float(arg)
    except (ValueError, TypeError, ZeroDivisionError):
        return value


@register.filter
def percentage(value, arg):
    """Calcula porcentagem de value em relação a arg."""
    try:
        return (float(value) / float(arg)) * 100
    except (ValueError, TypeError, ZeroDivisionError):
        return 0


@register.filter
def add_float(value, arg):
    """Soma value e arg como floats."""
    try:
        return float(value) + float(arg)
    except (ValueError, TypeError):
        return value
