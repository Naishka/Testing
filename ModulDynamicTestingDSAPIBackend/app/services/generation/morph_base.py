from abc import ABC, abstractmethod


class IMorphologyEngine(ABC):
    """Интерфейс для работы с морфологией (DIP)."""

    @abstractmethod
    def change_case(self, word: str, target_case: str) -> str:
        """Изменить падеж слова."""
        pass

    @abstractmethod
    def change_number(self, word: str, target_number: str) -> str:
        """Изменить число слова (ед/мн)."""
        pass

    @abstractmethod
    def is_declinable(self, word: str) -> bool:
        """Проверить, можно ли склонять это слово (сущ или прил)."""
        pass

    def inflect_phrase(self, text: str, target_case: str):
        """Совместимый базовый вариант для прежних морфологических движков."""
        return " ".join(self.change_case(word, target_case) if self.is_declinable(word) else word
                        for word in text.split()), False
