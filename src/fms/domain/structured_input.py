import base64
import binascii
import json
import math
import re
from pathlib import Path

import yaml
from yaml.composer import ComposerError
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode, ScalarNode, SequenceNode


_JSON_WHITESPACE = re.compile(r"[ \t\n\r]*")
_YAML_MERGE_TAG = "tag:yaml.org,2002:merge"
_YAML_VALUE_TAG = "tag:yaml.org,2002:value"
_YAML_STRING_TAG = "tag:yaml.org,2002:str"
_UNSUPPORTED_YAML_TAGS = {
    "tag:yaml.org,2002:omap": "!!omap",
    "tag:yaml.org,2002:pairs": "!!pairs",
}


class _JSONDocument:
    def __init__(self, text):
        self.text = text
        self.decoder = json.JSONDecoder()

    def _skip_whitespace(self, position):
        return _JSON_WHITESPACE.match(self.text, position).end()

    def _error(self, message, position):
        return json.JSONDecodeError(message, self.text, position)

    def load(self):
        value, end = self._value(self._skip_whitespace(0))
        end = self._skip_whitespace(end)
        if end != len(self.text):
            raise self._error("Extra data", end)
        return value

    def _value(self, position):
        if self.text.startswith("{", position):
            return self._object(position + 1)
        if self.text.startswith("[", position):
            return self._array(position + 1)
        value, end = self.decoder.raw_decode(self.text, position)
        if isinstance(value, float) and not math.isfinite(value):
            raise self._error("invalid JSON numeric constant or out-of-range number", position)
        return value, end

    def _object(self, position):
        result = {}
        position = self._skip_whitespace(position)
        if self.text.startswith("}", position):
            return result, position + 1

        while True:
            if not self.text.startswith('"', position):
                raise self._error("Expected a double-quoted property name", position)
            key_position = position
            key, position = self.decoder.raw_decode(self.text, position)
            if key in result:
                raise self._error(f"duplicate JSON member: {key!r}", key_position)
            position = self._skip_whitespace(position)
            if not self.text.startswith(":", position):
                raise self._error("Expected ':' after property name", position)
            result[key], position = self._value(self._skip_whitespace(position + 1))
            position = self._skip_whitespace(position)
            if self.text.startswith("}", position):
                return result, position + 1
            if not self.text.startswith(",", position):
                raise self._error("Expected ',' or '}'", position)
            position = self._skip_whitespace(position + 1)

    def _array(self, position):
        result = []
        position = self._skip_whitespace(position)
        if self.text.startswith("]", position):
            return result, position + 1

        while True:
            value, position = self._value(position)
            result.append(value)
            position = self._skip_whitespace(position)
            if self.text.startswith("]", position):
                return result, position + 1
            if not self.text.startswith(",", position):
                raise self._error("Expected ',' or ']'", position)
            position = self._skip_whitespace(position + 1)


class _StrictSafeLoader(yaml.SafeLoader):
    def __init__(self, stream):
        super().__init__(stream)
        self._flattening = set()
        self._flattened = set()
        self._input_key_marks = {}

    def compose_node(self, parent, index):
        if isinstance(parent, MappingNode) and index is None:
            # PyYAML reuses the anchor node for aliases; keep the key's use location.
            self._input_key_marks.setdefault(parent, []).append(self.peek_event().start_mark)
        node = super().compose_node(parent, index)
        tag = _UNSUPPORTED_YAML_TAGS.get(node.tag)
        if tag is not None:
            context = "While loading a YAML document"
            if isinstance(index, ScalarNode):
                context = f"While loading YAML field {index.value!r}"
            elif isinstance(index, int):
                context = f"While loading YAML sequence item {index}"
            raise ComposerError(
                context, parent.start_mark if parent is not None else None,
                f"Unsupported YAML tag {tag}", node.start_mark,
            )
        return node

    def construct_object(self, node, deep=False):
        if isinstance(node, ScalarNode):
            if node.tag == "tag:yaml.org,2002:null" and node.value not in {"", "~", "null", "Null", "NULL"}:
                raise ConstructorError(None, None, f"Invalid YAML null {node.value!r}", node.start_mark)
            if node.tag == "tag:yaml.org,2002:binary":
                try:
                    base64.b64decode("".join(node.value.split()), validate=True)
                except (ValueError, binascii.Error) as error:
                    raise ConstructorError(None, None, "Invalid YAML binary scalar", node.start_mark) from error
        try:
            value = super().construct_object(node, deep=deep)
        except (ValueError, OverflowError, KeyError, IndexError, AttributeError) as exc:
            if not isinstance(node, ScalarNode):
                raise
            raise ConstructorError(
                None, None, f"Invalid YAML scalar {node.value!r}", node.start_mark
            ) from exc
        if isinstance(value, float) and not math.isfinite(value):
            raise ConstructorError(
                None, None, "Nonfinite YAML number", node.start_mark
            )
        return value

    def flatten_mapping(self, node):
        if node in self._flattened:
            return
        if node in self._flattening:
            raise ConstructorError(
                None, None, "Recursive YAML merge", node.start_mark
            )

        self._flattening.add(node)
        try:
            has_merge = self._check_explicit_keys(node)
            # SafeLoader applies merge sequence precedence and explicit overrides.
            super().flatten_mapping(node)
            if has_merge:
                self._check_merge_key_collisions(node)
            self._flattened.add(node)
        finally:
            self._flattening.remove(node)

    def _check_explicit_keys(self, node):
        key_marks = {}
        merge_mark = None
        for position, (key_node, value_node) in enumerate(node.value):
            mark = self._input_key_marks[node][position]
            if key_node.tag == _YAML_MERGE_TAG:
                if merge_mark is not None:
                    raise ConstructorError(
                        "First occurrence of merge key '<<'", merge_mark,
                        "Duplicate merge key '<<'", mark,
                    )
                merge_mark = mark
                self._check_merge_source_tags(value_node)
                continue

            if key_node.tag == _YAML_VALUE_TAG:
                key_node.tag = _YAML_STRING_TAG
            key = self.construct_object(key_node)
            try:
                first_mark = key_marks.get(key)
            except TypeError as exc:
                raise ConstructorError(
                    "While constructing a mapping", node.start_mark,
                    "Found an unhashable key", mark,
                ) from exc
            if first_mark is not None:
                raise ConstructorError(
                    f"First occurrence of key {key!r}", first_mark,
                    f"Duplicate key {key!r}", mark,
                )
            key_marks[key] = mark
        return merge_mark is not None

    def _check_merge_source_tags(self, source):
        if isinstance(source, SequenceNode):
            if source.tag != self.DEFAULT_SEQUENCE_TAG:
                raise ConstructorError(
                    None, None,
                    f"Unsupported YAML merge source tag {source.tag!r}",
                    source.start_mark,
                )
            mappings = source.value
        else:
            mappings = (source,)

        for mapping in mappings:
            if mapping.tag != self.DEFAULT_MAPPING_TAG:
                raise ConstructorError(
                    None, None,
                    f"Unsupported YAML merge source tag {mapping.tag!r}",
                    mapping.start_mark,
                )

    def _check_merge_key_collisions(self, node):
        first_nodes = {}
        for key_node, _ in node.value:
            key = self.construct_object(key_node)
            first_node = first_nodes.setdefault(key, key_node)
            if first_node.tag != key_node.tag:
                raise ConstructorError(
                    f"First YAML key {first_node.value!r} ({first_node.tag})",
                    first_node.start_mark,
                    f"Distinct YAML key {key_node.value!r} ({key_node.tag}) "
                    "collides with the first key in Python",
                    key_node.start_mark,
                )


def load_mapping_document(text: str, fmt: str):
    """Load a JSON or YAML document and return its data for caller validation.

    Repeated explicit mapping keys, nonfinite numbers, unsupported merge
    source tags, and merges that collide across YAML key types raise ValueError.
    YAML ordered-map and pairs tags are also rejected. YAML aliases, scalar
    types, and merge precedence follow PyYAML SafeLoader.
    """
    if fmt == "json":
        return _JSONDocument(text).load()
    if fmt == "yaml":
        try:
            return yaml.load(text, Loader=_StrictSafeLoader)
        except yaml.YAMLError as exc:
            raise ValueError(str(exc)) from exc
    raise ValueError(f"Unsupported document format {fmt!r}")


def read_document(path, *, label, fmt=None):
    """Include the source filename while retaining JSON decoder positions."""
    source = Path(path)
    suffix = source.suffix.lower()
    if fmt is None and suffix not in {".json", ".yaml", ".yml"}:
        raise ValueError(f"unsupported {label} format: use .json, .yaml or .yml")
    try:
        return load_mapping_document(source.read_text(encoding="utf-8"),
                                     fmt or ("json" if suffix == ".json" else "yaml"))
    except json.JSONDecodeError as exc:
        raise json.JSONDecodeError(f"{source}: {exc.msg}", exc.doc, exc.pos) from exc
    except ValueError as exc:
        raise ValueError(f"{source}: {exc}") from exc
