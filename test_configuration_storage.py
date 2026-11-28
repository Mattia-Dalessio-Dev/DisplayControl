import json
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from displaycontrol.configuration.storage import (
    configuration_path,
    save_configuration,
    load_configuration,
    list_configuration_paths,
)

from displaycontrol.configuration.versioning import (
    ConfigurationError,
)

from displaycontrol.management.mutter_capture import (
    capture_configuration,
)

from test_mutter_capture import native_state


class ConfigurationStorageTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

        self.document = capture_configuration(
            native_state(), "Test Configuration"
        )

    def save(self):
        return save_configuration(
            self.document,
            directory=self.directory,
        )

    def test_uuid_filename(self):
        path = self.save()

        self.assertEqual(
            path.name,
            f"display_configuration_{self.document['uuid']}.json",
        )

    def test_roundtrip(self):
        self.save()

        loaded = load_configuration(
            self.document["uuid"],
            directory=self.directory,
        )

        self.assertEqual(loaded, self.document)

    def test_duplicate_uuid_rejected(self):
        self.save()

        with self.assertRaises(ConfigurationError):
            self.save()

    def test_duplicate_does_not_overwrite(self):
        path = self.save()
        original = path.read_bytes()

        self.document["name"] = "Different Name"

        with self.assertRaises(ConfigurationError):
            self.save()

        self.assertEqual(path.read_bytes(), original)

    def test_invalid_uuid_rejected(self):
        with self.assertRaises(ConfigurationError):
            configuration_path(
                "../../something",
                directory=self.directory,
            )

    def test_invalid_document_not_saved(self):
        self.document["format_version"] = 999

        with self.assertRaises(ConfigurationError):
            self.save()

        self.assertEqual(list(self.directory.iterdir()), [])

    def test_missing_configuration(self):
        with self.assertRaises(ConfigurationError):
            load_configuration(
                str(uuid4()),
                directory=self.directory,
            )

    def test_corrupted_json(self):
        path = self.save()
        path.write_text("{invalid json", encoding="utf-8")

        with self.assertRaises(ConfigurationError):
            load_configuration(
                self.document["uuid"],
                directory=self.directory,
            )

    def test_filename_uuid_mismatch(self):
        path = self.save()
        original_uuid = self.document["uuid"]

        self.document["uuid"] = str(uuid4())

        path.write_text(
            json.dumps(self.document),
            encoding="utf-8",
        )

        with self.assertRaises(ConfigurationError):
            load_configuration(
                original_uuid,
                directory=self.directory,
            )

    def test_list_configurations(self):
        path = self.save()

        (self.directory / "unrelated.json").touch()
        (self.directory / ".dcc-test.tmp").touch()

        self.assertEqual(
            list_configuration_paths(directory=self.directory),
            [path],
        )

    def test_no_temporary_files_left(self):
        path = self.save()

        self.assertEqual(
            list(self.directory.iterdir()),
            [path],
        )

    def test_no_temporary_files_after_failure(self):
        path = self.save()

        with self.assertRaises(ConfigurationError):
            self.save()

        self.assertEqual(
            list(self.directory.iterdir()),
            [path],
        )


from displaycontrol.configuration.storage import (
    list_configurations,
    search_configurations,
    resolve_configuration,
)


class ConfigurationDiscoveryTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def create_document(self, name):
        document = capture_configuration(
            native_state(), name
        )

        save_configuration(
            document, directory=self.directory
        )

        return document

    def test_list_documents(self):
        document = self.create_document("Desktop")

        result = list_configurations(
            directory=self.directory
        )

        self.assertEqual(
            result["configurations"], [document]
        )
        self.assertEqual(result["errors"], [])

    def test_partial_name_search(self):
        document = self.create_document("iPad Only Mode")
        self.create_document("Desktop")

        result = search_configurations(
            "ipad", directory=self.directory
        )

        self.assertEqual(
            result["configurations"], [document]
        )

    def test_case_insensitive_resolution(self):
        document = self.create_document("iPad Only Mode")

        self.assertEqual(
            resolve_configuration(
                "IPAD ONLY MODE",
                directory=self.directory,
            ),
            document,
        )

    def test_uuid_resolution(self):
        document = self.create_document("Desktop")

        self.assertEqual(
            resolve_configuration(
                document["uuid"],
                directory=self.directory,
            ),
            document,
        )

    def test_ambiguous_name(self):
        self.create_document("Desktop")
        self.create_document("desktop")

        with self.assertRaises(ConfigurationError):
            resolve_configuration(
                "Desktop", directory=self.directory
            )

    def test_partial_name_not_resolved(self):
        self.create_document("iPad Only Mode")

        with self.assertRaises(ConfigurationError):
            resolve_configuration(
                "iPad", directory=self.directory
            )

    def test_missing_name(self):
        with self.assertRaises(ConfigurationError):
            resolve_configuration(
                "Unknown", directory=self.directory
            )

    def test_invalid_file_reported(self):
        document = self.create_document("Desktop")

        path = configuration_path(
            document["uuid"],
            directory=self.directory,
        )

        path.write_text("{invalid", encoding="utf-8")

        result = list_configurations(
            directory=self.directory
        )

        self.assertEqual(result["configurations"], [])
        self.assertEqual(len(result["errors"]), 1)

    def test_corrupt_library_blocks_name_resolution(self):
        self.create_document("Desktop")
        broken = self.create_document("Broken")

        configuration_path(
            broken["uuid"],
            directory=self.directory,
        ).write_text("{invalid", encoding="utf-8")

        with self.assertRaises(ConfigurationError):
            resolve_configuration(
                "Desktop", directory=self.directory
            )


from displaycontrol.configuration.storage import (
    rename_configuration,
)


class ConfigurationRenameTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

        self.document = capture_configuration(
            native_state(), "Original Name"
        )

        self.path = save_configuration(
            self.document, directory=self.directory
        )

    def rename(self, reference, name):
        return rename_configuration(
            reference,
            name,
            directory=self.directory,
        )

    def test_rename_by_name(self):
        result = self.rename("Original Name", "New Name")
        self.assertEqual(result["name"], "New Name")

    def test_rename_by_uuid(self):
        result = self.rename(
            self.document["uuid"], "New Name"
        )
        self.assertEqual(result["name"], "New Name")

    def test_uuid_preserved(self):
        result = self.rename("Original Name", "New Name")
        self.assertEqual(
            result["uuid"], self.document["uuid"]
        )

    def test_filename_preserved(self):
        self.rename("Original Name", "New Name")
        self.assertEqual(
            list(self.directory.iterdir()), [self.path]
        )

    def test_configuration_preserved(self):
        result = self.rename("Original Name", "New Name")

        expected = dict(self.document)
        expected["name"] = result["name"]
        expected["modified_at"] = result["modified_at"]

        self.assertEqual(result, expected)

    def test_modified_timestamp_updated(self):
        result = self.rename("Original Name", "New Name")

        self.assertGreater(
            result["modified_at"],
            self.document["modified_at"],
        )

    def test_new_name_resolves(self):
        result = self.rename("Original Name", "New Name")

        self.assertEqual(
            resolve_configuration(
                "New Name", directory=self.directory
            ),
            result,
        )

    def test_old_name_no_longer_resolves(self):
        self.rename("Original Name", "New Name")

        with self.assertRaises(ConfigurationError):
            resolve_configuration(
                "Original Name", directory=self.directory
            )

    def test_invalid_name_preserves_original(self):
        original = self.path.read_bytes()

        for name in ("", "   ", "x" * 129):
            with self.subTest(name=name):
                with self.assertRaises(ConfigurationError):
                    self.rename("Original Name", name)

                self.assertEqual(
                    self.path.read_bytes(), original
                )

    def test_ambiguous_reference_rejected(self):
        other = capture_configuration(
            native_state(), "Original Name"
        )

        save_configuration(
            other, directory=self.directory
        )

        with self.assertRaises(ConfigurationError):
            self.rename("Original Name", "New Name")

    def test_unicode_name(self):
        result = self.rename(
            "Original Name", "Schrödinger’s Display — 画面"
        )

        loaded = load_configuration(
            result["uuid"], directory=self.directory
        )

        self.assertEqual(loaded, result)
