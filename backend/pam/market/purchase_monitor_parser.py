"""Parse explicit public purchase rules for monitoring. No trading decisions."""

from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal
import re
import unicodedata


from .purchase_notices.common import relevant_title
from .purchase_notices.contracts import (
    LEGACY_PARSER_VERSION, SCOPE_PARSER_VERSION, DIVIDEND_PARSER_VERSION, CUSTOMER_SCOPE_PARSER_VERSION,
    NOTICE_V5, NOTICE_V6, NOTICE_V6_1, NOTICE_V6_2, NOTICE_V7, NOTICE_V8, NOTICE_V9, NOTICE_V10, NOTICE_V11,
    PARSER_VERSION, COMBINED_AGGREGATION,
    SUPPORTED_PARSER_VERSIONS, REPLAY_PARSER_VERSIONS,
)
from .purchase_notices.parser import parse_notice

__all__ = (
    'LEGACY_PARSER_VERSION', 'SCOPE_PARSER_VERSION', 'DIVIDEND_PARSER_VERSION',
    'CUSTOMER_SCOPE_PARSER_VERSION', 'NOTICE_V5', 'NOTICE_V6', 'NOTICE_V6_1', 'NOTICE_V6_2', 'NOTICE_V7', 'NOTICE_V8', 'NOTICE_V9', 'NOTICE_V10',
    'NOTICE_V11', 'PARSER_VERSION', 'COMBINED_AGGREGATION', 'SUPPORTED_PARSER_VERSIONS', 'REPLAY_PARSER_VERSIONS',
    'parse_notice', 'relevant_title', 'Mapping', 'date', 'timedelta', 'Decimal', 're', 'unicodedata',
)
