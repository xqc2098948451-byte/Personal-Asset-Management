"""Offline statement contracts and reconciliation. No implicit parser discovery."""
from .classifier import (
    BridgeResult, compute_period_share_bridge, deduplicate_dividends_and_txs,
    pair_custody_transfers, verify_wealth_bridge_identity,
)
from .contracts import (
    SCHEMA_VERSION, Dividend, Holding, ParseWarning, ReportedTotals, StatementDraft,
    Transaction, validate_statement_draft,
)
from .parsers import BaseStatementParser, DetectionResult, RawStatementDocument
from .registry import DEFAULT_REGISTRY, RegistryError, StatementParserRegistry

__all__ = [
    'SCHEMA_VERSION', 'Dividend', 'Holding', 'ParseWarning', 'ReportedTotals', 'StatementDraft',
    'Transaction', 'validate_statement_draft', 'BaseStatementParser', 'DetectionResult',
    'RawStatementDocument', 'DEFAULT_REGISTRY', 'RegistryError', 'StatementParserRegistry', 'BridgeResult',
    'compute_period_share_bridge', 'deduplicate_dividends_and_txs', 'pair_custody_transfers',
    'verify_wealth_bridge_identity',
]
