import unittest
from unittest.mock import Mock, AsyncMock
from app.services.validators.selection import selection
from app.services.validators.text_validator import TextValidator
from app.services.validators.general_metadata_val import MetadataValidator
from app.services.llm_evaluator.gigachat_eval import SemanticsChecker

class SelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_services_are_not_called(self):
        checker = Mock()
        checker.check_not_empty.return_value = {"is_passed": True}
        llm = Mock(check_relevance=AsyncMock(), check_safety_leakage=AsyncMock())
        speller, pii, neural = Mock(), Mock(), Mock()
        validator = TextValidator(speller, pii, neural, llm, checker)
        token = selection.set(frozenset(["responsePresence"]))
        try:
            result = await validator.validate("template", "question", {"result":{"answer":"Ответ"}}, "llm")
        finally:
            selection.reset(token)
        checker.check_not_empty.assert_called_once()
        checker.check_language.assert_not_called()
        checker.check_encoding_and_markup.assert_not_called()
        speller.check_spelling.assert_not_called()
        pii.check_pii_and_fio.assert_not_called()
        neural.analyze_detailed_toxicity.assert_not_called()
        neural.analyze_detailed_emotions.assert_not_called()
        llm.check_relevance.assert_not_called()
        llm.check_safety_leakage.assert_not_called()
        self.assertEqual(result['checks']['responsePresence']['status'], 'PASS')
        self.assertEqual(result['checks']['relevanceLlm']['status'], 'SKIPPED')

    async def test_disabled_metadata_does_not_call_gigachat(self):
        llm = Mock(analyze_text=AsyncMock())
        token = selection.set(frozenset(['sla_latency']))
        try:
            result = await MetadataValidator([SemanticsChecker(llm)]).get_metadata_checks({}, 'query', 'Осина')
        finally:
            selection.reset(token)
        llm.analyze_text.assert_not_called()
        self.assertEqual(result['polite_no_data_response']['status'], 'SKIPPED')
