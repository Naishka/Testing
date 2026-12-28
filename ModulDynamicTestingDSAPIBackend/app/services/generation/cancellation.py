"""Общий сигнал остановки для worker thread, экспорта и записи в БД."""
from dataclasses import dataclass, field
from threading import Event


class GenerationCancelled(Exception):
    pass


@dataclass
class GenerationControl:
    requested: Event = field(default_factory=Event)
    finishing: bool = False

    def check(self):
        if self.requested.is_set():
            raise GenerationCancelled("Генерация отменена пользователем.")


def check_cancelled(control):
    if control is not None:
        control.check()
