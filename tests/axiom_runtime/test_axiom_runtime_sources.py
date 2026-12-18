from __future__ import annotations

from dataclasses import replace
import io
import json
import unittest
import zipfile

from scripts.lib.axiom_runtime.sources import (
    DocumentSourceAdapter, ImportedRequirement, ParsedSource, SourceError,
    SourceReference, import_source,
)


class RuntimeSourcesTests(unittest.TestCase):
    def setUp(self):
        self.reference = SourceReference("DSCB", "incoming/DSCB.md", "1", "candidate", "author_provided")
        self.payload = b"# Security\n\n[DSCB-L1-REQ-001] Retain authenticated evidence.\n"

    def test_document_contract_preserves_identifiers_locators_and_hierarchy(self):
        imported = import_source(self.reference, self.payload)
        requirement = imported.parsed.requirements[0]
        self.assertEqual(requirement.identifier, "DSCB-L1-REQ-001")
        self.assertEqual(requirement.locator, "line:3")
        self.assertEqual(requirement.hierarchy, ("Security",))
        self.assertEqual(imported.source_digest["algorithm"], "sha512")
        self.assertEqual(len(imported.source_sha256), 64)
        self.assertFalse(imported.derivation_authorized)
        self.assertEqual(imported.as_dict()["source"]["status"], "candidate")

    def test_plain_text_reuses_explicit_multiline_declarations_and_physical_locators(self):
        reference=replace(self.reference,source_path='incoming/DSCB.txt')
        payload=b'\xef\xbb\xbf# Security\n\n[DSCB-L1-REQ-001]\nRetain authenticated evidence.\nAcross the documented retention period.\n\nThe system MUST remain secure.\n'
        imported=import_source(reference,payload)
        self.assertEqual(imported.parsed.format,'text')
        self.assertEqual(len(imported.parsed.requirements),1)
        item=imported.parsed.requirements[0]
        self.assertEqual(item.identifier,'DSCB-L1-REQ-001')
        self.assertEqual(item.locator,'line:3')
        self.assertEqual(item.statement,'Retain authenticated evidence. Across the documented retention period.')
        self.assertEqual(item.hierarchy,('Security',))
        self.assertFalse(imported.derivation_authorized)

    def test_plain_text_invalid_encoding_and_binary_nuls_are_not_silently_normalized(self):
        reference=replace(self.reference,source_path='source.txt')
        for payload in (b'\xffinvalid UTF8',b'[DSCB-L1-REQ-001] Never guess.\x00hidden'):
            with self.subTest(payload=payload),self.assertRaises(SourceError):import_source(reference,payload)

    def test_approved_source_context_is_not_derivation_authority(self):
        approved = replace(self.reference, status="approved")
        result = import_source(approved, self.payload, source_metadata={"id": "DSCB", "status": "approved"})
        self.assertFalse(result.derivation_authorized)
        self.assertEqual(json.loads(result.source_metadata_json)["status"], "approved")

    def test_prose_and_extraction_row_ids_do_not_create_requirements(self):
        result = import_source(self.reference, b"The system MUST be secure.\nDSCB-STD-SRC-001-REQ-001 Retain evidence.")
        self.assertEqual(result.parsed.requirements, ())

    def test_docx_adapter_reuses_explicit_requirement_semantics(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>[DSCB-L1-REQ-001] Retain evidence.</w:t></w:r></w:p></w:body></w:document>')
        result = import_source(replace(self.reference, source_path="DSCB.docx"), data.getvalue())
        self.assertEqual(result.parsed.format, "docx")
        self.assertEqual(result.parsed.requirements[0].identifier, "DSCB-L1-REQ-001")
        self.assertEqual(result.parsed.requirements[0].locator, "paragraph:1")

    def test_docx_expansion_is_bounded_before_extraction(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", b"x" * (16 * 1024 * 1024 + 1))
        with self.assertRaisesRegex(SourceError, "expansion_limit"):
            import_source(replace(self.reference, source_path="DSCB.docx"), data.getvalue())

    def test_future_trusted_adapter_keeps_structured_data_and_identifiers(self):
        class Adapter:
            adapter_id = "test-structured-contract"
            def parse(self, payload, source):
                return ParsedSource("structured-test", (ImportedRequirement("DSCB-L1-REQ-001",
                    "Retain evidence.", "control:1", 1),), structured_json=payload.decode())
        source = replace(self.reference, source_path="DSCB.json")
        imported = import_source(source, b'{"uuid":"source-123","control-id":"DSCB-L1-REQ-001"}', Adapter())
        self.assertEqual(json.loads(imported.parsed.structured_json)["uuid"], "source-123")
        self.assertFalse(imported.derivation_authorized)
        with self.assertRaisesRegex(SourceError, "format_not_supported"):
            import_source(source, b'{"catalog":{}}')

    def test_duplicate_structured_keys_and_nonfinite_values_rejected(self):
        class Adapter:
            adapter_id = "test-structured-contract"
            def parse(self, payload, source):
                return ParsedSource("test", (), structured_json=payload.decode())
        for payload in (b'{"a":1,"a":2}', b'{"a":NaN}', b'1'):
            with self.assertRaises(SourceError):
                import_source(self.reference, payload, Adapter())

    def test_metadata_cannot_change_registered_reference_or_load_adapter(self):
        with self.assertRaisesRegex(SourceError, "registered_reference_changed"):
            import_source(self.reference, self.payload, source_metadata={"id": "different"})
        result = import_source(self.reference, self.payload,
            source_metadata={"adapter": "os.system", "command": "do not execute"})
        self.assertEqual(result.adapter_id, DocumentSourceAdapter.adapter_id)

    def test_untyped_references_and_adapter_results_rejected(self):
        for reference in (replace(self.reference, status=[]), replace(self.reference, identifier_origin="invented")):
            with self.assertRaises(SourceError):
                import_source(reference, self.payload)
        class Adapter:
            adapter_id = "invalid"
            def parse(self, payload, source):
                return {"requirements": []}
        with self.assertRaisesRegex(SourceError, "adapter_result_invalid"):
            import_source(self.reference, self.payload, Adapter())


if __name__ == "__main__":
    unittest.main()
