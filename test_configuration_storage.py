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
