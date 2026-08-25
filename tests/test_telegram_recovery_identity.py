from __future__ import annotations

import unittest

from tests.telegram_recovery_identity_confidentiality_cases import (
    TelegramRecoveryIdentityConfidentialityTests,
)
from tests.telegram_recovery_identity_core_cases import (
    TelegramRecoveryIdentityCoreTests,
)
from tests.telegram_recovery_identity_validation_cases import (
    TelegramRecoveryIdentityValidationTests,
)

__all__ = [
    "TelegramRecoveryIdentityConfidentialityTests",
    "TelegramRecoveryIdentityCoreTests",
    "TelegramRecoveryIdentityValidationTests",
]

if __name__ == "__main__":
    _ = unittest.main()
