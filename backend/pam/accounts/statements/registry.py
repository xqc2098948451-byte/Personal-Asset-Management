"""Only explicitly registered parser instances participate in detection."""
from .contracts import validate_parser_identity
from .parsers import BaseStatementParser, DetectionResult, RawStatementDocument
from .parsers.efund_pdf import EFundPDFParser
from .parsers.generic_csv import GenericCSVStatementParser


class RegistryError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class StatementParserRegistry:
    def __init__(self):
        self._parsers: dict[str, BaseStatementParser] = {}

    def register(self, parser: BaseStatementParser) -> None:
        validate_parser_identity(parser.company_id, parser.parser_id, parser.parser_version)
        if parser.parser_id in self._parsers:
            raise RegistryError('DUPLICATE_PARSER')
        self._parsers[parser.parser_id] = parser

    def list_parsers(self) -> tuple[str, ...]:
        return tuple(sorted(self._parsers))

    def detect(self, document: RawStatementDocument) -> dict[str, DetectionResult]:
        results = {}
        for key in self.list_parsers():
            result = self._parsers[key].detect(document)
            if type(result) is not DetectionResult:
                raise RegistryError('INVALID_DETECTION')
            results[key] = result
        return results

    def select(self, document: RawStatementDocument) -> BaseStatementParser:
        matches = [key for key, result in self.detect(document).items() if result.matched]
        if not matches:
            raise RegistryError('UNSUPPORTED_FORMAT')
        if len(matches) > 1:
            raise RegistryError('AMBIGUOUS_PARSER')
        return self._parsers[matches[0]]


DEFAULT_REGISTRY = StatementParserRegistry()
DEFAULT_REGISTRY.register(EFundPDFParser())
DEFAULT_REGISTRY.register(GenericCSVStatementParser())
