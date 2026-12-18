"""Finite, bytes-only explicit requirement blocks for future documents-v2 imports.

This module does not replace documents-v1, select an adapter, authorize a source,
read a caller path or write custody. Retained v1 records must use their old parser.
"""
from __future__ import annotations

from dataclasses import dataclass
import io
import hashlib
import re
import stat
from typing import Literal
import zipfile
import zlib
import xml.etree.ElementTree as ET

from .explicit_requirements import (ID_COLUMNS, TEXT_COLUMNS, STRENGTHS,
    declaration, is_requirement_id, plain, table_cells)
from .source_document_text import SourceLine

MAX_SOURCE_BYTES = 16 * 1024 * 1024
MAX_DOCX_MEMBERS = 4096
MAX_DOCX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_REQUIREMENTS = 100000
MAX_STRUCTURE_DEPTH = 32
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


class ExplicitRequirementBlockError(ValueError):
    """Stable finite refusal code; no partial successful extraction is returned."""


def _fail(code: str):
    raise ExplicitRequirementBlockError('documents_v2_' + code)


@dataclass(frozen=True)
class SourceSegmentV2:
    number: int
    locator: str
    block_kind: str
    normalized_text: str
    list_kind: str | None = None
    nesting_level: int | None = None


@dataclass(frozen=True)
class BlockRequirementV2:
    identifier: str
    statement: str
    source_line: SourceLine
    context: str = ''
    strength: str | None = None
    extraction_row_id: str | None = None
    hierarchy: tuple[str, ...] = ()
    segments: tuple[SourceSegmentV2, ...] = ()


@dataclass(frozen=True)
class SourcePartV2:
    role: str
    part_name: str
    sha256: str


@dataclass(frozen=True)
class BlockExtractionV2:
    format: str
    requirements: tuple[BlockRequirementV2, ...]
    warnings: tuple[str, ...] = ()
    source_parts: tuple[SourcePartV2, ...] = ()


@dataclass(frozen=True)
class _Block:
    line: SourceLine
    kind: str
    text: str
    level: int = 0
    marker: str = ''
    list_kind: str | None = None
    container: str = ''
    indent: int = 0
    content_indent: int = 0
    cells: tuple[tuple['_Block', ...], ...] = ()

    def segment(self):
        return SourceSegmentV2(self.line.number, self.line.locator, self.kind,
            self.text, self.list_kind, self.level if self.kind == 'list' else None)


def _normal(value: str) -> str:
    return ' '.join(value.split())


def _markdown(payload: bytes, warnings: set[str]):
    try:
        text = payload.decode('utf-8-sig')
    except UnicodeError:
        _fail('utf8_required')
    if '\x00' in text: _fail('nul_refused')
    blocks = []; fence = None
    # Each live list frame retains its actual content column, including ordered
    # markers wider than one digit. Code indentation is relative to that column.
    frames: list[tuple[int, int]] = []
    lines = text.splitlines(); skip_underline = False
    for number, raw in enumerate(lines, 1):
        if skip_underline:
            skip_underline = False; continue
        expanded = raw.expandtabs(4)
        indent = len(expanded)-len(expanded.lstrip(' ')); stripped = expanded.strip()
        line = SourceLine(number, f'line:{number}', _normal(raw))
        if fence:
            character, length, base = fence
            # A nested fence cannot silently escape its list container. Refuse
            # ambiguous dedents rather than interpret their content as authority.
            if stripped and indent < base: _fail('fence_container_transition')
            if base <= indent <= base+3 and re.fullmatch(re.escape(character)+'{'+str(length)+r',}\s*', stripped):
                fence = None
            blocks.append(_Block(line,'boundary','')); continue
        if not stripped:
            blocks.append(_Block(line,'blank','')); continue
        eligible = [frame for frame in frames if frame[1] <= indent]
        base = eligible[-1][1] if eligible else 0
        relative = indent-base
        start = re.match(r'^(`{3,}|~{3,})(.*)$', stripped)
        if start and relative <= 3:
            if start[1][0]=='`' and '`' in start[2]: _fail('fence_info_unsupported')
            fence = (start[1][0],len(start[1]),base)
            # Keep only the actual containing list; future sibling declarations
            # after a genuine closing fence can still use its indentation.
            frames = eligible
            blocks.append(_Block(line,'boundary','')); continue
        if relative >= 4:
            blocks.append(_Block(line,'boundary','')); continue
        # All other nested structural forms must also be recognized relative to
        # the list content column; code/HTML cannot become wrapped requirement text.
        if re.match(r'^<[A-Za-z!/?]',stripped): _fail('markdown_html_block_unsupported')
        heading = re.match(r'^(#{1,6})\s+(.+?)\s*$',stripped)
        if heading:
            frames = eligible
            blocks.append(_Block(line,'heading',_normal(re.sub(r'\s+#+$','',heading[2])),len(heading[1]))); continue
        if stripped.startswith('>') or re.fullmatch(r'(?:[-*_]\s*){3,}',stripped):
            frames = eligible; blocks.append(_Block(line,'boundary','')); continue
        if stripped.startswith('|'):
            frames = eligible
            cells=tuple((_Block(line,'paragraph',cell),) for cell in table_cells(stripped))
            blocks.append(_Block(line,'row',stripped,cells=cells)); continue
        item = re.match(r'^([-*+]|\d{1,9}[.)])([ \t]+)(.*)$',stripped)
        if item:
            while frames and indent < frames[-1][0]: frames.pop()
            content_indent=indent+len(item[1])+len(item[2])
            if frames and indent==frames[-1][0]: frames[-1]=(indent,content_indent)
            else: frames.append((indent,content_indent))
            if len(frames)>MAX_STRUCTURE_DEPTH: _fail('structure_depth')
            marker=item[1]
            inline_fence=re.match(r'^(`{3,}|~{3,})(.*)$',item[3])
            if inline_fence:
                if inline_fence[1][0]=='`' and '`' in inline_fence[2]: _fail('fence_info_unsupported')
                fence=(inline_fence[1][0],len(inline_fence[1]),content_indent)
                blocks.append(_Block(line,'boundary','')); continue
            if re.match(r'^(?:[-*+]|\d{1,9}[.)])\s+',item[3]): _fail('inline_nested_list_unsupported')
            blocks.append(_Block(line,'list',_normal(item[3]),len(frames)-1,marker,
                ('bullet:' if marker in '-*+' else 'ordered:')+marker,
                'markdown-list',indent,content_indent)); continue
        if eligible:
            frames = eligible
            blocks.append(_Block(line,'wrap',stripped,len(frames)-1,indent=indent)); continue
        if number<len(lines) and re.fullmatch(r' {0,3}(?:=+|-+)\s*',lines[number]):
            frames=[]; skip_underline=True
            blocks.append(_Block(line,'heading',_normal(stripped),1 if lines[number].strip().startswith('=') else 2)); continue
        frames=[]; blocks.append(_Block(line,'paragraph',_normal(stripped),indent=indent))
    if fence: warnings.add('markdown_unclosed_fence_review_required')
    return blocks

class _BoundedTreeBuilder(ET.TreeBuilder):
    def __init__(self):
        super().__init__(); self.depth = 0
    def start(self, tag, attrs):
        if self.depth > MAX_STRUCTURE_DEPTH: _fail('structure_depth')
        self.depth += 1
        return super().start(tag, attrs)
    def end(self, tag):
        self.depth -= 1
        return super().end(tag)
    def doctype(self, name, pubid, system):
        _fail('xml_declaration_refused')


def _xml(raw: bytes):
    if re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b', raw, re.I): _fail('xml_declaration_refused')
    try: root = ET.fromstring(raw, parser=ET.XMLParser(target=_BoundedTreeBuilder()))
    except ET.ParseError: _fail('xml_invalid')
    stack = [(root, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > MAX_STRUCTURE_DEPTH: _fail('structure_depth')
        stack.extend((child, depth + 1) for child in item)
    return root


def _one(element, tag):
    values = element.findall(W + tag) if element is not None else []
    if len(values) > 1: _fail('duplicate_structure')
    return values[0] if values else None


def _val(element, default=None):
    return default if element is None else element.get(W + 'val', default)


def _integer(value, maximum=1000000):
    if type(value) is not str or len(value) > len(str(maximum)) or not re.fullmatch(r'[0-9]+', value) or int(value) > maximum: _fail('numbering_invalid')
    return int(value)


def _properties(properties):
    result = {}
    if properties is None: return result
    style = _one(properties, 'pStyle')
    if style is not None: result['style'] = _val(style)
    outline = _one(properties, 'outlineLvl')
    if outline is not None: result['outline'] = _integer(_val(outline), 9)
    number = _one(properties, 'numPr')
    if number is not None:
        for name in ('numId', 'ilvl'):
            child = _one(number, name)
            if child is not None: result[name] = _integer(_val(child))
    return result


def _paragraph_text(paragraph):
    # Nested text containers carry their own paragraph/style scope. Flattening
    # them would turn a code textbox into an outer-body requirement.
    if any(child is not paragraph and child.tag in {W+'p', W+'txbxContent'}
           for child in paragraph.iter()):
        _fail('docx_nested_text_container_unsupported')
    inline = {W+n for n in ('p','r','t','tab','br','cr','hyperlink','ins','del','moveFrom','moveTo')}
    for child in paragraph.iter():
        if child.tag not in inline and any(node.tag == W+'t' for node in child.iter()):
            _fail('docx_text_wrapper_unsupported')
    parts = []
    for child in paragraph.iter():
        if child.tag == W + 't' and child.text: parts.append(child.text)
        elif child.tag in {W + 'tab', W + 'br', W + 'cr'}: parts.append(' ')
    return _normal(''.join(parts))


class _DocxStructure:
    def __init__(self, members, warnings):
        self.warnings = warnings
        self.styles = {}; self.style_cache = {}; self.style_depth = {}; self.default_style = None
        self.abstract = {}; self.numbers = {}; self.counters = {}
        if 'word/styles.xml' in members:
            for style in _xml(members['word/styles.xml']).findall(W + 'style'):
                if style.get(W + 'type') != 'paragraph': continue
                identity = style.get(W + 'styleId')
                if not identity or identity in self.styles: _fail('style_invalid')
                self.styles[identity] = style
                if style.get(W + 'default') in ('1', 'true'):
                    if self.default_style is not None: _fail('style_invalid')
                    self.default_style = identity
            for identity in self.styles: self.style(identity, ())
        if 'word/numbering.xml' in members:
            document = _xml(members['word/numbering.xml'])
            for element in document:
                if element.tag == W + 'abstractNum':
                    identity = _integer(element.get(W + 'abstractNumId'))
                    if identity in self.abstract: _fail('numbering_duplicate')
                    levels = [_integer(e.get(W+'ilvl')) for e in element.findall(W+'lvl')]
                    if len(levels) != len(set(levels)): _fail('numbering_duplicate')
                    self.abstract[identity] = element
                elif element.tag == W + 'num':
                    identity = _integer(element.get(W + 'numId'))
                    if identity in self.numbers: _fail('numbering_duplicate')
                    levels = [_integer(e.get(W+'ilvl')) for e in element.findall(W+'lvlOverride')]
                    if len(levels) != len(set(levels)): _fail('numbering_duplicate')
                    self.numbers[identity] = element

    def style(self, identity, trail):
        if identity in trail: _fail('style_cycle')
        if len(trail) >= MAX_STRUCTURE_DEPTH: _fail('structure_depth')
        if identity in self.style_cache: return dict(self.style_cache[identity])
        element = self.styles.get(identity)
        if element is None: _fail('style_unresolved')
        parent = _val(_one(element, 'basedOn'))
        props = self.style(parent, (*trail, identity)) if parent else {}
        depth = 1 + (self.style_depth[parent] if parent else 0)
        if depth > MAX_STRUCTURE_DEPTH: _fail('structure_depth')
        self.style_depth[identity] = depth
        props.update(_properties(_one(element, 'pPr')))
        if identity in ('Code', 'SourceCode', 'Verbatim', 'HTMLPreformatted'): props['code'] = True
        self.style_cache[identity] = props
        return dict(props)

    def level(self, number, level):
        if level >= MAX_STRUCTURE_DEPTH: _fail('structure_depth')
        num = self.numbers.get(number)
        if num is None: _fail('numbering_unresolved')
        abstract_id = _integer(_val(_one(num, 'abstractNumId')))
        abstract = self.abstract.get(abstract_id)
        if abstract is None: _fail('numbering_unresolved')
        if _one(abstract, 'numStyleLink') is not None or _one(abstract, 'styleLink') is not None:
            _fail('numbering_style_link_unsupported')
        levels = {}
        for item in abstract.findall(W + 'lvl'):
            key = _integer(item.get(W + 'ilvl'))
            if key in levels: _fail('numbering_duplicate')
            levels[key] = item
        overrides = {}
        for item in num.findall(W + 'lvlOverride'):
            key = _integer(item.get(W + 'ilvl'))
            if key in overrides: _fail('numbering_duplicate')
            overrides[key] = item
        override = overrides.get(level)
        definition = _one(override, 'lvl')
        if definition is None: definition = levels.get(level)
        if definition is None: _fail('numbering_unresolved')
        if _integer(definition.get(W+'ilvl')) != level: _fail('numbering_invalid')
        if any(_one(definition, tag) is not None for tag in ('lvlRestart', 'lvlPicBulletId', 'isLgl')):
            _fail('numbering_format_unsupported')
        fmt = _val(_one(definition, 'numFmt')); pattern = _val(_one(definition, 'lvlText'))
        if fmt not in ('bullet', 'decimal', 'lowerLetter', 'upperLetter', 'lowerRoman', 'upperRoman') or not pattern or len(pattern) > 128:
            _fail('numbering_format_unsupported')
        start = _one(override, 'startOverride')
        if start is None: start = _one(definition, 'start')
        initial = _integer(_val(start, '1'))
        if initial < 1: _fail('numbering_invalid')
        return fmt, pattern, initial

    @staticmethod
    def numeral(value, fmt):
        if fmt == 'decimal': return str(value)
        if fmt in ('lowerLetter', 'upperLetter'):
            result = ''
            while value: value, remainder = divmod(value-1, 26); result = chr(97+remainder) + result
            return result.upper() if fmt == 'upperLetter' else result
        if value > 3999: _fail('numbering_format_unsupported')
        result = ''
        for size, word in ((1000,'M'),(900,'CM'),(500,'D'),(400,'CD'),(100,'C'),(90,'XC'),(50,'L'),(40,'XL'),(10,'X'),(9,'IX'),(5,'V'),(4,'IV'),(1,'I')):
            count, value = divmod(value, size); result += word * count
        return result.lower() if fmt == 'lowerRoman' else result

    def paragraph(self, paragraph, number, locator):
        text = _paragraph_text(paragraph); line = SourceLine(number, locator, text)
        direct = _properties(_one(paragraph, 'pPr'))
        identity = direct.pop('style', self.default_style)
        props = self.style(identity, ()) if identity else {}
        props.update(direct)
        if props.get('code'): return _Block(line, 'boundary', '')
        if 'outline' in props and props['outline'] < 9:
            return _Block(line, 'heading', text, props['outline'] + 1)
        num = props.get('numId', 0)
        if num:
            level = props.get('ilvl', 0); fmt, pattern, start = self.level(num, level)
            counters = self.counters.setdefault(num, {})
            # Missing parent levels are not reconstructed from prose or visual indentation.
            if level and level-1 not in counters: _fail('numbering_level_jump')
            counters[level] = counters.get(level, start-1) + 1
            for key in list(counters):
                if key > level: del counters[key]
            if fmt == 'bullet':
                if '%' in pattern: _fail('numbering_format_unsupported')
                marker = pattern
            else:
                def replace(match):
                    depth = int(match[1])-1
                    if depth > level or depth not in counters: _fail('numbering_level_jump')
                    parent_fmt, _, _ = self.level(num, depth)
                    if parent_fmt == 'bullet': _fail('numbering_format_unsupported')
                    return self.numeral(counters[depth], parent_fmt)
                marker = re.sub(r'%([1-9])', replace, pattern)
                if '%' in marker: _fail('numbering_format_unsupported')
            return _Block(line, 'list', text, level, marker, f'docx:{fmt}:{pattern}', 'docx-num:'+str(num))
        if 'ilvl' in props and 'numId' not in props: _fail('numbering_unresolved')
        return _Block(line, 'paragraph' if text else 'blank', text)



def _relationships(raw):
    namespace = '{http://schemas.openxmlformats.org/package/2006/relationships}'
    root = _xml(raw)
    if root.tag != namespace+'Relationships': _fail('docx_relationships_invalid')
    rows = {}; identities = set()
    for child in root:
        if child.tag != namespace+'Relationship': _fail('docx_relationships_invalid')
        identity, kind, target = child.get('Id'), child.get('Type'), child.get('Target')
        if not identity or identity in identities or not kind or not target: _fail('docx_relationships_invalid')
        identities.add(identity)
        rows.setdefault(kind,[]).append((target,child.get('TargetMode','Internal')))
    return rows


def _part_target(base, target):
    if (type(target) is not str or not target or len(target)>1024
            or any(ord(c)<32 or ord(c)==127 for c in target)
            or any(c in target for c in ('\\',':','?','#','%')) or target.startswith('//')):
        _fail('docx_part_target_unsafe')
    parts=[] if target.startswith('/') else base.split('/')[:-1]
    for component in target.lstrip('/').split('/'):
        if component in ('','.'): _fail('docx_part_target_unsafe')
        if component=='..':
            if not parts: _fail('docx_part_target_unsafe')
            parts.pop()
        else: parts.append(component)
    if not parts: _fail('docx_part_target_unsafe')
    return '/'.join(parts)


def _document_parts(archive, names):
    if '_rels/.rels' not in names or '[Content_Types].xml' not in names: _fail('docx_relationships_required')
    office='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
    root_raw=archive.read('_rels/.rels'); content_raw=archive.read('[Content_Types].xml')
    root_rows=_relationships(root_raw)
    links=root_rows.get(office+'officeDocument',[])
    if len(links)!=1 or links[0][1]!='Internal': _fail('docx_main_relationship_invalid')
    main=_part_target('',links[0][0])
    if main not in names: _fail('docx_document_missing')
    types=_xml(content_raw); content_ns='{http://schemas.openxmlformats.org/package/2006/content-types}'
    if types.tag!=content_ns+'Types': _fail('docx_content_types_invalid')
    overrides={}; defaults={}
    for item in types:
        if item.tag==content_ns+'Override':
            raw_key=item.get('PartName')
            if type(raw_key) is not str or not raw_key.startswith('/'): _fail('docx_content_types_invalid')
            key=_part_target('',raw_key)
            if '/'+key!=raw_key or key in overrides: _fail('docx_content_types_invalid')
            overrides[key]=item.get('ContentType')
        elif item.tag==content_ns+'Default':
            key=item.get('Extension')
            if not key or key in defaults: _fail('docx_content_types_invalid')
            defaults[key]=item.get('ContentType')
        else: _fail('docx_content_types_invalid')
    def media(part):return overrides.get(part,defaults.get(part.rsplit('.',1)[-1]))
    if media(main)!='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml':
        _fail('docx_main_part_unsupported')
    main_raw=archive.read(main)
    # Canonical aliases are private implementation keys only, assigned AFTER
    # resolving the actual typed relationship. Orphan conventional files are ignored.
    members={'word/document.xml':main_raw}
    sources=[('main',main,main_raw),('root-rel','_rels/.rels',root_raw),('content-types','[Content_Types].xml',content_raw)]
    parent,_,filename=main.rpartition('/')
    relname=(parent+'/' if parent else '')+'_rels/'+filename+'.rels'
    rel_raw=archive.read(relname) if relname in names else None
    rows=_relationships(rel_raw) if rel_raw is not None else {}
    if rel_raw is not None:sources.append(('main-rel',relname,rel_raw))
    for kind in ('styles','numbering'):
        links=rows.get(office+kind,[])
        if not links:continue
        if len(links)!=1 or links[0][1]!='Internal': _fail('docx_structure_relationship_invalid')
        part=_part_target(main,links[0][0])
        if part not in names: _fail('docx_structure_part_missing')
        if media(part)!='application/vnd.openxmlformats-officedocument.wordprocessingml.'+kind+'+xml':
            _fail('docx_structure_content_type_invalid')
        raw=archive.read(part);members['word/'+kind+'.xml']=raw;sources.append((kind,part,raw))
    return members,main,sources,frozenset(rows)


def _docx(payload, warnings):
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_DOCX_MEMBERS or sum(x.file_size for x in entries) > MAX_DOCX_TOTAL_BYTES or any(x.file_size > MAX_SOURCE_BYTES for x in entries):
                _fail('docx_expansion_limit')
            if len({x.filename for x in entries}) != len(entries): _fail('docx_duplicate_member')
            if any(stat.S_ISLNK(x.external_attr >> 16) for x in entries): _fail('docx_symlink_refused')
            names = set(archive.namelist())
            members,main_part,source_parts,relationship_types = _document_parts(archive,names)
    except (zipfile.BadZipFile, RuntimeError, OSError, EOFError, NotImplementedError, zlib.error): _fail('docx_invalid')
    document = _xml(members['word/document.xml'])
    body = _one(document, 'body')
    if body is None: _fail('docx_body_missing')
    office='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
    if 'word/comments.xml' in names or office+'comments' in relationship_types:
        warnings.add('docx_comments_present_not_included')
    tags = {e.tag for e in document.iter()}
    if tags & {W+'ins',W+'del',W+'moveFrom',W+'moveTo',W+'moveFromRangeStart',W+'moveToRangeStart'}: warnings.add('docx_tracked_changes_present_review_required')
    if W+'hyperlink' in tags: warnings.add('docx_hyperlink_targets_not_included_review_required')
    if W+'instrText' in tags: warnings.add('docx_field_codes_not_included_review_required')
    if (any(n.startswith(('word/header','word/footer','word/footnotes','word/endnotes')) and n.endswith('.xml') for n in names)
            or relationship_types & {office+k for k in ('header','footer','footnotes','endnotes')}):
        warnings.add('docx_non_body_content_not_included_review_required')
    structure = _DocxStructure(members, warnings)
    locator_prefix='' if main_part=='word/document.xml' else 'part:'+main_part+'#'
    blocks = []; ordinal = 0; paragraph = 0; table = 0
    for item in body:
        if item.tag == W+'p':
            ordinal += 1; paragraph += 1
            blocks.append(structure.paragraph(item, ordinal, locator_prefix+f'paragraph:{paragraph}'))
        elif item.tag == W+'tbl':
            table += 1
            blocks.append(_Block(SourceLine(ordinal, locator_prefix+f'table:{table}', ''),'boundary',''))
            for row_number, row in enumerate(item.findall(W+'tr'),1):
                ordinal += 1; locator = locator_prefix+f'table:{table}/row:{row_number}'; cells = []
                for column, cell in enumerate(row.findall(W+'tc'),1):
                    if cell.find('.//'+W+'tbl') is not None: _fail('nested_table_unsupported')
                    paragraphs = []
                    for p_number, p in enumerate(cell.findall(W+'p'),1):
                        paragraphs.append(structure.paragraph(p,ordinal,f'{locator}/cell:{column}/paragraph:{p_number}'))
                    if any(c.tag not in (W+'p',W+'tcPr') for c in cell):
                        _fail('table_content_unsupported')
                    cells.append(tuple(paragraphs))
                text = ' | '.join(' '.join(p.text for p in cell) for cell in cells)
                blocks.append(_Block(SourceLine(ordinal,locator,text),'row',text,cells=tuple(cells)))
            blocks.append(_Block(SourceLine(ordinal, locator_prefix+f'table:{table}', ''),'boundary',''))
        elif item.tag != W+'sectPr':
            warnings.add('docx_non_body_content_not_included_review_required')
            blocks.append(_Block(SourceLine(ordinal,locator_prefix+'unsupported-body',''),'boundary',''))
    return blocks,tuple(SourcePartV2(role,name,hashlib.sha256(raw).hexdigest()) for role,name,raw in source_parts)


def _table_requirement(block, columns, hierarchy):
    cells = [' '.join(p.text for p in cell) for cell in block.cells]
    text_index = next((i for i,n in enumerate(columns) if n in TEXT_COLUMNS),None)
    id_index = next((i for i,n in enumerate(columns) if n in ID_COLUMNS),None)
    strength = None; context = ''
    if text_index is not None and id_index is not None and max(text_index,id_index) < len(cells):
        row_id = plain(cells[id_index])
        if 'strength' in columns and columns.index('strength') < len(cells): strength = plain(cells[columns.index('strength')]).upper()
        if 'context' in columns and columns.index('context') < len(cells): context = plain(cells[columns.index('context')])
    elif len(cells)==4 and plain(cells[1]).upper() in STRENGTHS:
        row_id = plain(cells[0]); text_index = 3; strength = plain(cells[1]).upper(); context = plain(cells[2])
    else: return None
    pieces = tuple(p for p in block.cells[text_index] if p.text)
    if not pieces: return None
    label = (row_id,plain(pieces[0].text)) if is_requirement_id(row_id) else declaration(pieces[0].text)
    if not label or not label[1]: return None
    if '\\|' in cells[text_index] and not is_requirement_id(row_id) and not plain(cells[text_index]).startswith('['+label[0]+']'): return None
    statement = label[1].replace('\\|','|')
    if is_requirement_id(row_id) and pieces[0].kind == 'list': statement = '  '*pieces[0].level+pieces[0].marker+' '+statement
    segments = [block.segment(),pieces[0].segment()]
    for piece in pieces[1:]:
        if declaration(piece.text): _fail('multiple_declarations_in_cell')
        if piece.kind in ('boundary','heading'): _fail('table_statement_structure_unsupported')
        if not piece.text: continue
        statement += ('\n'+'  '*piece.level+piece.marker+' ' if piece.kind=='list' else '\n') + piece.text
        segments.append(piece.segment())
    return BlockRequirementV2(label[0],statement,block.line,context,strength if strength in STRENGTHS else None,
        row_id if row_id!=label[0] else None,hierarchy,tuple(segments))


def _requirements(blocks, warnings):
    result = []; headings = []; columns = []; active = None
    def finish():
        nonlocal active
        if active is not None and active['statement']:
            result.append(BlockRequirementV2(active['id'],active['statement'],active['source'],
                hierarchy=active['hierarchy'],segments=tuple(active['segments'])))
            if len(result)>MAX_REQUIREMENTS: _fail('requirement_limit')
        elif active is not None: warnings.add('explicit_requirement_empty_body_review_required:'+active['source'].locator)
        active = None
    for block in blocks:
        if block.kind == 'row':
            finish()
            names = [plain(' '.join(p.text for p in c)).lower() for c in block.cells]
            if any(n in TEXT_COLUMNS for n in names) and any(n in ID_COLUMNS for n in names): columns = names; continue
            if names and all(re.fullmatch(r':?-+:?',n) for n in names): continue
            item = _table_requirement(block,columns,tuple(text for _,text in headings))
            if item is not None:
                result.append(item)
                if len(result)>MAX_REQUIREMENTS: _fail('requirement_limit')
            continue
        columns = []
        if block.kind == 'boundary': finish(); continue
        if block.kind == 'blank':
            if active and (active['list_started'] or not active['allows_list'] and active['statement']): finish()
            if active: active['paragraph_open'] = False
            continue
        if block.kind == 'heading':
            finish()
            while headings and headings[-1][0]>=block.level: headings.pop()
            headings.append((block.level,block.text))
        label = declaration(block.text)
        if label:
            finish()
            active = {'id':label[0],'statement':label[1],'source':block.line,'segments':[block.segment()],
                'hierarchy':tuple(text for _,text in headings),'origin':block.kind,'level':block.level,'container':block.container,
                'allows_list':block.kind=='heading' or label[1].endswith(':'),'list_started':False,'list_base':None,
                'list_container':None,'paragraph_open':block.kind=='paragraph','last_kind':block.kind}
            continue
        if block.kind=='heading': continue
        if active is None: continue
        if block.kind=='list':
            if active['origin']=='list': permitted = block.container==active['container'] and block.level>active['level']
            else: permitted = active['allows_list'] and (not active['list_started'] or block.container==active['list_container'] and block.level>=active['list_base'])
            if not permitted: finish(); continue
            if active['list_base'] is None: active['list_base']=block.level; active['list_container']=block.container
            depth = block.level-active['list_base']
            active['statement'] += ('\n' if active['statement'] else '')+'  '*depth+block.marker+' '+block.text
            active['segments'].append(block.segment());active['list_started']=True;active['last_kind']='list';continue
        if block.kind=='wrap' and (active['list_started'] or active['origin']=='list'):
            active['statement'] += ' '+block.text;active['segments'].append(block.segment());continue
        if block.kind=='paragraph' and not active['statement']:
            active['statement']=block.text;active['segments'].append(block.segment());active['allows_list']=block.text.endswith(':') or active['origin']=='heading'
            active['paragraph_open']=True;active['last_kind']='paragraph';continue
        if block.kind=='paragraph' and active['paragraph_open'] and not active['list_started'] and block.line.locator.startswith('line:'):
            active['statement'] += ' '+block.text;active['segments'].append(block.segment());active['allows_list']=active['statement'].endswith(':') or active['origin']=='heading';continue
        if block.kind=='paragraph' and active['allows_list'] and not active['list_started']:
            warnings.add('requirement_unassociated_following_paragraph_review_required:'+block.line.locator)
        finish()
    finish()
    return tuple(result)


def extract_explicit_requirement_blocks_v2(payload: bytes, format: Literal['markdown','text','docx']) -> BlockExtractionV2:
    """Read exact bytes with finite structural attachment; never infer obligations."""
    if type(payload) is not bytes: _fail('bytes_required')
    if len(payload)>MAX_SOURCE_BYTES: _fail('source_limit')
    if type(format) is not str or format not in ('markdown','text','docx'): _fail('format_unsupported')
    warnings: set[str] = set()
    if format=='docx': blocks,source_parts = _docx(payload,warnings)
    else: blocks,source_parts = _markdown(payload,warnings),()
    requirements = _requirements(blocks,warnings)
    return BlockExtractionV2(format,requirements,tuple(sorted(warnings)),source_parts)
