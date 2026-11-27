from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from tourism_chatbot.catalogue import Accommodation, Catalogue, CataloguePlace, FoodPlace
from tourism_chatbot.recommendation import encoder_selection as selection


class AttractionEncoderSelectionTests(unittest.TestCase):
    def setUp(self):
        self.venue = Mock(spec=CataloguePlace)
        self.stay = Mock(spec=Accommodation)
        self.meal = Mock(spec=FoodPlace)
        self.catalogue = Catalogue([self.venue], [self.stay], [self.meal])

    def test_default_loads_only_the_original_index(self):
        with patch.object(selection, "SemanticRanker") as factory:
            actual = selection.build_ranker(self.catalogue, "original", Path("missing"))
        factory.assert_called_once_with(self.catalogue)
        self.assertIs(actual, factory.return_value)

    def test_expanded_index_receives_only_attractions(self):
        original, expanded = Mock(), Mock()
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory)
            contents = b"fixture"
            (checkpoint / "model.safetensors").write_bytes(contents)
            with patch.object(selection, "EXPANDED_FILES_SHA256", {"model.safetensors": sha256(contents).hexdigest()}), \
                    patch.object(selection, "SemanticRanker", return_value=original), \
                    patch.object(selection, "ExpandedAttractionIndex", return_value=expanded) as factory:
                ranker = selection.build_ranker(self.catalogue, selection.EXPANDED_ENCODER, checkpoint)
        factory.assert_called_once_with([self.venue], checkpoint)
        self.assertIs(ranker.rank([self.venue], "temples", highlights=True), expanded.rank.return_value)
        expanded.rank.assert_called_once_with([self.venue], "temples", highlights=True)
        for candidates in ([self.stay], [self.meal], [self.venue, self.meal], []):
            self.assertIs(ranker.rank(candidates, "riverside"), original.rank.return_value)
            original.rank.assert_called_with(candidates, "riverside", highlights=False)

    def test_missing_or_corrupt_checkpoint_uses_original(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory)
            for payload in (None, b"wrong checkpoint"):
                with self.subTest(payload=payload):
                    if payload is not None:
                        (checkpoint / "model.safetensors").write_bytes(payload)
                    with patch.object(selection, "EXPANDED_FILES_SHA256", {"model.safetensors": "invalid"}), \
                            patch.object(selection, "SemanticRanker") as factory, self.assertLogs(selection.__name__):
                        actual = selection.build_ranker(self.catalogue, selection.EXPANDED_ENCODER, checkpoint)
                    factory.assert_called_once_with(self.catalogue)
                    self.assertIs(actual, factory.return_value)

    def test_failed_expanded_initialization_uses_original(self):
        original = Mock()
        with patch.object(selection, "EXPANDED_FILES_SHA256", {}), \
                patch.object(selection, "SemanticRanker", return_value=original), \
                patch.object(selection, "ExpandedAttractionIndex", side_effect=RuntimeError("load failed")), \
                self.assertLogs(selection.__name__, level="WARNING"):
            actual = selection.build_ranker(self.catalogue, selection.EXPANDED_ENCODER, Path("checkpoint"))
        self.assertIs(actual, original)


if __name__ == "__main__":
    unittest.main()
