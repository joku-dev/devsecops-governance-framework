"""SYNTHETIC bytes/OOXML fixtures; no source approval or normative reconstruction."""
from dataclasses import asdict
import io
import hashlib
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile
from xml.sax.saxutils import escape

from scripts.lib.explicit_requirement_blocks_v2 import (
    ExplicitRequirementBlockError, extract_explicit_requirement_blocks_v2 as extract,
)

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
IDENT = 'SYN-L1-REQ-001'


def paragraph(text, *, number=None, level=0, style=None, extra=''):
    props = (f'<w:pStyle w:val="{style}"/>' if style else '')
    if number is not None: props += f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{number}"/></w:numPr>'
    return '<w:p>'+('<w:pPr>'+props+'</w:pPr>' if props else '')+'<w:r><w:t>'+escape(text)+'</w:t>'+extra+'</w:r></w:p>'


def numbering(*, fmt='bullet', pattern='•', depth=3, extra='', overrides=''):
    levels=''.join(f'<w:lvl w:ilvl="{n}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{escape(pattern)}"/>{extra}</w:lvl>' for n in range(depth))
    return f'<w:numbering xmlns:w="{W}"><w:abstractNum w:abstractNumId="0">{levels}</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/>{overrides}</w:num></w:numbering>'


def docx(body, *, styles=None, nums=None, extra_members=()):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as z:
        type_extra = ''.join(f'<Override PartName="/word/{kind}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml"/>' for kind,value in [('styles',styles),('numbering',nums)] if value is not None)
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'+type_extra+'</Types>')
        z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr('word/document.xml',f'<w:document xmlns:w="{W}"><w:body>'+body+'</w:body></w:document>')
        relationships=[]
        if styles is not None:
            z.writestr('word/styles.xml',f'<w:styles xmlns:w="{W}">'+styles+'</w:styles>')
            relationships.append('<Relationship Id="styles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>')
        if nums is not None:
            z.writestr('word/numbering.xml',nums)
            relationships.append('<Relationship Id="numbers" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>')
        z.writestr('word/_rels/document.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(relationships)+'</Relationships>')
        for name,raw in extra_members:z.writestr(name,raw)
    return data.getvalue()


def replace_member(payload, name, raw):
    result=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(payload)) as old, zipfile.ZipFile(result,'w',zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist(): new.writestr(item.filename,raw if item.filename==name else old.read(item.filename))
    return result.getvalue()


def style(identity, *, parent=None, properties=''):
    return f'<w:style w:type="paragraph" w:styleId="{identity}">'+(f'<w:basedOn w:val="{parent}"/>' if parent else '')+'<w:pPr>'+properties+'</w:pPr></w:style>'


def table(rows):
    return '<w:tbl>'+''.join('<w:tr>'+''.join('<w:tc>'+cell+'</w:tc>' for cell in row)+'</w:tr>' for row in rows)+'</w:tbl>'


class ExplicitRequirementBlocksV2Tests(unittest.TestCase):
    def md(self, value, format='markdown'):
        return extract(value.encode(),format)


    def test_nested_textboxes_keep_their_own_style_scope_and_refuse(self):
        for nested in (paragraph('[SYN-L1-REQ-002] Code example.',style='Code'),
                       paragraph('[SYN-L1-REQ-002] Nested plain text.')):
            for wrapper in ('<w:pict xmlns:v="urn:schemas-microsoft-com:vml"><v:shape><v:textbox><w:txbxContent>'+nested+'</w:txbxContent></v:textbox></v:shape></w:pict>',
                            '<w:drawing><w:txbxContent>'+nested+'</w:txbxContent></w:drawing>'):
                for outer in ('', '['+IDENT+'] Outer.'):
                    body=paragraph(outer,extra=wrapper)
                    for position in (body,table([[paragraph('ID'),paragraph('Requirement')],[paragraph(IDENT),body]])):
                        with self.subTest(outer=outer,wrapper=wrapper,table=position!=body):
                            with self.assertRaisesRegex(ExplicitRequirementBlockError,'docx_nested_text_container_unsupported'):
                                extract(docx(position,styles=style('Code')),'docx')

    def test_unknown_text_wrapper_never_flattens_as_normative_body(self):
        body='<w:p><w:customXml><w:r><w:t>['+IDENT+'] Unknown scope.</w:t></w:r></w:customXml></w:p>'
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'docx_text_wrapper_unsupported'):
            extract(docx(body),'docx')

    def test_related_renamed_nonbody_parts_warn_without_consuming_or_extracting(self):
        office='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
        for kind in ('comments','header','footer','footnotes','endnotes'):
            target='metadata/actual-'+kind+'.xml'
            raw=docx(paragraph('['+IDENT+'] Actual body.'),extra_members=[('word/'+target,'<ignored>['+'SYN-L1-REQ-002'+'] Never body.</ignored>')])
            relationships='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="nonbody" Type="'+office+kind+'" Target="'+target+'"/></Relationships>'
            raw=replace_member(raw,'word/_rels/document.xml.rels',relationships)
            out=extract(raw,'docx')
            self.assertEqual([r.identifier for r in out.requirements],[IDENT])
            expected='docx_comments_present_not_included' if kind=='comments' else 'docx_non_body_content_not_included_review_required'
            self.assertEqual(out.warnings,(expected,))
            self.assertNotIn('word/'+target,[part.part_name for part in out.source_parts])
            self.assertEqual([part.role for part in out.source_parts],['main','root-rel','content-types','main-rel'])

    def test_all_markdown_markers_attach_exact_order_and_source_segments(self):
        for marker in ('-','*','+','1.','4)'):
            with self.subTest(marker=marker):
                out=self.md(f'# Security\n\n[{IDENT}] Retain these items:\n  {marker} alpha custody\n  {marker} beta receipt\nUnrelated prose.\n')
                self.assertEqual(len(out.requirements),1);r=out.requirements[0]
                self.assertEqual(r.statement,f'Retain these items:\n{marker} alpha custody\n{marker} beta receipt')
                self.assertEqual(r.hierarchy,('Security',));self.assertEqual(r.source_line.locator,'line:3')
                self.assertEqual([x.locator for x in r.segments],['line:3','line:4','line:5'])
                self.assertEqual([x.nesting_level for x in r.segments],[None,0,0]);self.assertEqual(out.warnings,())

    def test_declared_list_item_owns_only_nested_children_not_peer_items(self):
        out=self.md(f'- [{IDENT}] Retain evidence\n  - alpha\n    1. nested\n       wrapped detail\n  + beta\n- sibling explanation\n  - not owned\n')
        self.assertEqual(out.requirements[0].statement,'Retain evidence\n- alpha\n  1. nested wrapped detail\n+ beta')
        self.assertEqual([x.nesting_level for x in out.requirements[0].segments],[0,1,2,None,1])

    def test_next_requirement_inside_list_stops_previous_and_has_own_children(self):
        out=self.md(f'[{IDENT}] Items:\n- alpha\n- [SYN-L1-REQ-002] Other\n  - own child\n')
        self.assertEqual([x.statement for x in out.requirements],['Items:\n- alpha','Other\n- own child'])
        self.assertEqual([x.source_line.locator for x in out.requirements],['line:1','line:3'])

    def test_explicit_heading_body_and_direct_list_keep_heading_and_declaration_locator(self):
        for body,expected in [('Retain\nwrapped evidence.','Retain wrapped evidence.'),('- alpha\n- beta','- alpha\n- beta')]:
            out=self.md(f'# Security\n## {IDENT}\n\n{body}\n\nUnrelated paragraph.')
            self.assertEqual(out.requirements[0].statement,expected)
            self.assertEqual(out.requirements[0].source_line.locator,'line:2')
            self.assertEqual(out.requirements[0].hierarchy,('Security',IDENT))

    def test_heading_table_code_quote_and_prose_boundaries_do_not_leak(self):
        for boundary in ('# Explanation\n- unrelated','| ID | Platform |\n|---|---|\n| SYN-L1-REQ-002 | example |','```\n[SYN-L1-REQ-002] example\n```','> quoted\n- unrelated','Prose block.\n- unrelated','---\n- unrelated'):
            with self.subTest(boundary=boundary):
                out=self.md(f'[{IDENT}] Items:\n- alpha\n{boundary}\n')
                self.assertEqual([r.statement for r in out.requirements],['Items:\n- alpha'])

    def test_fence_delimiters_and_indented_code_cannot_declare_requirements(self):
        out=self.md(f'````lang\n```\n[{IDENT}] Not normative.\n````\n    [SYN-L1-REQ-002] Code.\n~~~\n[SYN-L1-REQ-003] Unclosed example.')
        self.assertEqual(out.requirements,());self.assertEqual(out.warnings,('markdown_unclosed_fence_review_required',))

    def test_prose_references_and_synthetic_locator_ids_do_not_open_requirements(self):
        out=self.md('The system SHALL keep evidence.\nSee SYN-L1-REQ-001.\n- SYN-SRC-001-REQ-001 Retain logs.\n')
        self.assertEqual(out.requirements,())

    def test_markdown_table_context_strength_and_escaped_delimiter_preserved(self):
        out=self.md('| ID | Strength | Context | Requirement |\n|---|---|---|---|\n| SYN-SRC-001-REQ-004 | MUST | Audit | [SYN-L1-REQ-001] Retain A\\|B. |\n\n| ID | Platform |\n|---|---|\n| SYN-L1-REQ-002 | cloud |')
        self.assertEqual(len(out.requirements),1);r=out.requirements[0]
        self.assertEqual((r.identifier,r.statement,r.context,r.strength,r.extraction_row_id),(IDENT,'Retain A|B.','Audit','MUST','SYN-SRC-001-REQ-004'))
        self.assertEqual(r.source_line.number,3)

    def test_same_markdown_paragraph_wraps_but_separate_prose_never_attaches(self):
        out=self.md(f'[{IDENT}] Retain\nwrapped logs.\n\nOther prose.')
        self.assertEqual(out.requirements[0].statement,'Retain wrapped logs.')
        self.assertEqual([s.number for s in out.requirements[0].segments],[1,2])

    def test_text_profile_and_utf8_bom_share_structural_contract(self):
        out=extract(('\ufeff['+IDENT+'] Items:\n- α\n- β').encode(),'text')
        self.assertEqual(out.format,'text');self.assertEqual(out.requirements[0].statement,'Items:\n- α\n- β')

    def test_docx_numbered_list_is_real_structure_and_ordinary_paragraph_is_boundary(self):
        raw=docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=1)+paragraph('nested',number=1,level=1)+paragraph('beta',number=1)+paragraph('Unrelated prose.'),nums=numbering())
        out=extract(raw,'docx');r=out.requirements[0]
        self.assertEqual(r.statement,'Items:\n• alpha\n  • nested\n• beta')
        self.assertEqual(r.source_line.locator,'paragraph:1');self.assertEqual([x.locator for x in r.segments],['paragraph:1','paragraph:2','paragraph:3','paragraph:4'])
        self.assertEqual(r.segments[1].list_kind,'docx:bullet:•')

    def test_docx_normal_paragraphs_are_not_guessed_as_subordinate_items(self):
        out=extract(docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha')+paragraph('beta')),'docx')
        self.assertEqual(out.requirements[0].statement,'Items:')
        self.assertEqual(out.warnings,('requirement_unassociated_following_paragraph_review_required:paragraph:2',))

    def test_docx_style_inheritance_resolves_actual_list_and_heading_facts(self):
        styles=style('Heading',properties='<w:outlineLvl w:val="0"/>')+style('CustomHeading',parent='Heading')+style('ListParent',properties='<w:numPr><w:numId w:val="1"/></w:numPr>')+style('ChildList',parent='ListParent')
        raw=docx(paragraph('Security',style='CustomHeading')+paragraph(f'[{IDENT}] Items:')+paragraph('alpha',style='ChildList')+paragraph('beta',style='ChildList'),styles=styles,nums=numbering())
        out=extract(raw,'docx');self.assertEqual(out.requirements[0].statement,'Items:\n• alpha\n• beta');self.assertEqual(out.requirements[0].hierarchy,('Security',))

    def test_docx_label_heading_cannot_take_unrelated_heading_as_body(self):
        styles=style('H',properties='<w:outlineLvl w:val="0"/>')
        out=extract(docx(paragraph(f'[{IDENT}]')+paragraph('Unrelated heading',style='H')+paragraph('Prose.'),styles=styles),'docx')
        self.assertEqual(out.requirements,());self.assertEqual(out.warnings,('explicit_requirement_empty_body_review_required:paragraph:1',))

    def test_docx_explicit_heading_direct_list_and_first_paragraph_supported(self):
        styles=style('H',properties='<w:outlineLvl w:val="1"/>')
        for body,expected in [(paragraph('alpha',number=1)+paragraph('beta',number=1),'• alpha\n• beta'),(paragraph('Retain logs.'),'Retain logs.')]:
            out=extract(docx(paragraph(IDENT,style='H')+body,styles=styles,nums=numbering()),'docx')
            self.assertEqual(out.requirements[0].statement,expected);self.assertEqual(out.requirements[0].source_line.locator,'paragraph:1')

    def test_docx_declared_list_item_stops_at_peer_and_changed_numbering_container(self):
        out=extract(docx(paragraph(f'[{IDENT}] Retain',number=1)+paragraph('child',number=1,level=1)+paragraph('peer',number=1)+paragraph('outsider',number=1,level=1),nums=numbering()),'docx')
        self.assertEqual(out.requirements[0].statement,'Retain\n• child')

    def test_docx_decimal_start_override_and_letter_markers_are_not_flattened(self):
        for fmt,pattern,expected in [('decimal','%1.','3. alpha\n4. beta'),('upperLetter','%1)','C) alpha\nD) beta'),('lowerRoman','%1.','iii. alpha\niv. beta')]:
            with self.subTest(fmt=fmt):
                nums=numbering(fmt=fmt,pattern=pattern,overrides='<w:lvlOverride w:ilvl="0"><w:startOverride w:val="3"/></w:lvlOverride>')
                out=extract(docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=1)+paragraph('beta',number=1),nums=nums),'docx')
                self.assertEqual(out.requirements[0].statement,'Items:\n'+expected)

    def test_docx_table_cell_paragraphs_lists_context_and_no_cross_row_leak(self):
        body=table([[paragraph('ID'),paragraph('Strength'),paragraph('Context'),paragraph('Requirement')],
            [paragraph(IDENT),paragraph('MUST'),paragraph('Audit'),paragraph('Retain:')+paragraph('alpha',number=1)+paragraph('beta',number=1)],
            [paragraph('reference'),paragraph('MAY'),paragraph('Other'),paragraph('Unrelated prose.')]])
        out=extract(docx(body,nums=numbering()),'docx');self.assertEqual(len(out.requirements),1);r=out.requirements[0]
        self.assertEqual((r.statement,r.context,r.strength),('Retain:\n• alpha\n• beta','Audit','MUST'))
        self.assertEqual(r.source_line.locator,'table:1/row:2');self.assertEqual(r.segments[-1].locator,'table:1/row:2/cell:4/paragraph:3')

    def test_docx_table_headers_never_leak_into_next_mapping_table(self):
        body=table([[paragraph('ID'),paragraph('Requirement')],[paragraph(IDENT),paragraph('Retain logs.')]])+table([[paragraph('ID'),paragraph('Platform')],[paragraph('SYN-L1-REQ-002'),paragraph('Cloud')]])
        self.assertEqual([r.identifier for r in extract(docx(body),'docx').requirements],[IDENT])

    def test_docx_multiple_declarations_or_nested_table_in_one_statement_cell_refuse(self):
        for content in [paragraph('Retain logs.')+paragraph('[SYN-L1-REQ-002] Other.'),table([[paragraph('nested')]])]:
            raw=docx(table([[paragraph('ID'),paragraph('Requirement')],[paragraph(IDENT),content]]))
            with self.assertRaises(ExplicitRequirementBlockError):extract(raw,'docx')

    def test_docx_code_style_and_soft_break_behavior(self):
        styles=style('Code')
        raw=docx(paragraph(f'[{IDENT}] Retain',extra='<w:br/><w:t>soft break</w:t>')+paragraph('[SYN-L1-REQ-002] Example',style='Code'),styles=styles)
        self.assertEqual([r.statement for r in extract(raw,'docx').requirements],['Retain soft break'])

    def test_existing_docx_review_warnings_remain_explicit(self):
        body='<w:p><w:ins><w:r><w:t>['+IDENT+'] Retain.</w:t></w:r></w:ins><w:hyperlink><w:r><w:t> Link</w:t></w:r></w:hyperlink><w:r><w:instrText> FIELD </w:instrText></w:r></w:p>'
        out=extract(docx(body,extra_members=[('word/comments.xml','<comments/>'),('word/footer1.xml','<footer/>')]),'docx')
        self.assertEqual(set(out.warnings),{'docx_comments_present_not_included','docx_tracked_changes_present_review_required','docx_hyperlink_targets_not_included_review_required','docx_field_codes_not_included_review_required','docx_non_body_content_not_included_review_required'})

    def test_missing_style_or_numbering_refuses_not_successful_truncation(self):
        for raw in [docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',style='Missing')),docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=1)),docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=2),nums=numbering())]:
            with self.assertRaises(ExplicitRequirementBlockError):extract(raw,'docx')

    def test_style_cycles_and_depth_are_refused(self):
        cycles=style('A',parent='B')+style('B',parent='A')
        chain=''.join(style('S'+str(i),parent='S'+str(i+1) if i<32 else None) for i in range(33))
        for styles,code in [(cycles,'style_cycle'),(chain,'structure_depth')]:
            with self.assertRaisesRegex(ExplicitRequirementBlockError,code):extract(docx(paragraph(f'[{IDENT}] Retain.',style='A' if styles==cycles else 'S0'),styles=styles),'docx')

    def test_duplicate_style_num_and_level_identities_refuse(self):
        values=[docx(paragraph(f'[{IDENT}] Items:',style='A'),styles=style('A')+style('A')),
            docx(paragraph(f'[{IDENT}] Items:')+paragraph('a',number=1),nums=numbering().replace('</w:numbering>','<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')),
            docx(paragraph(f'[{IDENT}] Items:')+paragraph('a',number=1),nums=numbering().replace('</w:abstractNum>','<w:lvl w:ilvl="0"/></w:abstractNum>'))]
        for raw in values:
            with self.assertRaises(ExplicitRequirementBlockError):extract(raw,'docx')

    def test_unsupported_numbering_semantics_and_level_jump_refuse(self):
        for nums,level in [(numbering(fmt='chicago'),0),(numbering(extra='<w:lvlRestart w:val="0"/>'),0),(numbering(),2),(numbering(),32),(numbering(pattern='%1'),0)]:
            with self.assertRaises(ExplicitRequirementBlockError):extract(docx(paragraph(f'[{IDENT}] Items:')+paragraph('a',number=1,level=level),nums=nums),'docx')

    def test_invalid_archive_xml_dtd_and_duplicate_members_refuse(self):
        values=[b'not ZIP',docx('',extra_members=[('word/document.xml','bad')]),docx('').replace(b'not-present',b'no-change')]
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'docx_invalid'):extract(values[0],'docx')
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'docx_duplicate_member'):extract(values[1],'docx')
        for xml in ['<broken>','<!DOCTYPE x [<!ENTITY x "bad">]><w:document xmlns:w="'+W+'"><w:body/></w:document>']:
            raw=replace_member(docx(''),'word/document.xml',xml.encode())
            with self.assertRaises(ExplicitRequirementBlockError):extract(raw,'docx')

    def test_actual_size_expansion_and_member_count_limits(self):
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'source_limit'):extract(b'x'*(16*1024*1024+1),'markdown')
        raw=docx(paragraph(f'[{IDENT}] Retain.'),extra_members=[('oversize.bin',b'x'*(16*1024*1024+1))])
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'docx_expansion_limit'):extract(raw,'docx')
        raw=docx('',extra_members=[('many/'+str(i),b'') for i in range(4097)])
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'docx_expansion_limit'):extract(raw,'docx')

    def test_markdown_nesting_and_xml_depth_limits(self):
        raw=f'[{IDENT}] Items:\n'+'\n'.join('  '*i+'- item' for i in range(33))
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'structure_depth'):self.md(raw)
        deep='<w:sdt>'*33+paragraph(f'[{IDENT}] Retain.')+'</w:sdt>'*33
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'structure_depth'):extract(docx(deep),'docx')

    def test_bytes_format_encoding_null_and_immutable_result_contract(self):
        for raw,fmt in [('text','markdown'),(b'\xff','markdown'),(b'\0','text'),(b'hello','pdf'),(b'hello',[])]:
            with self.assertRaises(ExplicitRequirementBlockError):extract(raw,fmt)
        result=self.md(f'[{IDENT}] Retain.')
        with self.assertRaises(AttributeError):result.requirements=()
        self.assertEqual(set(asdict(result)),{'format','requirements','warnings','source_parts'})
        self.assertEqual(set(asdict(result.requirements[0].segments[0])),{'number','locator','block_kind','normalized_text','list_kind','nesting_level'})

    def test_setext_headings_and_literal_trailing_hashes_have_real_boundaries(self):
        out=self.md(f'Security\n========\n[{IDENT}] Retain hash#\n\nOther\n-----\nUnrelated prose.')
        self.assertEqual(out.requirements[0].statement,'Retain hash#');self.assertEqual(out.requirements[0].hierarchy,('Security',))
        out=self.md(f'# {IDENT} Retain hash#\n')
        self.assertEqual(out.requirements[0].statement,'Retain hash#')

    def test_indented_new_declaration_cannot_hide_inside_list_continuation(self):
        out=self.md(f'[{IDENT}] Items:\n- alpha\n  [SYN-L1-REQ-002] Other requirement.\n')
        self.assertEqual([r.statement for r in out.requirements],['Items:\n- alpha','Other requirement.'])

    def test_unsupported_markdown_html_code_is_explicit_refusal_not_inference(self):
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'markdown_html_block_unsupported'):
            self.md(f'<pre>\n[{IDENT}] Code example\n</pre>')

    def test_docx_explicit_num_zero_disables_inherited_list_without_guessing(self):
        styles=style('List',properties='<w:numPr><w:numId w:val="1"/><w:ilvl w:val="0"/></w:numPr>')
        out=extract(docx(paragraph(f'[{IDENT}] Retain.',number=0,style='List'),styles=styles,nums=numbering()),'docx')
        self.assertEqual(out.requirements[0].statement,'Retain.');self.assertIsNone(out.requirements[0].segments[0].list_kind)

    def test_docx_table_first_list_item_marker_and_blank_paragraph_are_preserved(self):
        raw=docx(table([[paragraph('ID'),paragraph('Requirement')],[paragraph(IDENT),paragraph('')+paragraph('alpha',number=1)+paragraph('beta',number=1)]]),nums=numbering())
        out=extract(raw,'docx');self.assertEqual(out.requirements[0].statement,'• alpha\n• beta')
        self.assertEqual(out.requirements[0].segments[1].locator,'table:1/row:2/cell:2/paragraph:2')

    def test_utf16_doctype_and_actual_docx_total_expansion_are_refused(self):
        raw=replace_member(docx(''),'word/document.xml',('<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE w:document [<!ENTITY x "bad">]><w:document xmlns:w="'+W+'"><w:body/></w:document>').encode('utf-16'))
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'xml_declaration_refused'):extract(raw,'docx')
        raw=docx('',extra_members=[(str(i),b'x'*(12*1024*1024)) for i in range(3)])
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'docx_expansion_limit'):extract(raw,'docx')

    def test_actual_requirement_count_limit_refuses_complete_large_input(self):
        raw=''.join(f'[SYN-L1-REQ-{i:06d}] Retain.\n' for i in range(100001)).encode()
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'requirement_limit'):extract(raw,'markdown')

    def test_style_depth_cannot_be_bypassed_by_reverse_cached_definition_order(self):
        chain=''.join(style('S'+str(i),parent='S'+str(i+1) if i<32 else None) for i in reversed(range(33)))
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'structure_depth'):
            extract(docx(paragraph(f'[{IDENT}] Retain.',style='S0'),styles=chain),'docx')

    def test_numbering_override_mismatched_level_and_duplicate_unused_levels_refuse(self):
        bad=numbering(overrides='<w:lvlOverride w:ilvl="0"><w:lvl w:ilvl="1"><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/></w:lvl></w:lvlOverride>')
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'numbering_invalid'):
            extract(docx(paragraph(f'[{IDENT}] Items:')+paragraph('a',number=1),nums=bad),'docx')
        duplicate=numbering().replace('</w:abstractNum>','<w:lvl w:ilvl="0"/></w:abstractNum>')
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'numbering_duplicate'):
            extract(docx(paragraph(f'[{IDENT}] Retain.'),nums=duplicate),'docx')

    def test_nested_list_fences_never_extract_code_ids_or_pollute_parent_statement(self):
        for fence in ('```','~~~','````','~~~~~'):
            for fmt in ('markdown','text'):
                with self.subTest(fence=fence,format=fmt):
                    raw=f'[{IDENT}] Retain these items:\n- outer\n  - inner\n    {fence}text\n    [SYN-L1-REQ-002] SHALL be ignored as fenced code.\n    {fence}\n- [SYN-L1-REQ-003] Actual sibling.\n'
                    out=self.md(raw,fmt)
                    self.assertEqual([r.identifier for r in out.requirements],[IDENT,'SYN-L1-REQ-003'])
                    self.assertEqual(out.requirements[0].statement,'Retain these items:\n- outer\n  - inner')
                    self.assertEqual(out.requirements[1].statement,'Actual sibling.')
                    self.assertEqual(out.requirements[1].source_line.locator,'line:7')
                    self.assertEqual(out.warnings,())

    def test_nested_long_fence_requires_same_character_and_sufficient_closing_length(self):
        raw=f'[{IDENT}] Items:\n- outer\n  - inner\n    ````lang\n    ```\n    [SYN-L1-REQ-002] Code.\n    ~~~~\n    [SYN-L1-REQ-003] Still code.\n    `````\n  - [SYN-L1-REQ-004] Actual sibling.\n'
        out=self.md(raw);self.assertEqual([r.identifier for r in out.requirements],[IDENT,'SYN-L1-REQ-004'])
        self.assertNotIn('```',out.requirements[0].statement)

    def test_nested_unclosed_fence_warns_and_never_promotes_code_body(self):
        raw=f'[{IDENT}] Items:\n- outer\n  - inner\n    ~~~\n    [SYN-L1-REQ-002] Not normative.\n'
        out=self.md(raw);self.assertEqual([r.identifier for r in out.requirements],[IDENT])
        self.assertEqual(out.warnings,('markdown_unclosed_fence_review_required',))

    def test_ambiguous_nested_fence_dedent_refuses_instead_of_granting_a_declaration(self):
        for closing in ('```','  ```','[SYN-L1-REQ-002] Uncertain outside code.'):
            raw=f'[{IDENT}] Items:\n- outer\n  - inner\n    ```\n    example\n{closing}\n'
            with self.assertRaisesRegex(ExplicitRequirementBlockError,'fence_container_transition'):self.md(raw)

    def test_list_content_columns_include_wide_ordered_markers_and_parent_dedents(self):
        raw=f'[{IDENT}] Items:\n10. outer\n    - inner\n      ```\n      [SYN-L1-REQ-002] Code.\n      ```\n    ~~~\n    [SYN-L1-REQ-003] Parent container code.\n    ~~~\n10. [SYN-L1-REQ-004] Actual peer.\n'
        out=self.md(raw);self.assertEqual([r.identifier for r in out.requirements],[IDENT,'SYN-L1-REQ-004'])
        self.assertEqual(out.warnings,())

    def test_list_relative_indented_code_does_not_become_a_wrapped_requirement(self):
        raw=f'[{IDENT}] Items:\n- outer\n  - inner\n        [SYN-L1-REQ-002] Indented code.\n        ```not a fence\n        [SYN-L1-REQ-003] Still indented code.\n  - [SYN-L1-REQ-004] Actual sibling.\n'
        out=self.md(raw);self.assertEqual([r.identifier for r in out.requirements],[IDENT,'SYN-L1-REQ-004'])
        self.assertEqual(out.requirements[0].statement,'Items:\n- outer\n  - inner')

    def test_nested_heading_quote_and_table_boundaries_are_not_soft_wraps(self):
        for boundary in ('    # Explanation','    > Quoted text','    | ID | Platform |'):
            out=self.md(f'[{IDENT}] Items:\n- outer\n  - inner\n{boundary}\n  - unrelated child\n')
            self.assertEqual(out.requirements[0].statement,'Items:\n- outer\n  - inner')

    def test_actual_renamed_main_part_wins_over_orphan_and_records_exact_parts(self):
        raw=docx(paragraph('[SYN-L1-REQ-002] Orphan.'),extra_members=[('word/actual.xml',f'<w:document xmlns:w="{W}"><w:body>'+paragraph(f'[{IDENT}] Actual.')+'</w:body></w:document>')])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            rels=z.read('_rels/.rels').replace(b'Target="word/document.xml"',b'Target="word/actual.xml"')
            types=z.read('[Content_Types].xml').replace(b'/word/document.xml',b'/word/actual.xml')
        raw=replace_member(replace_member(raw,'_rels/.rels',rels),'[Content_Types].xml',types)
        out=extract(raw,'docx');self.assertEqual([r.identifier for r in out.requirements],[IDENT])
        self.assertEqual(out.requirements[0].source_line.locator,'part:word/actual.xml#paragraph:1')
        self.assertEqual([p.role for p in out.source_parts],['main','root-rel','content-types'])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for part in out.source_parts:self.assertEqual(part.sha256,hashlib.sha256(z.read(part.part_name)).hexdigest())
        self.assertNotIn('word/document.xml',[p.part_name for p in out.source_parts])

    def test_actual_renamed_numbering_and_styles_win_over_orphan_metadata(self):
        for kind in ('styles','numbering'):
            actual=numbering(fmt='decimal',pattern='%1.',overrides='<w:lvlOverride w:ilvl="0"><w:startOverride w:val="5"/></w:lvlOverride>') if kind=='numbering' else f'<w:styles xmlns:w="{W}">'+style('Code')+style('Custom',parent='Code')+'</w:styles>'
            body=paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=1)+paragraph('beta',number=1) if kind=='numbering' else paragraph(f'[{IDENT}] Code example.',style='Custom')
            raw=docx(body,styles=style('Custom'),nums=numbering(),extra_members=[('word/actual-'+kind+'.xml',actual)])
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                rels=z.read('word/_rels/document.xml.rels').replace((f'Target="{kind}.xml"').encode(),(f'Target="actual-{kind}.xml"').encode())
                types=z.read('[Content_Types].xml').replace(b'</Types>',(f'<Override PartName="/word/actual-{kind}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml"/></Types>').encode())
            raw=replace_member(replace_member(raw,'word/_rels/document.xml.rels',rels),'[Content_Types].xml',types)
            out=extract(raw,'docx')
            if kind=='styles':self.assertEqual(out.requirements,())
            else:self.assertEqual(out.requirements[0].statement,'Items:\n5. alpha\n6. beta')
            self.assertEqual(next(p.part_name for p in out.source_parts if p.role==kind),'word/actual-'+kind+'.xml')
            self.assertNotIn('word/'+kind+'.xml',[p.part_name for p in out.source_parts])

    def test_external_missing_unsafe_or_duplicate_relationships_refuse(self):
        raw=docx(paragraph(f'[{IDENT}] Retain.'))
        with zipfile.ZipFile(io.BytesIO(raw)) as z:rels=z.read('_rels/.rels')
        targets=['https://example.invalid/x','../outside.xml','/word/missing.xml','//host/x','word/%2e%2e/x','word/x#fragment']
        for target in targets:
            changed=rels.replace(b'Target="word/document.xml"',('Target="'+target+'"').encode())
            with self.assertRaises(ExplicitRequirementBlockError):extract(replace_member(raw,'_rels/.rels',changed),'docx')
        for changed in (rels.replace(b'Target="word/document.xml"',b'Target="word/document.xml" TargetMode="External"'),rels.replace(b'rId1',b''),rels.replace(b'</Relationships>',rels[rels.index(b'<Relationship Id'):rels.index(b'/></Relationships>')+2]+b'</Relationships>')):
            with self.assertRaises(ExplicitRequirementBlockError):extract(replace_member(raw,'_rels/.rels',changed),'docx')
        # Unrelated conventional style parts are not consumed without a relationship.
        raw=docx(paragraph(f'[{IDENT}] Retain.'),styles=style('Code'))
        out=extract(replace_member(raw,'word/_rels/document.xml.rels',b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>'),'docx')
        self.assertEqual(out.requirements[0].statement,'Retain.');self.assertNotIn('styles',[p.role for p in out.source_parts])

    def test_standard_part_provenance_and_markdown_empty_part_inventory(self):
        raw=docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=1),styles=style('Normal'),nums=numbering())
        out=extract(raw,'docx');self.assertEqual(out.requirements[0].source_line.locator,'paragraph:1')
        self.assertEqual([p.role for p in out.source_parts],['main','root-rel','content-types','main-rel','styles','numbering'])
        self.assertEqual(len(out.source_parts),6)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for part in out.source_parts:self.assertEqual(part.sha256,hashlib.sha256(z.read(part.part_name)).hexdigest())
        self.assertEqual(self.md(f'[{IDENT}] Retain.').source_parts,())

    def test_altchunk_and_unknown_empty_body_elements_break_attachment_and_warn(self):
        for node in ('<w:altChunk xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="html"/>','<w:customXml/>'):
            out=extract(docx(paragraph(f'[{IDENT}] Items:')+node+paragraph('not attached',number=1),nums=numbering()),'docx')
            self.assertEqual(out.requirements[0].statement,'Items:')
            self.assertIn('docx_non_body_content_not_included_review_required',out.warnings)

    def test_tracked_move_content_is_never_silent_and_large_numbers_have_finite_error(self):
        for tag in ('moveFrom','moveTo'):
            out=extract(docx('<w:p><w:'+tag+'><w:r><w:t>['+IDENT+'] Recorded text.</w:t></w:r></w:'+tag+'></w:p>'),'docx')
            self.assertIn('docx_tracked_changes_present_review_required',out.warnings)
        raw=docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number='9'*5000),nums=numbering())
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'numbering_invalid'):extract(raw,'docx')

    def test_fence_opening_on_list_marker_line_is_code_not_requirement_container(self):
        for marker,fence,indent in [('-', '```', 2),('10.', '~~~~', 4)]:
            raw=f'[{IDENT}] Items:\n{marker} {fence}text\n'+(' '*indent)+'[SYN-L1-REQ-002] Code.\n'+(' '*indent)+fence+'\n- [SYN-L1-REQ-003] Actual.\n'
            out=self.md(raw);self.assertEqual([r.identifier for r in out.requirements],[IDENT,'SYN-L1-REQ-003'])
            self.assertEqual(out.requirements[0].statement,'Items:')
        with self.assertRaisesRegex(ExplicitRequirementBlockError,'inline_nested_list_unsupported'):
            self.md(f'- - ```\n    [{IDENT}] Code.\n    ```')

    def test_moved_main_uses_its_own_relationship_location_and_safe_relative_targets(self):
        raw=docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=1),styles=style('Normal'),nums=numbering())
        output=io.BytesIO()
        renames={'word/document.xml':'docs/body/main.xml','word/_rels/document.xml.rels':'docs/body/_rels/main.xml.rels','word/styles.xml':'formats/styles.xml','word/numbering.xml':'docs/lists.xml'}
        with zipfile.ZipFile(io.BytesIO(raw)) as old,zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as new:
            for item in old.infolist():
                value=old.read(item.filename)
                if item.filename=='_rels/.rels':value=value.replace(b'word/document.xml',b'docs/body/main.xml')
                if item.filename=='word/_rels/document.xml.rels':value=value.replace(b'Target="styles.xml"',b'Target="../../formats/styles.xml"').replace(b'Target="numbering.xml"',b'Target="../lists.xml"')
                if item.filename=='[Content_Types].xml':
                    for before,after in renames.items():value=value.replace(('/'+before).encode(),('/'+after).encode())
                new.writestr(renames.get(item.filename,item.filename),value)
            new.writestr('word/document.xml',f'<w:document xmlns:w="{W}"><w:body>'+paragraph('[SYN-L1-REQ-002] Orphan.')+'</w:body></w:document>')
            new.writestr('word/_rels/document.xml.rels',b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>')
        out=extract(output.getvalue(),'docx')
        self.assertEqual([r.identifier for r in out.requirements],[IDENT]);self.assertEqual(out.requirements[0].statement,'Items:\n• alpha')
        self.assertEqual(out.requirements[0].source_line.locator,'part:docs/body/main.xml#paragraph:1')
        self.assertEqual({p.role:p.part_name for p in out.source_parts},{'main':'docs/body/main.xml','root-rel':'_rels/.rels','content-types':'[Content_Types].xml','main-rel':'docs/body/_rels/main.xml.rels','styles':'formats/styles.xml','numbering':'docs/lists.xml'})

    def test_typed_structure_relationship_external_missing_and_duplicate_targets_refuse(self):
        raw=docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=1),nums=numbering())
        with zipfile.ZipFile(io.BytesIO(raw)) as z:rels=z.read('word/_rels/document.xml.rels')
        variants=[rels.replace(b'Target="numbering.xml"',b'Target="numbering.xml" TargetMode="External"'),rels.replace(b'Target="numbering.xml"',b'Target="missing.xml"'),rels.replace(b'Target="numbering.xml"',b'Target="../../outside.xml"'),rels.replace(b'</Relationships>',b'<Relationship Id="other" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/></Relationships>')]
        for value in variants:
            with self.assertRaises(ExplicitRequirementBlockError):extract(replace_member(raw,'word/_rels/document.xml.rels',value),'docx')

    def test_parser_has_no_path_network_process_or_output_io(self):
        md=f'[{IDENT}] Items:\n- alpha'.encode();word=docx(paragraph(f'[{IDENT}] Items:')+paragraph('alpha',number=1),nums=numbering())
        def forbidden(*args,**kwargs):raise AssertionError('Pure parser attempted external I/O')
        with patch('builtins.open',forbidden),patch('io.open',forbidden),patch('os.open',forbidden),patch.object(Path,'open',forbidden),patch('socket.socket',forbidden),patch('subprocess.Popen',forbidden):
            self.assertEqual(extract(md,'markdown').requirements[0].statement,'Items:\n- alpha')
            self.assertEqual(extract(word,'docx').requirements[0].statement,'Items:\n• alpha')


if __name__=='__main__':unittest.main()
