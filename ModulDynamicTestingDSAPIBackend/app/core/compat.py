import sys


def install_pymorphy2_alias() -> None:
    """
    Функция подменяет модуль `pymorphy2` на `pymorphy3`.

    Библиотека Natasha импортирует `pymorphy2`, который не устанавливается на Python 3.12.
    API у `pymorphy3` совместим, поэтому достаточно зарегистрировать его под старым именем
    до первого импорта Natasha.
    """
    if "pymorphy2" in sys.modules:
        return
    try:
        import pymorphy3
    except ImportError:
        return
    sys.modules["pymorphy2"] = pymorphy3
